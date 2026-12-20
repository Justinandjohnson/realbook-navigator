// RealBook Navigator - entry point.
//
// All of the shell lives in lib.rs, because iOS and Android link the app as a
// library rather than starting a binary. This file is the desktop entry point.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    realbook_navigator_lib::run()
}
