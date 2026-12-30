#!/usr/bin/env python3
"""Entry point for Miyako Task Manager Widget & Desktop Pet."""

from __future__ import annotations

import argparse
import ctypes
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

import reminders as rem_mod
import stats
import storage
import updater
from paths import ASSETS_DIR, DATA_DIR, IS_FROZEN, RESOURCE_DIR
from pet_engine import MiyakoPetWindow
from task_widget import TaskWidgetWindow
from version import APP_VERSION

ICON_PATH = ASSETS_DIR / "ui" / "miyako.ico"
SERVER_NAME = "MiyakoTaskPetSingleInstance_v1"

HOTKEY_GHOST_ID = 0x4D4B  # "MK"


class WinHotkeyFilter(QAbstractNativeEventFilter):
    """Listen for Win32 global WM_HOTKEY Ctrl+Alt+G to toggle click-through mode."""

    def __init__(self, on_ghost_toggle) -> None:
        super().__init__()
        self._on_ghost_toggle = on_ghost_toggle

    def nativeEventFilter(self, event_type, message):
        if sys.platform == "win32" and event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                from ctypes import wintypes

                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0312 and msg.wParam == HOTKEY_GHOST_ID:  # WM_HOTKEY
                    self._on_ghost_toggle()
                    return True, 0
            except Exception:
                pass
        return False, 0


def register_global_hotkey() -> bool:
    if sys.platform != "win32":
        return False
    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    VK_G = 0x47
    try:
        return bool(ctypes.windll.user32.RegisterHotKey(None, HOTKEY_GHOST_ID, MOD_CONTROL | MOD_ALT, VK_G))
    except Exception:
        return False


def unregister_global_hotkey() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_GHOST_ID)
    except Exception:
        pass


