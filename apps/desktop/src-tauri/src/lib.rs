//! DeskWeave desktop shell.
//!
//! Responsibilities, in order: window/system integration (Tauri), and the
//! lifetime of the Python core runtime child process. No business logic lives
//! here — workflows, permissions and adapters stay in Python.

mod bridge;
mod job;
mod process;

use std::path::PathBuf;
use std::sync::Mutex;

use process::RuntimeProcess;
use tauri::Manager;

pub struct AppState {
    pub bridge: bridge::RuntimeBridge,
    pub process: Mutex<Option<RuntimeProcess>>,
}

fn resolve_data_dir(app: &tauri::AppHandle) -> PathBuf {
    app.path()
        .app_data_dir()
        .unwrap_or_else(|_| PathBuf::from(".deskweave"))
}

/// Clamp a window's outer rectangle into a monitor's work area (physical px).
///
/// Returns `(size, position)`. A window larger than the work area is shrunk to
/// fit; a window pushed under a docked taskbar (or off a monitor) is moved just
/// inside it instead of losing its title-bar buttons under the taskbar.
fn fit_window_to_work_area(
    work: (i32, i32, u32, u32),
    position: (i32, i32),
    size: (u32, u32),
) -> ((u32, u32), (i32, i32)) {
    let (work_x, work_y, work_width, work_height) = work;
    let width = size.0.min(work_width.max(1));
    let height = size.1.min(work_height.max(1));
    let max_x = i64::from(work_x) + i64::from(work_width.saturating_sub(width));
    let max_y = i64::from(work_y) + i64::from(work_height.saturating_sub(height));
    let min_x = i64::from(work_x);
    let min_y = i64::from(work_y);
    let x = i64::from(position.0).clamp(min_x, max_x.max(min_x));
    let y = i64::from(position.1).clamp(min_y, max_y.max(min_y));
    ((width, height), (x as i32, y as i32))
}

/// Keep the main window fully inside the current monitor's usable area.
fn fit_window_into_work_area(window: &tauri::WebviewWindow) {
    let monitor = match window.current_monitor() {
        Ok(Some(monitor)) => Some(monitor),
        _ => window.primary_monitor().ok().flatten(),
    };
    let Some(monitor) = monitor else {
        return;
    };
    let work = monitor.work_area();
    let (Ok(position), Ok(size)) = (window.outer_position(), window.outer_size()) else {
        return;
    };
    let ((width, height), (x, y)) = fit_window_to_work_area(
        (
            work.position.x,
            work.position.y,
            work.size.width,
            work.size.height,
        ),
        (position.x, position.y),
        (size.width, size.height),
    );
    if (width, height) != (size.width, size.height) {
        if let Err(err) = window.set_size(tauri::PhysicalSize::new(width, height)) {
            eprintln!("[deskweave] could not fit the window to the work area: {err}");
        }
    }
    if (x, y) != (position.x, position.y) {
        if let Err(err) = window.set_position(tauri::PhysicalPosition::new(x, y)) {
            eprintln!("[deskweave] could not move the window into the work area: {err}");
        }
    }
}

pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let data_dir = resolve_data_dir(app.handle());
            if let Err(err) = std::fs::create_dir_all(&data_dir) {
                eprintln!(
                    "[deskweave] could not create data dir {}: {err}",
                    data_dir.display()
                );
            }
            if let Some(window) = app.get_webview_window("main") {
                fit_window_into_work_area(&window);
            }

            let runtime = RuntimeProcess::start(data_dir);
            let bridge = bridge::RuntimeBridge::new(
                runtime.base_url.clone(),
                runtime.token.clone(),
                runtime.error.clone(),
            );
            app.manage(AppState {
                bridge,
                process: Mutex::new(Some(runtime)),
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            bridge::runtime_request,
            bridge::import_plugin,
            bridge::runtime_status,
            bridge::artifact_preview
        ])
        .build(tauri::generate_context!())
        .expect("failed to build the DeskWeave desktop shell");

    app.run(|app_handle, event| {
        if let tauri::RunEvent::Exit = event {
            if let Some(state) = app_handle.try_state::<AppState>() {
                if let Ok(mut guard) = state.process.lock() {
                    if let Some(process) = guard.as_mut() {
                        // Graceful first, then forced: `stop` logs the outcome.
                        process.stop();
                    }
                }
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::fit_window_to_work_area;

    #[test]
    fn a_window_inside_the_work_area_is_left_alone() {
        let size = (1200, 760);
        let position = (20, 10);
        assert_eq!(
            fit_window_to_work_area((0, 0, 1232, 800), position, size),
            (size, position)
        );
    }

    #[test]
    fn a_window_under_a_right_docked_taskbar_is_pulled_inside() {
        // 1280x800 screen with a 48 px taskbar docked right: work area 1232 wide.
        // The repaired window sits at x=71 with width 1200, so its close button
        // would be under the taskbar (right edge 1271 > 1232).
        assert_eq!(
            fit_window_to_work_area((0, 0, 1232, 800), (71, 5), (1200, 800)),
            ((1200, 800), (32, 0))
        );
    }

    #[test]
    fn a_window_larger_than_the_work_area_is_shrunk_to_fit() {
        assert_eq!(
            fit_window_to_work_area((0, 0, 1366, 728), (100, 100), (1200, 800)),
            ((1200, 728), (100, 0))
        );
    }

    #[test]
    fn a_secondary_monitor_with_negative_origin_clamps_to_its_work_area() {
        assert_eq!(
            fit_window_to_work_area((-1280, 0, 1280, 960), (-1300, -40), (1200, 800)),
            ((1200, 800), (-1280, 0))
        );
    }
}
