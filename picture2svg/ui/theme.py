# -*- coding: utf-8 -*-
"""Clean dark/light studio theme palettes, live QSS builder, and theme change bus."""
from typing import Callable, Dict, List, Optional

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from picture2svg.settings import SETTINGS

_THEME_LISTENERS: List[Callable[[str], None]] = []

THEMES: Dict[str, Dict[str, str]] = {
    "dark": {
        "name": "dark",
        "bg_app": "#0D1117",
        "bg_surface": "#141922",
        "bg_elevated": "#1B2230",
        "bg_hover": "#232C3D",
        "bg_input": "#0F141D",
        "bg_canvas": "#0B0E14",
        "border": "#263042",
        "border_subtle": "#1C2331",
        "text": "#EEF2F6",
        "text_secondary": "#9AA6B8",
        "text_muted": "#6B788E",
        "accent": "#3B82F6",
        "accent_hover": "#2563EB",
        "accent_soft": "#172540",
        "accent_border": "#3B82F6",
        "accent_text": "#93C5FD",
        "success": "#10B981",
        "success_hover": "#059669",
        "success_soft": "#0F2922",
        "success_border": "#195240",
        "success_text": "#6EE7B7",
        "danger": "#F43F5E",
        "danger_soft": "#2B141C",
        "danger_border": "#6E2336",
        "danger_text": "#FDA4AF",
        "ai": "#8B5CF6",
        "ai_hover": "#7C3AED",
        "ai_soft": "#241B40",
        "ai_border": "#5B3FA8",
        "ai_text": "#DDD6FE",
        "warn": "#F59E0B",
        "warn_soft": "#282012",
        "warn_text": "#FCD34D",
        "checker_a": "#121721",
        "checker_b": "#181F2C",
        "chip_bg": "rgba(17, 23, 34, 218)",
        "chip_border": "rgba(154, 166, 184, 72)",
        "chip_text": "#EEF2F6",
        "card_bg_0": "rgba(22, 28, 39, 235)",
        "card_bg_1": "rgba(16, 21, 30, 235)",
        "pill_bg": "rgba(13, 17, 23, 190)",
        "handle_bg": "rgba(17, 23, 34, 235)",
        "side_a_dot": "#3B82F6",
        "side_b_dot": "#8B5CF6",
    },
    "light": {
        "name": "light",
        "bg_app": "#F3F5F9",
        "bg_surface": "#FFFFFF",
        "bg_elevated": "#F7F9FC",
        "bg_hover": "#EBF0F7",
        "bg_input": "#FFFFFF",
        "bg_canvas": "#EEF1F6",
        "border": "#D8E0EC",
        "border_subtle": "#E6ECF4",
        "text": "#0F172A",
        "text_secondary": "#475569",
        "text_muted": "#7C8AA0",
        "accent": "#2563EB",
        "accent_hover": "#1D4ED8",
        "accent_soft": "#EFF6FF",
        "accent_border": "#93C5FD",
        "accent_text": "#1D4ED8",
        "success": "#059669",
        "success_hover": "#047857",
        "success_soft": "#ECFDF5",
        "success_border": "#86EFAC",
        "success_text": "#047857",
        "danger": "#E11D48",
        "danger_soft": "#FFF1F2",
        "danger_border": "#FECDD3",
        "danger_text": "#BE123C",
        "ai": "#7C3AED",
        "ai_hover": "#6D28D9",
        "ai_soft": "#F5F3FF",
        "ai_border": "#C4B5FD",
        "ai_text": "#5B21B6",
        "warn": "#D97706",
        "warn_soft": "#FFFBEB",
        "warn_text": "#B45309",
        "checker_a": "#F8FAFC",
        "checker_b": "#E8EDF5",
        "chip_bg": "rgba(255, 255, 255, 230)",
        "chip_border": "rgba(148, 163, 184, 110)",
        "chip_text": "#0F172A",
        "card_bg_0": "rgba(255, 255, 255, 245)",
        "card_bg_1": "rgba(247, 249, 252, 245)",
        "pill_bg": "rgba(243, 245, 249, 225)",
        "handle_bg": "rgba(255, 255, 255, 240)",
        "side_a_dot": "#2563EB",
        "side_b_dot": "#7C3AED",
    },
}


def current_theme() -> str:
    t = str(SETTINGS.get("theme", "dark") or "dark").lower()
    return t if t in THEMES else "dark"


def palette(name: Optional[str] = None) -> Dict[str, str]:
    key = name if (name in THEMES) else current_theme()
    return THEMES[key]


