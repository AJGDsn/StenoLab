"""Tests for the colour palettes and fonts."""
import pathlib
import sys
import tkinter as tk
from tkinter import font as tkfont

import pytest

from ui import theme
from ui.theme import DARK, LIGHT

REPO = pathlib.Path(__file__).resolve().parents[2]


def _luminance(colour):
    """Relative luminance of a #rrggbb colour (WCAG 2)."""
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(a, b):
    light, dark = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_the_light_tables_stripes_stand_out_as_much_as_the_dark_ones():
    # The light stripe was #f7f9fb on white: drawn, but too faint to see.
    # #eff2f6 (contrast 1.12) was still invisible on the owner's Mac screen.
    dark = _contrast(DARK["bg_panel"], DARK["bg_alt"])
    light = _contrast(LIGHT["bg_panel"], LIGHT["bg_alt"])
    assert light >= dark, f"light stripes {light:.3f} vs dark {dark:.3f}"
    assert light >= 1.2, f"light stripes {light:.3f} are too faint to see"


# --- Fonts ------------------------------------------------------------------------

def test_the_app_names_its_text_font_in_one_place():
    # "Segoe UI" was written out in some 45 places; on a Mac it does not
    # exist and Tk quietly put the system font in its place.
    named = [f"{path.relative_to(REPO)}:{n}"
             for path in [REPO / "main.py", *sorted((REPO / "ui").glob("*.py"))]
             if path.name != "theme.py"
             for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
             if '"Segoe UI"' in line]
    assert named == []


def test_the_pc_keeps_segoe_ui_at_its_sizes(monkeypatch):
    monkeypatch.setattr(theme, "MAC", False)
    assert theme.ui_font(9) == ("Segoe UI", 9, "normal")
    assert theme.ui_font(10, "bold") == ("Segoe UI", 10, "bold")


@pytest.mark.skipif(sys.platform != "darwin", reason="the Mac's font")
def test_on_a_mac_the_text_font_is_the_systems_own():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk is not available")
    try:
        root.withdraw()
        system = tkfont.nametofont("TkDefaultFont", root=root).actual()
        for size, weight in ((9, "normal"), (10, "normal"), (10, "bold")):
            shown = tkfont.Font(root, font=theme.ui_font(size, weight)).actual()
            assert shown["family"] == system["family"], "asked for a font this Mac has"
            assert (shown["size"], shown["weight"]) == (size, weight)
    finally:
        root.destroy()


# --- Entry boxes ------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["dark", "light"])
def test_entry_box_corners_are_not_the_default_light_grey(mode):
    # The clam theme leaves out a text box's four corner pixels when it draws
    # the border, and the box's own background shows there.  Unset, that is
    # clam's light grey, a pale dot at each corner on a dark panel.
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk is not available")
    try:
        root.withdraw()
        theme.apply_steno_theme(root, mode)
        style = tk.ttk.Style(root)
        assert style.lookup("TEntry", "background") == theme.C["border"]
    finally:
        theme.apply_theme(root, "dark")
        root.destroy()
