# -*- coding: utf-8 -*-
"""Application entry: dark theme, high-DPI, main window."""
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

DARK_QSS = """
QWidget { background: #232329; color: #dcdce4; font-size: 13px; }
QMainWindow { background: #1b1b21; }
QToolBar { background: #232329; border: none; }
QLabel { background: transparent; }
QPushButton, QToolButton {
    background: #2e2e37; border: 1px solid #3a3a44; border-radius: 5px;
    padding: 5px 10px; color: #dcdce4;
}
QPushButton:hover, QToolButton:hover { background: #3a3a46; }
QPushButton:disabled, QToolButton:disabled { color: #6a6a74; }
QComboBox {
    background: #2e2e37; border: 1px solid #3a3a44; border-radius: 4px;
    padding: 4px 8px;
}
QComboBox QAbstractItemView { background: #26262e; selection-background-color: #3d5a80; }
QLineEdit, QSpinBox, QDoubleSpinBox {
    background: #2a2a32; border: 1px solid #3a3a44; border-radius: 4px; padding: 4px 6px;
}
QListWidget { background: #191920; border: none; }
QMenu { background: #26262e; border: 1px solid #3a3a44; }
QMenu::item:selected { background: #3d5a80; }
QProgressBar { background: #2a2a32; border: none; border-radius: 4px; }
QProgressBar::chunk { background: #4f9cf9; border-radius: 4px; }
QStatusBar { background: #1b1b21; color: #9a9aa6; }
QTabWidget::pane { border: 1px solid #3a3a44; border-radius: 4px; }
QTabBar::tab { background: #26262e; padding: 6px 14px; }
QTabBar::tab:selected { background: #3d5a80; }
QToolTip { background: #26262e; color: #dcdce4; border: 1px solid #3a3a44; }
QScrollBar:vertical { background: #1b1b21; width: 10px; }
QScrollBar::handle:vertical { background: #3a3a46; border-radius: 5px; }
QScrollBar:horizontal { background: #1b1b21; height: 10px; }
QScrollBar::handle:horizontal { background: #3a3a46; border-radius: 5px; }
"""


def main():
    if "--worker" in sys.argv:
        # packaged mode: relaunch of the executable as inference worker
        from picture2svg.core.worker import main as worker_main
        worker_main()
        return 0

    QApplication.setApplicationName("Picture2SVG")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_QSS)
    f = QFont("Microsoft YaHei UI")
    app.setFont(f)

    from picture2svg.ui.main_window import MainWindow
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
