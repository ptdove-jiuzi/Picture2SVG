# -*- coding: utf-8 -*-
"""Application entry: studio dark theme, Windows taskbar AppUserModelID, system fonts, main window."""
import ctypes
import os
import sys

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

DARK_QSS = """
QWidget {
    background: #0F1523;
    color: #E2E8F0;
    font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog {
    background: #0B0F19;
}
QLabel {
    background: transparent;
}
QPushButton, QToolButton {
    background: #1E293B;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 5px 12px;
    color: #E2E8F0;
    font-weight: 600;
}
QPushButton:hover, QToolButton:hover {
    background: #28354C;
    border-color: #38BDF8;
}
QPushButton:disabled, QToolButton:disabled {
    background: #131B2E;
    color: #475569;
    border-color: #1E293B;
}
QComboBox {
    background: #161F33;
    border: 1px solid #2A3854;
    border-radius: 6px;
    padding: 4px 10px;
    color: #E2E8F0;
    min-height: 22px;
}
QComboBox:hover {
    border-color: #38BDF8;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background: #131B2E;
    border: 1px solid #334155;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
    outline: 0;
}
QLineEdit, QSpinBox, QDoubleSpinBox {
    background: #131B2E;
    border: 1px solid #2A3854;
    border-radius: 6px;
    padding: 5px 8px;
    color: #F1F5F9;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #38BDF8;
}
QListWidget {
    background: #0F1523;
    border: none;
}
QMenu {
    background: #131B2E;
    border: 1px solid #2A3854;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 14px;
    border-radius: 5px;
    color: #E2E8F0;
}
QMenu::item:selected {
    background: #2563EB;
    color: #FFFFFF;
}
QMenu::separator {
    height: 1px;
    background: #1E293B;
    margin: 4px 8px;
}
QProgressBar {
    background: #172033;
    border: 1px solid #263554;
    border-radius: 5px;
    text-align: center;
    color: #F8FAFC;
    font-weight: 700;
    font-size: 10.5px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #22D3EE, stop:1 #2563EB);
    border-radius: 4px;
}
QStatusBar {
    background: #0B0F19;
    color: #94A3B8;
    border-top: 1px solid #1E293B;
}
QTabWidget::pane {
    border: 1px solid #1E293B;
    border-radius: 8px;
    background: #111726;
}
QTabBar::tab {
    background: #131B2E;
    color: #94A3B8;
    border: 1px solid #1E293B;
    border-bottom: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    padding: 7px 16px;
    margin-right: 3px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background: #2563EB;
    color: #FFFFFF;
    border-color: #38BDF8;
}
QToolTip {
    background: #0F172A;
    color: #F1F5F9;
    border: 1px solid #38BDF8;
    border-radius: 5px;
    padding: 4px 8px;
}
QScrollBar:vertical {
    background: #0F1523;
    width: 8px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: #263554;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #38BDF8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #0F1523;
    height: 8px;
}
QScrollBar::handle:horizontal {
    background: #263554;
    border-radius: 4px;
}
"""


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
    app.setStyleSheet(DARK_QSS)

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