def build_qss(name: Optional[str] = None) -> str:
    p = palette(name)
    return f"""
QWidget {{
    background: {p['bg_app']};
    color: {p['text']};
    font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;
    font-size: 13px;
}}
QMainWindow, QDialog {{
    background: {p['bg_app']};
}}
QLabel {{
    background: transparent;
}}
QPushButton, QToolButton {{
    background: {p['bg_elevated']};
    border: 1px solid {p['border']};
    border-radius: 7px;
    padding: 5px 12px;
    color: {p['text']};
    font-weight: 600;
}}
QPushButton:hover, QToolButton:hover {{
    background: {p['bg_hover']};
    border-color: {p['accent']};
}}
QPushButton:disabled, QToolButton:disabled {{
    background: {p['bg_surface']};
    color: {p['text_muted']};
    border-color: {p['border_subtle']};
}}
QComboBox {{
    background: {p['bg_input']};
    border: 1px solid {p['border']};
    border-radius: 7px;
    padding: 4px 10px;
    color: {p['text']};
    min-height: 22px;
}}
QComboBox:hover {{
    border-color: {p['accent']};
}}
QComboBox::drop-down {{
    border: none;
    width: 20px;
}}
QComboBox QAbstractItemView {{
    background: {p['bg_surface']};
    border: 1px solid {p['border']};
    color: {p['text']};
    selection-background-color: {p['accent']};
    selection-color: #FFFFFF;
    outline: 0;
}}
QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{
    background: {p['bg_input']};
    border: 1px solid {p['border']};
    border-radius: 7px;
    padding: 5px 8px;
    color: {p['text']};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
    border-color: {p['accent']};
}}
QCheckBox {{
    spacing: 7px;
    color: {p['text']};
    background: transparent;
}}
QListWidget {{
    background: {p['bg_surface']};
    border: none;
}}
QMenu {{
    background: {p['bg_surface']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 24px 6px 14px;
    border-radius: 5px;
    color: {p['text']};
}}
QMenu::item:selected {{
    background: {p['accent']};
    color: #FFFFFF;
}}
QMenu::separator {{
    height: 1px;
    background: {p['border_subtle']};
    margin: 4px 8px;
}}
QProgressBar {{
    background: {p['bg_elevated']};
    border: 1px solid {p['border']};
    border-radius: 5px;
    text-align: center;
    color: {p['text']};
    font-weight: 700;
    font-size: 10.5px;
}}
QProgressBar::chunk {{
    background: {p['accent']};
    border-radius: 4px;
}}
QStatusBar {{
    background: {p['bg_surface']};
    color: {p['text_secondary']};
    border-top: 1px solid {p['border_subtle']};
}}
QTabWidget::pane {{
    border: 1px solid {p['border_subtle']};
    border-radius: 9px;
    background: {p['bg_surface']};
}}
QTabBar::tab {{
    background: {p['bg_elevated']};
    color: {p['text_secondary']};
    border: 1px solid {p['border_subtle']};
    border-bottom: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    padding: 7px 11px;
    margin-right: 3px;
    font-weight: 600;
}}
QTabBar::tab:hover {{
    color: {p['text']};
    background: {p['bg_hover']};
}}
QTabBar::tab:selected {{
    background: {p['accent']};
    color: #FFFFFF;
    border-color: {p['accent']};
}}
QToolTip {{
    background: {p['bg_surface']};
    color: {p['text']};
    border: 1px solid {p['accent']};
    border-radius: 6px;
    padding: 5px 9px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 0px;
}}
QScrollBar::handle:vertical {{
    background: {p['border']};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {p['accent']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
}}
QScrollBar::handle:horizontal {{
    background: {p['border']};
    border-radius: 4px;
}}
"""


def apply_palette(app, name: Optional[str] = None) -> None:
    """Sync Qt Fusion QPalette with the active theme so native arrows/scrollbars match cleanly."""
    if app is None:
        return
    p = palette(name)
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(p["bg_app"]))
    pal.setColor(QPalette.WindowText, QColor(p["text"]))
    pal.setColor(QPalette.Base, QColor(p["bg_input"]))
    pal.setColor(QPalette.AlternateBase, QColor(p["bg_elevated"]))
    pal.setColor(QPalette.Text, QColor(p["text"]))
    pal.setColor(QPalette.Button, QColor(p["bg_elevated"]))
    pal.setColor(QPalette.ButtonText, QColor(p["text"]))
    pal.setColor(QPalette.Highlight, QColor(p["accent"]))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.Mid, QColor(p["border"]))
    app.setPalette(pal)


def set_theme(name: str) -> None:
    if name not in THEMES:
        name = "dark"
    if SETTINGS.get("theme") != name:
        SETTINGS["theme"] = name
        SETTINGS.save()
    app = QApplication.instance()
    if app is not None:
        apply_palette(app, name)
        app.setStyleSheet(build_qss(name))
    for cb in list(_THEME_LISTENERS):
        try:
            cb(name)
        except Exception:
            pass


def on_theme_changed(cb: Callable[[str], None]) -> None:
    if cb not in _THEME_LISTENERS:
        _THEME_LISTENERS.append(cb)