class MiyakoAppController:
    def __init__(self, app: QApplication, demo_screenshot: str | None = None) -> None:
        self.app = app
        self.demo_screenshot = demo_screenshot
        self.settings = storage.load_settings()
        self.tasks = storage.load_tasks()
        self.reminders = rem_mod.load_reminders()
        self.scheduler = rem_mod.ReminderScheduler(self.reminders)

        if demo_screenshot:
            # Show appearance drawer clearly in demo preview without overwriting user settings
            self.settings = dict(self.settings)
            self.settings["show_settings_drawer"] = True
            self.settings["collapsed"] = False

        icon = QIcon(str(ICON_PATH)) if ICON_PATH.exists() else QIcon()
        if not icon.isNull():
            app.setWindowIcon(icon)

        self.widget = TaskWidgetWindow(self.settings, self.tasks, self.reminders)
        self.pet = MiyakoPetWindow(self.settings)
        self.pet.update_widget_rect(self.widget.card_global_rect())

        # Cross-wire widget <-> pet <-> reminders
        self.widget.geometry_changed.connect(self.pet.update_widget_rect)
        self.widget.task_completed.connect(self.pet.on_task_completed)
        self.widget.task_added.connect(self.pet.on_task_added)
        self.widget.focus_started.connect(self.pet.on_focus_started)
        self.widget.focus_completed.connect(self.pet.on_focus_completed)
        self.widget.pet_settings_changed.connect(self.pet.apply_settings)
        self.widget.summon_pet_requested.connect(self.pet.summon_to_widget)
        self.widget.reminders_updated.connect(self.scheduler.set_reminders)
        self.widget.test_reminder_requested.connect(self._on_reminder_fired)
        self.widget.snooze_reminders_requested.connect(self._on_snooze_toggled)
        self.widget.character_selected.connect(self._on_character_selected_from_ui)
        self.widget.check_updates_requested.connect(lambda: self._check_updates(manual=True))
        self.widget.install_update_requested.connect(self._install_update)
        self.widget.hide_requested.connect(self._hide_widget_to_tray)
        self.widget.quit_requested.connect(self.quit)

        self.pet.toggle_widget_requested.connect(self._toggle_widget_visibility)
        self.pet.open_reminders_requested.connect(self.widget.open_reminders_panel)
        self.pet.open_summary_requested.connect(self.widget.open_summary_panel)
        self.pet.motivation_requested.connect(self._trigger_motivation)
        self.pet.snooze_toggled.connect(self._on_snooze_toggled)
        self.pet.character_changed.connect(self._on_character_changed_from_pet)
        self.pet.quit_requested.connect(self.quit)
        self.widget.summary_exported.connect(
            lambda _p: self.pet.say("Итоги сохранены в файл! 📊", duration=3.2, force=True)
        )

        self._upd_checker: updater.UpdateCheckerThread | None = None
        self._upd_downloader: updater.UpdateDownloaderThread | None = None
        self._git_updater: updater.GitSelfUpdaterThread | None = None
        self._manual_update_check = False

        self._upd_timer = QTimer(self.app)
        self._upd_timer.setInterval(4 * 3600 * 1000)
        self._upd_timer.timeout.connect(lambda: self._check_updates(manual=False))

        self.scheduler.reminder_triggered.connect(self._on_reminder_fired)
        if not demo_screenshot:
            self.scheduler.start()
            if self.settings.get("auto_check_updates", True):
                QTimer.singleShot(5000, lambda: self._check_updates(manual=False))
                self._upd_timer.start()
            QTimer.singleShot(9000, self._check_prev_month_summary_notice)

        # System Tray
        self.tray = QSystemTrayIcon(icon, app)
        self.tray.setToolTip("Мияко • Задачи и питомец (Ctrl+Alt+G — сквозной режим)")
        self._build_tray_menu()
        self.tray.activated.connect(self._on_tray_activated)
        if not demo_screenshot and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

        # Global Hotkey Ctrl+Alt+G
        self._hotkey_filter = WinHotkeyFilter(self._toggle_ghost_mode)
        if not demo_screenshot:
            app.installNativeEventFilter(self._hotkey_filter)
            register_global_hotkey()

        # Single-instance listener
        self._server: QLocalServer | None = None
        if not demo_screenshot:
            QLocalServer.removeServer(SERVER_NAME)
            self._server = QLocalServer(app)
            self._server.listen(SERVER_NAME)
            self._server.newConnection.connect(self._on_second_instance)

        self.widget.show()
        if self.settings.get("pet_visible", True) or demo_screenshot:
            self.pet.show()

        if demo_screenshot:
            self.pet.update_widget_rect(self.widget.card_global_rect())
            self.pet.force_pose(
                "celebrate",
                frame_idx=16,
                bubble_text="Ура! Всё готово! ✨",
                perch=False,
            )
            # Position pet right beside the task widget on primary screen for clean preview crop
            cr = self.widget.card_global_rect()
            self.pet._foot_x = float(cr.left() - 120)
            self.pet._foot_y = float(cr.bottom())
            self.pet._facing = 1
            self.pet._sync_window_to_foot()
            self.pet.update()
            QTimer.singleShot(950, self._capture_demo_screenshot)

    def _build_tray_menu(self) -> None:
        menu = QMenu()
        self.act_show = QAction("Показать / скрыть виджет", menu)
        self.act_show.triggered.connect(self._toggle_widget_visibility)
        menu.addAction(self.act_show)

        self.act_ghost = QAction("Сквозной режим (Ctrl+Alt+G)", menu)
        self.act_ghost.setCheckable(True)
        self.act_ghost.triggered.connect(self._toggle_ghost_mode)
        menu.addAction(self.act_ghost)

        menu.addSeparator()
        self.act_pet = QAction("Показывать Мияко", menu)
        self.act_pet.setCheckable(True)
        self.act_pet.setChecked(bool(self.settings.get("pet_visible", True)))
        self.act_pet.triggered.connect(self._toggle_pet_visibility)
        menu.addAction(self.act_pet)

        self.act_newyear = QAction("🎅 Новогодний скин Мияко", menu)
        self.act_newyear.setCheckable(True)
        self.act_newyear.setChecked(self.settings.get("pet_character") == "miyako_newyear")
        self.act_newyear.triggered.connect(self._toggle_newyear_skin)
        menu.addAction(self.act_newyear)

        act_summon = QAction("Позвать Мияко на виджет", menu)
        act_summon.triggered.connect(self.pet.summon_to_widget)
        menu.addAction(act_summon)

        act_rem = QAction("🔔 Напоминания…", menu)
        act_rem.triggered.connect(self.widget.open_reminders_panel)
        menu.addAction(act_rem)

        act_sum_m = QAction("📊 Итоги месяца…", menu)
        act_sum_m.triggered.connect(lambda: self.widget.open_summary_panel("month"))
        menu.addAction(act_sum_m)

        act_sum_y = QAction("🏆 Итоги года…", menu)
        act_sum_y.triggered.connect(lambda: self.widget.open_summary_panel("year"))
        menu.addAction(act_sum_y)

        act_motiv = QAction("✨ Сказать мотивацию", menu)
        act_motiv.triggered.connect(self._trigger_motivation)
        menu.addAction(act_motiv)

        act_reset = QAction("Сбросить позицию виджета", menu)
        act_reset.triggered.connect(self.widget.reset_position)
        menu.addAction(act_reset)

        act_upd = QAction(f"🔄 Проверить обновления (v{APP_VERSION})", menu)
        act_upd.triggered.connect(lambda: self._check_updates(manual=True))
        menu.addAction(act_upd)

        menu.addSeparator()
        act_quit = QAction("Выход", menu)
        act_quit.triggered.connect(self.quit)
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)

    def _toggle_widget_visibility(self) -> None:
        if self.widget.isVisible():
            self.widget.hide()
        else:
            self.widget.show()
            self.widget.raise_()
            self.widget.activateWindow()

    def _hide_widget_to_tray(self) -> None:
        self.widget.hide()
        if self.tray.isVisible():
            self.tray.showMessage(
                "Мияко • Задачи",
                "Виджет свёрнут в трей. Нажми на иконку Мияко или кликни дважды по кошке.",
                QSystemTrayIcon.Information,
                2500,
            )

    def _toggle_ghost_mode(self) -> None:
        new_state = not self.widget.ghost_mode
        self.widget.set_ghost_mode(new_state)
        self.act_ghost.setChecked(new_state)
        if not self.widget.isVisible():
            self.widget.show()
        self.pet.say("Сквозной режим ВКЛ" if new_state else "Сквозной режим ВЫКЛ", duration=2.2)

    def _toggle_pet_visibility(self, checked: bool) -> None:
        self.settings["pet_visible"] = checked
        self.widget.chk_pet_visible.setChecked(checked)
        self.pet.apply_settings(self.settings)
        storage.save_settings(self.settings)

    def _toggle_newyear_skin(self, checked: bool) -> None:
        cid = "miyako_newyear" if checked else "miyako"
        self.pet.switch_character(cid)

    def _on_character_selected_from_ui(self, char_id: str) -> None:
        self.pet.switch_character(char_id)
        if hasattr(self, "act_newyear"):
            self.act_newyear.setChecked(char_id == "miyako_newyear")

    def _on_character_changed_from_pet(self, char_id: str) -> None:
        self.widget.sync_character_selection(char_id)
        if hasattr(self, "act_newyear"):
            self.act_newyear.setChecked(char_id == "miyako_newyear")

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._toggle_widget_visibility()

    def _on_second_instance(self) -> None:
        if self._server:
            sock = self._server.nextPendingConnection()
            if sock:
                sock.close()
        self.widget.show()
        self.widget.raise_()
        self.widget.activateWindow()

    def _capture_demo_screenshot(self) -> None:
        out_path = Path(self.demo_screenshot or "")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        scr = QGuiApplication.primaryScreen()
        if scr:
            union = self.widget.geometry().united(self.pet.geometry()).adjusted(-36, -36, 36, 36)
            pix = scr.grabWindow(0, union.x(), union.y(), union.width(), union.height())
            pix.save(str(out_path))
        self.quit()

    def _on_reminder_fired(self, payload: dict) -> None:
        self.pet.on_reminder(payload)
        if payload.get("important") and self.settings.get("tray_reminders", True) and self.tray.isVisible():
            self.tray.showMessage(
                "Мияко напоминает 🐾",
                str(payload.get("message", "")),
                QSystemTrayIcon.Information,
                6000,
            )

    def _trigger_motivation(self) -> None:
        self.pet.on_reminder(self.scheduler.pick_motivation())

    def _on_snooze_toggled(self, checked: bool) -> None:
        if checked:
            self.scheduler.snooze(60)
            self.pet.set_snoozed_flag(True)
            self.widget.set_snooze_checked(True)
            self.pet.say("Напоминания на паузе 1 ч 😴", duration=2.5, force=True)
        else:
            self.scheduler.clear_snooze()
            self.pet.set_snoozed_flag(False)
            self.widget.set_snooze_checked(False)
            self.pet.say("Напоминания снова включены! 🔔", duration=2.5, force=True)

    def _check_updates(self, manual: bool = False) -> None:
        if self._upd_checker and self._upd_checker.isRunning():
            return
        self._manual_update_check = manual
        if manual:
            self.widget.set_update_status("Проверяю…")
        self._upd_checker = updater.UpdateCheckerThread(parent=self.app)
        self._upd_checker.update_available.connect(self._on_update_available)
        self._upd_checker.up_to_date.connect(self._on_up_to_date)
        self._upd_checker.check_failed.connect(self._on_update_check_failed)
        self._upd_checker.start()

    def _on_update_available(self, info: dict) -> None:
        ver = info.get("version") or info.get("tag_name") or ""
        self.widget.show_update_available(info)
        self.pet.say(f"Доступно обновление v{ver}! ✨", duration=4.5, force=True)
        if self.tray.isVisible():
            self.tray.showMessage(
                "Обновление Мияко ✨",
                f"Вышла версия v{ver}! Нажми «Обновить» в виджете.",
                QSystemTrayIcon.Information,
                6000,
            )

    def _on_up_to_date(self, ver: str) -> None:
        if self._manual_update_check:
            self.widget.set_update_status(f"Актуально (v{ver})")
            if self.tray.isVisible():
                self.tray.showMessage("Мияко • Обновления", f"У вас последняя версия v{ver}.", QSystemTrayIcon.Information, 3000)

    def _on_update_check_failed(self, err: str) -> None:
        if self._manual_update_check:
            self.widget.set_update_status("Нет связи")
            if self.tray.isVisible():
                self.tray.showMessage("Мияко • Обновления", f"Не удалось проверить: {err}", QSystemTrayIcon.Warning, 3500)

    def _check_prev_month_summary_notice(self) -> None:
        now = datetime.now()
        cur_ym = now.strftime("%Y-%m")
        if self.settings.get("last_summary_notified_month") == cur_ym:
            return
        prev_y, prev_m = (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)
        prev_sum = stats.compute_monthly_summary(self.tasks, self.widget.history, prev_y, prev_m)
        if prev_sum["completed_count"] >= 1:
            self.settings["last_summary_notified_month"] = cur_ym
            storage.save_settings(self.settings)
            self.pet.say("📊 Итоги прошлого месяца готовы! Нажми 📊", duration=5.0, force=True)

    def _install_update(self, info: dict) -> None:
        try:
            storage.backup_user_data("pre_update")
        except Exception:
            pass
        if IS_FROZEN:
            self._start_installer_download(info)
            return
        if (RESOURCE_DIR / ".git").exists():
            if self._git_updater and self._git_updater.isRunning():
                return
            self.widget.set_update_busy("Обновление из GitHub…")
            self._git_updater = updater.GitSelfUpdaterThread(repo_dir=RESOURCE_DIR, parent=self.app)
            self._git_updater.status_changed.connect(self.widget.set_update_busy)
            self._git_updater.update_finished.connect(self._on_git_update_finished)
            self._git_updater.update_failed.connect(self._on_update_download_failed)
            self._git_updater.start()
            return
        self._start_installer_download(info)

    def _start_installer_download(self, info: dict) -> None:
        if self._upd_downloader and self._upd_downloader.isRunning():
            return
        self.widget.set_update_progress(0)
        self._upd_downloader = updater.UpdateDownloaderThread(info, parent=self.app)
        self._upd_downloader.status_changed.connect(self.widget.set_update_busy)
        self._upd_downloader.progress.connect(self.widget.set_update_progress)
        self._upd_downloader.download_finished.connect(self._on_update_downloaded)
        self._upd_downloader.download_failed.connect(self._on_update_download_failed)
        self._upd_downloader.start()

    def _on_git_update_finished(self) -> None:
        try:
            updater.relaunch_current_python_app()
            self.quit()
        except Exception as exc:
            self.widget.set_update_status(f"Ошибка перезапуска: {exc}")

    def _on_update_downloaded(self, installer_path: str) -> None:
        try:
            self.widget.set_update_busy("Установка обновления…")
            updater.launch_silent_upgrade(installer_path)
            self.quit()
        except Exception as exc:
            self.widget.set_update_status(f"Ошибка запуска: {exc}")

    def _on_update_download_failed(self, err: str) -> None:
        self.widget.set_update_status(f"Ошибка: {err}")
        if self.tray.isVisible():
            self.tray.showMessage("Мияко • Ошибка обновления", err, QSystemTrayIcon.Warning, 5000)

    def quit(self) -> None:
        unregister_global_hotkey()
        try:
            self._upd_timer.stop()
        except Exception:
            pass
        try:
            self.scheduler.stop()
        except Exception:
            pass
        try:
            self.pet._timer.stop()
        except Exception:
            pass
        if self.tray.isVisible():
            self.tray.hide()
        if self._server:
            self._server.close()
        self.widget._allow_close = True
        self.widget.hide()
        self.widget.close()
        self.pet.hide()
        self.pet.close()
        self.app.exit(0)


def _already_running() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if sock.waitForConnected(250):
        sock.disconnectFromServer()
        return True
    return False


def _install_excepthook() -> None:
    import datetime
    import traceback

    log_path = DATA_DIR / "app.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    def _hook(exc_type, exc_val, exc_tb) -> None:
        ts = datetime.datetime.now().isoformat(timespec="seconds")
        tb = "".join(traceback.format_exception(exc_type, exc_val, exc_tb))
        try:
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"\n[{ts}] UNCAUGHT EXCEPTION:\n{tb}\n")
        except OSError:
            pass
        sys.__excepthook__(exc_type, exc_val, exc_tb)

    sys.excepthook = _hook


def main() -> int:
    _install_excepthook()
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo-screenshot", default=None, help="Capture preview screenshot and exit")
    args = parser.parse_args()

    if not args.demo_screenshot and _already_running():
        return 0

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Miyako Task Pet")
    _controller = MiyakoAppController(app, demo_screenshot=args.demo_screenshot)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
