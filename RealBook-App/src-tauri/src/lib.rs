// RealBook Navigator - the Tauri shell.
//
// Two platforms, one method each, no fallback.
//
// Desktop: the application is the existing FastAPI service (packaged as a
// PyInstaller sidecar) plus the existing static/ single-page app. This shell
// picks a free localhost port, starts the sidecar on it, waits until that port
// answers, points the window at http://127.0.0.1:<port>, and stops the sidecar
// on exit.
//
// iOS and Android: there is no sidecar. A phone cannot spawn a Python process,
// and the service is already public, so the mobile window loads the same
// document from https://realbook.lyokoandco.com - set as `build.frontendDist`
// in tauri.ios.conf.json / tauri.android.conf.json. Every API call in the web
// app is a relative /api/... path, so it resolves against that origin and the
// app behaves exactly as it does in a browser.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use tauri::Manager;
#[cfg(desktop)]
use tauri::{RunEvent, WindowEvent};

#[cfg(desktop)]
use std::net::{Ipv4Addr, SocketAddr, SocketAddrV4, TcpListener, TcpStream};
#[cfg(desktop)]
use std::sync::Mutex;
#[cfg(desktop)]
use std::time::{Duration, Instant};

#[cfg(desktop)]
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
#[cfg(desktop)]
use tauri_plugin_shell::ShellExt;

/// Holds the sidecar's child handle so it can be stopped on exit.
#[cfg(desktop)]
struct Sidecar(Mutex<Option<CommandChild>>);

/// A free port for the sidecar, from a private range. `server.py` binds the
/// PORT it is given, so this has to be genuinely free before the sidecar starts.
#[cfg(desktop)]
fn pick_port() -> u16 {
    for port in 8910u16..8990 {
        if TcpListener::bind(SocketAddrV4::new(Ipv4Addr::LOCALHOST, port)).is_ok() {
            return port;
        }
    }
    // Nothing in the range is free: let the OS hand out one and release it.
    let l = TcpListener::bind(SocketAddrV4::new(Ipv4Addr::LOCALHOST, 0))
        .expect("no localhost port at all");
    l.local_addr().expect("bound socket has no address").port()
}

/// Wait until the sidecar answers. The service builds its book index at
/// startup, so allow up to 60 s before giving up.
#[cfg(desktop)]
fn wait_for_port(port: u16) -> bool {
    let deadline = Instant::now() + Duration::from_secs(60);
    let addr = SocketAddr::V4(SocketAddrV4::new(Ipv4Addr::LOCALHOST, port));
    while Instant::now() < deadline {
        if TcpStream::connect_timeout(&addr, Duration::from_millis(400)).is_ok() {
            return true;
        }
        std::thread::sleep(Duration::from_millis(150));
    }
    false
}

#[cfg(desktop)]
fn stop_sidecar<R: tauri::Runtime>(app: &tauri::AppHandle<R>) {
    if let Some(state) = app.try_state::<Sidecar>() {
        if let Ok(mut guard) = state.0.lock() {
            if let Some(child) = guard.take() {
                let _ = child.kill();
            }
        }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let builder = tauri::Builder::default().plugin(tauri_plugin_shell::init());

    // ---------------------------------------------------------------- mobile
    #[cfg(mobile)]
    let builder = builder.setup(|app| {
        // The window's content is `build.frontendDist` from the platform
        // config - the public app - so there is nothing to start and nothing
        // to wait for. Show it as soon as the webview exists.
        if let Some(window) = app.get_webview_window("main") {
            let _ = window.show();
            let _ = window.set_focus();
        }
        Ok(())
    });

    // --------------------------------------------------------------- desktop
    #[cfg(desktop)]
    let builder = builder
        .setup(|app| {
            let handle = app.handle().clone();
            let port = pick_port();
            let url = format!("http://127.0.0.1:{port}");

            let mut cmd = handle
                .shell()
                .sidecar("realbook-server")?
                .env("PORT", port.to_string());
            // Where the books are imported from, when the player has set it.
            // Absent, the app says so instead of guessing a location.
            if let Ok(src) = std::env::var("REALBOOK_SOURCE") {
                cmd = cmd.env("REALBOOK_SOURCE", src);
            }

            let (mut rx, child) = cmd.spawn()?;
            app.manage(Sidecar(Mutex::new(Some(child))));

            // Forward the sidecar's own log so a failure is visible.
            tauri::async_runtime::spawn(async move {
                while let Some(event) = rx.recv().await {
                    match event {
                        CommandEvent::Stdout(b) | CommandEvent::Stderr(b) => {
                            print!("{}", String::from_utf8_lossy(&b));
                        }
                        CommandEvent::Error(e) => eprintln!("[sidecar] {e}"),
                        CommandEvent::Terminated(payload) => {
                            eprintln!("[sidecar] exited: {payload:?}");
                        }
                        _ => {}
                    }
                }
            });

            // Wait for the service, then show the window on it.
            std::thread::spawn(move || {
                let up = wait_for_port(port);
                if let Some(window) = handle.get_webview_window("main") {
                    if up {
                        if let Ok(u) = url.parse() {
                            let _ = window.navigate(u);
                        }
                    }
                    let _ = window.show();
                    let _ = window.set_focus();
                }
            });
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::Destroyed = event {
                stop_sidecar(window.app_handle());
            }
        });

    builder
        .build(tauri::generate_context!())
        .expect("error while building RealBook Navigator")
        .run(|app, event| {
            #[cfg(desktop)]
            if let RunEvent::Exit = event {
                stop_sidecar(app);
            }
            #[cfg(mobile)]
            let _ = (app, event);
        });
}
