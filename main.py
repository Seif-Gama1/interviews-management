# add available food in a note in تجهيز الغداء menu

# python -m PyInstaller --onedir --windowed --name interviews --icon assets/logo.ico --contents-directory . --collect-all piper_tts --collect-all piper --add-data "assets:assets" 
# --add-data "data/unit_data.xlsx:data" --add-data "config.json:." --add-data "ar_JO-*.onnx*:." main.py

# new v1
# python -m PyInstaller --onedir --windowed --name interviews --icon assets/logo.ico --contents-directory . --collect-all piper_tts --collect-all piper --add-data "assets;assets" --add-data "data/unit_data.xlsx;data" --add-data "config.json;." --add-data "ar_JO-clartts-medium.onnx;." --add-data "ar_JO-clartts-medium.onnx.json;." main.py

# new v2
# python -m PyInstaller --onedir --windowed --name interviews --icon assets/logo.ico --contents-directory . --collect-all piper_tts --collect-all piper --add-data "assets;assets" --add-data "data/unit_data.xlsx;data" --add-data "config.json;." --add-data "ar_JO-clartts-medium.onnx;." --add-data "ar_JO-clartts-medium.onnx.json;." main.py

# python -m PyInstaller --clean --noconfirm --onedir --windowed --name interviews --icon assets/logo.ico --contents-directory . --hidden-import PyQt6.QtMultimedia --distpath dist-no-tts --workpath build-no-tts --add-data "assets;assets" --add-data "data/unit_data.xlsx;data" --add-data "config.json;." main.py


# python -m PyInstaller --clean --noconfirm --onedir --windowed --name interviews --icon assets/logo.ico --contents-directory . --hidden-import PyQt6.QtMultimedia --distpath dist-no-tts --workpath build-no-tts --add-data "assets;assets" --add-data "data/unit_data.xlsx;data" --add-data "config.json;." main.py
"""منظومة الاستدعاء والمقابلات — entry point.  Run:  python main.py"""
import logging
import os
import sys
import traceback
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QFontDatabase, QIcon
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

from app import config, seed
from app.auth import Auth
from app.excel_db import DBError, ExcelDB
from app.login import LoginDialog
from app.shell import MainWindow
from app.store import Store
from app.ui import build_qss

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) \
    else Path(__file__).resolve().parent
log = logging.getLogger("unit_dashboard")


def load_fonts() -> None:
    """Drop Cairo / IBM Plex Sans Arabic .ttf files in assets/fonts and they load automatically."""
    for f in (ROOT / "assets" / "fonts").glob("*.[to]tf"):
        QFontDatabase.addApplicationFont(str(f))


def fatal(title: str, text: str) -> None:
    QMessageBox.critical(None, title, text)


class Controller:
    """login -> main window -> (log out) -> login ... ; closing the main window with X quits the app."""

    def __init__(self, app: QApplication, cfg: dict, windowed: bool = False, prefill_user: str = ""):
        self.app = app
        self.db = ExcelDB(cfg["db_path"], cfg["backup_keep"])
        self.auth = Auth(self.db)
        self.win: MainWindow | None = None
        self.windowed = windowed                         # dev: --windowed, so two copies fit on one screen
        self.prefill_user = prefill_user                 # dev: --user <username>

    def start(self) -> bool:
        try:
            self.db.ensure(seed.build)
        except DBError as e:
            fatal("خطأ في قاعدة البيانات", f"{e}\n\n{self.db.path}\n\nراجع إعداد db_path في ملف config.json")
            return False
        return self.show_login()

    def show_login(self) -> bool:
        try:
            dlg = LoginDialog(self.auth, prefill_user=self.prefill_user)
        except DBError as e:
            fatal("خطأ في قاعدة البيانات", str(e))
            return False
        if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.user:
            return False
        try:
            store = Store(self.db, dlg.user["full_name"])
        except DBError as e:
            fatal("خطأ في قاعدة البيانات", str(e))
            return False
        self.win = MainWindow(ROOT, store, self.auth, dlg.user)
        self.win.closed.connect(self._on_closed)
        if self.windowed:
            self.win.resize(1400, 860)
            self.win.show()
        else:
            self.win.resize(1600, 900)
            self.win.showFullScreen()                           # full screen instead of windowed
        return True

    def _on_closed(self, logged_out: bool) -> None:
        if self.win:
            self.win.deleteLater()
            self.win = None
        if logged_out:
            QTimer.singleShot(0, lambda: self.show_login() or self.app.quit())
        else:
            self.app.quit()

def _dev_args(argv: list[str]) -> tuple[bool, str, list[str]]:
    """Dev-only flags so two copies can run side by side from VS Code:
    `--windowed` (no fullscreen) and `--user <username>` (pre-fill the login box)."""
    windowed, prefill, rest, i = False, "", [argv[0]], 1
    while i < len(argv):
        if argv[i] == "--windowed":
            windowed = True
        elif argv[i] == "--user" and i + 1 < len(argv):
            prefill = argv[i + 1]
            i += 1
        else:
            rest.append(argv[i])
        i += 1
    return windowed, prefill, rest


def main() -> int:
    log_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "InterviewsManagement"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=log_dir / "app.log", level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    except OSError:
        try:
            logging.basicConfig(filename=ROOT / "app.log", level=logging.INFO,
                                format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
        except OSError:
            print("Unable to create the application log file.", file=sys.stderr)

    def excepthook(exc_type, exc, tb):                  # never let a bug silently kill the app
        log.error("unhandled", exc_info=(exc_type, exc, tb))
        traceback.print_exception(exc_type, exc, tb)
        try:
            QMessageBox.critical(None, "خطأ غير متوقع", f"{exc}\n\n(التفاصيل في ملف app.log)")
        except Exception:
            pass
    sys.excepthook = excepthook

    windowed, prefill_user, argv = _dev_args(sys.argv)
    app = QApplication(argv)
    app.setWindowIcon(QIcon(str(ROOT / "assets" / "logo.ico")))
    app.setApplicationName("منظومة الاستدعاء والمقابلات")
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)   # genuine RTL everywhere
    app.setQuitOnLastWindowClosed(False)                     # the Controller decides when to quit
    load_fonts()
    font = QFont()
    font.setFamilies(["Cairo", "IBM Plex Sans Arabic", "Segoe UI", "Tahoma", "Arial"])
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(build_qss())

    ctl = Controller(app, config.load(ROOT), windowed=windowed, prefill_user=prefill_user)
    if not ctl.start():
        return 0
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
