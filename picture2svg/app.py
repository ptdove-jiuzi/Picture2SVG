# -*- coding: utf-8 -*-
"""Application entry: studio dark theme, Windows taskbar AppUserModelID, system fonts, main window."""
import ctypes
import os
import sys

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from picture2svg.ui.theme import apply_palette, build_qss, current_theme

DARK_QSS = build_qss("dark")


def ensure_system_fonts():
    """Ensure Windows system fonts are registered even under offscreen QPA."""
    if os.name == "nt":
        font_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        for fname in ("segoeui.ttf", "segoeuib.ttf", "msyh.ttc", "msyhbd.ttc"):
            fpath = os.path.join(font_dir, fname)
            if os.path.exists(fpath):
                QFontDatabase.addApplicationFont(fpath)


def main():
    if "--worker" in sys.argv:
        from picture2svg.core.worker import main as worker_main
        worker_main()
        return 0

    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "Baidu.UnlimitedSVG.Picture2SVG.1.0"
            )
        except Exception:
            pass

    QApplication.setApplicationName("Picture2SVG")
    app = QApplication(sys.argv)
    ensure_system_fonts()
    app.setStyle("Fusion")
    apply_palette(app, current_theme())
    app.setStyleSheet(build_qss(current_theme()))

    from picture2svg.ui.icons import app_icon
    app.setWindowIcon(app_icon())

    f = QFont("Segoe UI", 10)
    f.setFamilies(["Segoe UI", "Microsoft YaHei UI"])
    app.setFont(f)

    from picture2svg.ui.main_window import MainWindow
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
