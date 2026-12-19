"""
Tests for the toolbar's drawn icons, used on a Mac (whose fonts have no
plain folder or floppy-disk symbol, so the icons were emoji).
"""
import tkinter as tk
from tkinter import ttk

import pytest

from ui import shortcuts, theme
from ui.theme import C
from ui.toolbar import Toolbar
from ui.toolbar_icons import ICONS, IconButton

KEYS = ["open", "save", "add", "edit", "find", "bookmarks", "undo", "redo"]


@pytest.fixture(scope="module")
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk is not available")
    r.withdraw()
    theme.apply_steno_theme(r, "dark")
    yield r
    r.destroy()


@pytest.fixture
def mac_toolbar(root, monkeypatch):
    monkeypatch.setattr(shortcuts, "is_mac", lambda widget: True)
    called = []
    bar = Toolbar(root, {key: (lambda k=key: called.append(k)) for key in KEYS})
    bar.pack()
    root.update()
    yield bar, called
    bar.destroy()


def buttons(bar):
    found = []

    def walk(widget):
        for child in widget.winfo_children():
            if isinstance(child, (IconButton, ttk.Button)):
                found.append(child)
            walk(child)
    walk(bar)
    return found


def icon_colours(button):
    """The colours the icon's shapes are drawn in (not the hover background)."""
    colours = set()
    for item in button.find_withtag("icon"):
        for option in ("fill", "outline"):
            try:
                value = button.itemcget(item, option)
            except tk.TclError:
                continue
            if value:
                colours.add(value)
    return colours


def test_on_a_mac_every_toolbar_button_is_drawn(mac_toolbar):
    bar, _called = mac_toolbar
    drawn = buttons(bar)
    assert len(drawn) == 8
    assert all(isinstance(b, IconButton) for b in drawn), "no emoji or font glyphs"
    assert all(b.find_withtag("icon") for b in drawn), "each draws its shapes"


def test_there_is_a_drawing_for_every_toolbar_command():
    assert sorted(ICONS) == sorted(KEYS)


def test_the_pc_keeps_its_icon_font_buttons(root, monkeypatch):
    monkeypatch.setattr(shortcuts, "is_mac", lambda widget: False)
    bar = Toolbar(root, {})
    try:
        assert all(isinstance(b, ttk.Button) for b in buttons(bar))
    finally:
        bar.destroy()


def test_a_click_runs_the_command(mac_toolbar, root):
    bar, called = mac_toolbar
    root.deiconify()
    root.update()
    try:
        add = bar.buttons["add"]
        add.event_generate("<ButtonPress-1>", x=10, y=10, when="now")
        add.event_generate("<ButtonRelease-1>", x=10, y=10, when="now")
        root.update()
    finally:
        root.withdraw()
    assert called == ["add"]


def test_a_click_that_ends_off_the_button_runs_nothing(mac_toolbar, root):
    bar, called = mac_toolbar
    add = bar.buttons["add"]
    add.event_generate("<ButtonPress-1>", x=10, y=10, when="now")
    add.event_generate("<ButtonRelease-1>", x=-50, y=10, when="now")
    root.update()
    assert called == []


def test_save_undo_and_redo_start_disabled_and_do_nothing(mac_toolbar, root):
    bar, called = mac_toolbar
    for key in ("save", "undo", "redo"):
        bar.buttons[key].invoke()
        assert icon_colours(bar.buttons[key]) == {C["fg_dim"]}
    assert called == []
    assert icon_colours(bar.buttons["open"]) == {C["fg"]}


def test_the_main_window_can_turn_them_on(mac_toolbar):
    bar, called = mac_toolbar
    bar.refresh_undo_redo(can_undo=True, can_redo=False)
    bar.set_save_enabled(True)
    for key in ("save", "undo", "redo"):
        bar.buttons[key].invoke()
    assert called == ["save", "undo"]
    assert icon_colours(bar.buttons["undo"]) == {C["fg"]}
    assert icon_colours(bar.buttons["redo"]) == {C["fg_dim"]}


def test_hovering_lights_the_button(mac_toolbar, root):
    bar, _called = mac_toolbar
    find = bar.buttons["find"]
    root.deiconify()       # Tk drops pointer events sent to a hidden window
    root.update()
    try:
        find.event_generate("<Enter>", when="now")
        root.update()
        assert icon_colours(find) == {C["accent"]}
        assert find.itemcget("face", "fill") == C["accent_soft"]
        find.event_generate("<Leave>", when="now")
        root.update()
        assert icon_colours(find) == {C["fg"]}
    finally:
        root.withdraw()


def test_the_icons_follow_a_theme_switch(mac_toolbar, root):
    bar, _called = mac_toolbar
    try:
        theme.apply_theme(root, "light")
        assert icon_colours(bar.buttons["open"]) == {theme.LIGHT["fg"]}
        assert bar.buttons["open"]["background"] == theme.LIGHT["bg"]
    finally:
        theme.apply_theme(root, "dark")
    assert icon_colours(bar.buttons["open"]) == {theme.DARK["fg"]}
