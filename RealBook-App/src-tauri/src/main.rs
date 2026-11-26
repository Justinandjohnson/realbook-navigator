// RealBook Navigator - desktop shell.
//
// The application is the existing FastAPI service (packaged as a PyInstaller
// sidecar) plus the existing static/ single-page app. This shell does three
// things and nothing else:
//
//   1. picks a free localhost port and starts the sidecar on it,
//   2. waits until that port answers,
//   3. points the window at http://127.0.0.1:<port> and shows it.
//
// There is one method and no fallback: the window always shows exactly what the
// sidecar serves, which is the same document the browser gets. The sidecar is
// stopped when the app exits.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::{Ipv4Addr, SocketAddr, SocketAddrV4, TcpListener, TcpStream};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{Manager, RunEvent, WindowEvent};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

/// Holds the sidecar's child handle so it can be stopped on exit.
struct Sidecar(Mutex<Option<CommandChild>>);

/// A free port for the sidecar, from a private range. `server.py` binds the
/// PORT it is given, so this has to be genuinely free before the sidecar starts.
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

fn stop_sidecar<R: tauri::Runtime>(app: &tauri::AppHandle<R>) {
    if let Some(state) = app.try_state::<Sidecar>() {
        if let Ok(mut guard) = state.0.lock() {
            if let Some(child) = guard.take() {
                let _ = child.kill();
            }
        }
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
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
        })
        .build(tauri::generate_context!())
        .expect("error while building RealBook Navigator")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                stop_sidecar(app);
            }
        });
}
