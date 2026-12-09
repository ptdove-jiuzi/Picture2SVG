# -*- coding: utf-8 -*-
"""UI Theme (Dark/Light), AnimatedSegmentedBar & GitHub Updater Verification + Screenshot Suite."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from picture2svg.app import ensure_system_fonts  # noqa: E402
from picture2svg.core import updater  # noqa: E402
from picture2svg.i18n import set_lang  # noqa: E402
from picture2svg.settings import SETTINGS  # noqa: E402
from picture2svg.svg.document import SVGDocument  # noqa: E402
from picture2svg.ui.download_bus import ENV_SCANNER, UPDATE_MANAGER  # noqa: E402
from picture2svg.ui.icons import app_icon  # noqa: E402
from picture2svg.ui.main_window import MainWindow  # noqa: E402
from picture2svg.ui.settings_dialog import SettingsDialog  # noqa: E402
from picture2svg.ui.theme import build_qss, current_theme, set_theme  # noqa: E402


def _make_sample_assets(tmp_dir: str):
    """Create a vibrant sample raster image and matching multi-layer SVG for split screenshots."""
    img_path = os.path.join(tmp_dir, "sample_studio.png")
    im = Image.new("RGBA", (600, 440), (242, 246, 252, 255))
    d = ImageDraw.Draw(im)
    # Sky gradient bands
    d.rectangle([0, 0, 600, 270], fill=(208, 228, 252, 255))
    # Sun / badge
    d.ellipse([430, 50, 520, 140], fill=(251, 191, 36, 255))
    # Rolling hills
    d.polygon([(0, 270), (190, 175), (380, 270)], fill=(79, 134, 247, 255))
    d.polygon([(210, 270), (420, 155), (600, 270)], fill=(59, 112, 224, 255))
    # Foreground card / studio monolith
    d.rounded_rectangle([140, 200, 460, 390], radius=24, fill=(255, 255, 255, 255), outline=(99, 102, 241, 255), width=4)
    d.ellipse([180, 235, 290, 345], fill=(16, 185, 129, 255))
    d.polygon([(310, 340), (365, 235), (425, 340)], fill=(139, 92, 246, 255))
    im.save(img_path, "PNG")

    svg_text = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 440" width="600" height="440">'
        '<rect x="0" y="0" width="600" height="440" fill="#F2F6FC"/>'
        '<rect x="0" y="0" width="600" height="270" fill="#D0E4FC"/>'
        '<circle cx="475" cy="95" r="45" fill="#FBBF24"/>'
        '<path d="M 0 270 L 190 175 L 380 270 Z" fill="#4F86F7"/>'
        '<path d="M 210 270 L 420 155 L 600 270 Z" fill="#3B70E0"/>'
        '<rect x="140" y="200" width="320" height="190" rx="24" fill="#FFFFFF" stroke="#6366F1" stroke-width="4"/>'
        '<circle cx="235" cy="290" r="55" fill="#10B981"/>'
        '<path d="M 310 340 L 365 235 L 425 340 Z" fill="#8B5CF6"/>'
        '</svg>'
    )
    doc = SVGDocument(svg_text, True, svg_text)
    return img_path, doc


def main():
    app = QApplication(sys.argv)
    ensure_system_fonts()
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())
    f = QFont("Segoe UI", 10)
    f.setFamilies(["Segoe UI", "Microsoft YaHei UI"])
    app.setFont(f)

    shots_dir = os.path.join(ROOT, "scripts", "ui_shots")
    os.makedirs(shots_dir, exist_ok=True)
    orig_settings = dict(SETTINGS)

    win = None
    dlg = None
    try:
        set_lang("en")

        print("==========================================================")
        print("1. TESTING THEME ENGINE (DARK <-> LIGHT QSS & PERSISTENCE)")
        print("==========================================================")
        qss_dark = build_qss("dark")
        qss_light = build_qss("light")
        assert qss_dark and qss_light and qss_dark != qss_light
        assert "#0D1117" in qss_dark
        assert "#F3F5F9" in qss_light

        set_theme("light")
        assert current_theme() == "light"
        assert SETTINGS.get("theme") == "light"
        set_theme("dark")
        assert current_theme() == "dark"
        assert SETTINGS.get("theme") == "dark"
        print("  [PASS] Theme QSS generation, live toggle, and persistence verified.")

        print("\n==========================================================")
        print("2. TESTING MAIN WINDOW, SEGMENTED BAR & SCREENSHOTS")
        print("==========================================================")
        win = MainWindow()
        win.resize(1360, 840)
        win.show()
        app.processEvents()

        assert hasattr(win, "mode_bar")
        assert hasattr(win, "btn_theme")
        assert len(win.mode_bar.buttons) == 5

        for m in ("split", "side", "fade", "diff", "toggle", "split"):
            win.mode_buttons[m].click()
            app.processEvents()
            assert win.view._mode == m
            assert win.mode_bar._active == m

        # Empty-state screenshots (Dark & Light)
        set_theme("dark")
        app.processEvents()
        win.grab().save(os.path.join(shots_dir, "v092_ui_dark_empty.png"))

        set_theme("light")
        app.processEvents()
        win.grab().save(os.path.join(shots_dir, "v092_ui_light_empty.png"))

        # Loaded split-view screenshots (Dark & Light)
        with tempfile.TemporaryDirectory() as tmp_dir:
            img_path, doc = _make_sample_assets(tmp_dir)
            win.load_image(img_path)
            win.doc = doc
            win.panel.set_document(doc)
            win.refresh_composite()
            win._update_start_state()
            assert len(doc.layers) == 8

            set_theme("dark")
            app.processEvents()
            win.grab().save(os.path.join(shots_dir, "v092_ui_dark_split.png"))

            set_theme("light")
            app.processEvents()
            win.grab().save(os.path.join(shots_dir, "v092_ui_light_split.png"))
        print("  [PASS] MainWindow empty + split Dark/Light screenshots captured.")

        print("\n==========================================================")
        print("3. TESTING GITHUB UPDATER LOGIC & LIVE RELEASE CHECK")
        print("==========================================================")
        import picture2svg
        assert picture2svg.__version__ == "0.9.2.2", picture2svg.__version__
        assert updater.parse_version("v0.9.2") == (0, 9, 2)
        assert updater.parse_version("v0.9.2.1") == (0, 9, 2, 1)
        assert updater.parse_version("v0.9.2.2") == (0, 9, 2, 2)
        assert updater.is_newer("0.9.2.1", "0.9.2") is True
        assert updater.is_newer("0.9.2.2", "0.9.2.1") is True
        assert updater.is_newer("0.9.2", "0.9.2.1") is False
        assert updater.is_newer("0.9.3", "0.9.2.1") is True
        assert updater.is_newer("0.9.3", "0.9.2") is True
        assert updater.is_newer("0.9.2", "0.9.2") is False
        assert updater.is_newer("0.10.0", "0.9.2") is True

        fake_assets = {
            "Picture2SVG.exe": {"url": "https://example.invalid/Picture2SVG.exe", "size": 1234},
            "Picture2SVG-Setup.exe": {"url": "https://example.invalid/Picture2SVG-Setup.exe", "size": 5678},
        }
        fake_rel = {"ok": True, "assets": fake_assets}
        with tempfile.TemporaryDirectory() as writable_dir:
            p_port = updater.choose_update_asset(
                fake_rel, frozen=True, exe_path=os.path.join(writable_dir, "Picture2SVG.exe")
            )
            assert p_port["mode"] == "replace_exe", p_port
            p_setup = updater.choose_update_asset(
                fake_rel, frozen=True, exe_path=os.path.join(writable_dir, "nonexistent_dir", "Picture2SVG.exe")
            )
            assert p_setup["mode"] == "run_installer", p_setup
            p_dev = updater.choose_update_asset(
                fake_rel, frozen=False, exe_path=os.path.join(writable_dir, "python.exe")
            )
            assert p_dev["mode"] == "download_only", p_dev

        bat = updater.build_replace_bat(r"C:\App\Picture2SVG.exe", r"C:\App\Picture2SVG.exe.new", 4321)
        assert "tasklist" in bat and "move /y" in bat and 'start ""' in bat

        live_older = updater.check_latest_release(current_version="0.9.1")
        assert live_older["ok"] is True, live_older
        assert updater.parse_version(live_older["latest_version"]) >= (0, 9, 2), live_older
        assert live_older["has_update"] is True, live_older
        assert len(live_older["assets"]) >= 1, live_older

        live_same = updater.check_latest_release(current_version=str(live_older["latest_version"]))
        assert live_same["ok"] is True, live_same
        assert live_same["has_update"] is False, live_same

        live_cur = updater.check_latest_release(current_version="0.9.2.2")
        assert live_cur["ok"] is True, live_cur
        assert live_cur["has_update"] is updater.is_newer(str(live_cur["latest_version"]), "0.9.2.2"), live_cur
        print(
            f"  [PASS] Live GitHub check ok (source={live_older['source']}, "
            f"latest={live_older['latest_version']}, assets={list(live_older['assets'].keys())})."
        )

        print("\n==========================================================")
        print("4. TESTING SETTINGS UPDATES TAB & DARK/LIGHT SCREENSHOTS")
        print("==========================================================")
        UPDATE_MANAGER.last_release = dict(live_older)
        if not UPDATE_MANAGER.last_release.get("notes"):
            UPDATE_MANAGER.last_release["notes"] = (
                "• Dark Obsidian & Light Cloud Studio themes\n"
                "• Smooth UI animations & segmented mode pill\n"
                "• GitHub auto-check & one-click updater"
            )
        set_theme("dark")
        dlg = SettingsDialog(SETTINGS, initial_tab=5)
        dlg.show()
        app.processEvents()
        assert dlg.upd_install_btn.isEnabled() is True
        assert updater.RELEASES_PAGE.startswith("https://github.com/")
        dlg.grab().save(os.path.join(shots_dir, "v092_settings_dark_updates.png"))

        # Test theme combo toggle inside SettingsDialog
        idx_light = dlg.theme_combo.findData("light")
        assert idx_light >= 0
        dlg.theme_combo.setCurrentIndex(idx_light)
        app.processEvents()
        assert current_theme() == "light"
        dlg.grab().save(os.path.join(shots_dir, "v092_settings_light_updates.png"))
        print("  [PASS] SettingsDialog Updates & About tab verified in Dark and Light themes.")

        print("\n==========================================================")
        print("UI THEME, ANIMATION & GITHUB UPDATER TESTS PASSED 100%!")
        print("==========================================================")
    finally:
        SETTINGS.clear()
        SETTINGS.update(orig_settings)
        SETTINGS["theme"] = orig_settings.get("theme", "dark")
        SETTINGS["language"] = orig_settings.get("language", "en")
        SETTINGS.save()
        set_theme(SETTINGS["theme"])
        set_lang(SETTINGS["language"])

        if dlg is not None and dlg.runtime_widget._probe_thread and dlg.runtime_widget._probe_thread.isRunning():
            dlg.runtime_widget._probe_thread.wait(10000)
        ENV_SCANNER.wait(15000)
        UPDATE_MANAGER.wait_all(15000)
        if dlg is not None:
            dlg.close()
        if win is not None:
            win.close()
        app.processEvents()


if __name__ == "__main__":
    main()
