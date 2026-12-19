"""
Tests for keyboard shortcuts: Command on a Mac, Ctrl on the PC.
"""
import tkinter as tk
from types import SimpleNamespace

import pytest

import logic.backup_store as backup_store
import logic.metadata_store as metadata_store
import logic.settings_store as settings_store
import main
from ui import shortcuts
from tests.ui.test_dictionary_tab_changes import make_tab


@pytest.fixture(scope="module")
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk is not available")
    r.withdraw()
    yield r
    r.destroy()


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(metadata_store, "METADATA_ROOT", str(tmp_path / "metadata"))
    monkeypatch.setattr(metadata_store, "LEGACY_METADATA_ROOT", str(tmp_path / "legacy"))
    monkeypatch.setattr(settings_store, "SETTINGS_PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings_store, "LEGACY_SETTINGS_PATH", str(tmp_path / "old.json"))
    monkeypatch.setattr(backup_store, "BACKUP_ROOT", str(tmp_path / "backups"))


def on_mac(root):
    return root.tk.call("tk", "windowingsystem") == "aqua"


# --- Type-ahead -----------------------------------------------------------------

def type_ahead_window(root, typed):
    """A stand-in main window whose active tab records what reaches its search."""
    tab = SimpleNamespace(type_ahead=lambda char=None, backspace=False: typed.append(char) or True)
    return SimpleNamespace(
        tk=root.tk, tabs={"t": tab}, focus_get=lambda: None,
        _get_active_tab=lambda: tab,
        _NON_TYPING_KEYSYMS=main.StenoApp._NON_TYPING_KEYSYMS,
    )


def key(char, state):
    return SimpleNamespace(keysym=char, char=char, state=state)


def test_a_command_shortcut_is_not_typed_into_the_search_on_a_mac(root, monkeypatch):
    # Tk on a Mac reports Command as state bit 0x8 and still gives the
    # letter, so Cmd-S typed "s" into the search instead of saving.
    monkeypatch.setattr(shortcuts, "is_mac", lambda widget: True)
    typed = []
    window = type_ahead_window(root, typed)

    assert main.StenoApp._maybe_route_type_ahead(window, key("s", 0x8)) is None
    assert typed == []


def test_num_lock_does_not_stop_type_ahead_on_the_pc(root, monkeypatch):
    # On Windows the same bit 0x8 is Num Lock, set on every keystroke.
    monkeypatch.setattr(shortcuts, "is_mac", lambda widget: False)
    typed = []
    window = type_ahead_window(root, typed)

    assert main.StenoApp._maybe_route_type_ahead(window, key("s", 0x8)) == "break"
    assert typed == ["s"]


# --- Window shortcuts ------------------------------------------------------------

ACTIONS = {
    "_save_current_dictionary": "s", "_open_dictionary": "o",
    "_open_add_entry_dialog": "n", "_open_edit_entry_dialog": "e",
    "_toggle_bookmark": "b", "_open_find_replace": "f", "_undo": "z",
}


@pytest.mark.parametrize("keysym, expected", [
    *[(k, action) for action, k in ACTIONS.items()],
    ("Z", "_redo"),          # Shift-Cmd-Z, the Mac's redo
    ("y", "_redo"),
])
def test_command_shortcuts_work_on_a_mac(root, keysym, expected):
    if not on_mac(root):
        pytest.skip("only a Mac has a Command key")
    called = []
    top = tk.Toplevel(root)
    try:
        app = SimpleNamespace(tk=root.tk, bind=top.bind,
                              **{name: (lambda n=name: called.append(n))
                                 for name in [*ACTIONS, "_redo"]})
        main.StenoApp._bind_shortcuts(app)
        field = tk.Frame(top, width=40, height=40)
        field.pack()
        top.update()
        field.focus_force()
        top.update()
        field.event_generate(f"<Command-KeyPress-{keysym}>", when="now")
        top.update()
    finally:
        top.destroy()

    assert called == [expected]


def test_command_e_on_the_table_opens_one_edit_dialog(root, tmp_path):
    if not on_mac(root):
        pytest.skip("only a Mac has a Command key")
    tab = make_tab(root, tmp_path, [("KAT", "cat")])
    tab.pack(fill="both", expand=True)
    root.deiconify()
    root.update()
    try:
        tab._select_rows([0])
        tab.sheet.MT.focus_force()
        root.update()
        tab.sheet.MT.event_generate("<Command-KeyPress-e>", when="now")
        root.update()
        dialogs = [w for w in tab.winfo_children() if isinstance(w, tk.Toplevel)]
        assert len(dialogs) == 1
    finally:
        for w in tab.winfo_children():
            if isinstance(w, tk.Toplevel):
                w.destroy()
        tab.pack_forget()
        root.withdraw()



def test_shortcut_labels_follow_the_platform(root, monkeypatch):
    monkeypatch.setattr(shortcuts, "is_mac", lambda widget: True)
    assert shortcuts.label(root, "s") == "⌘S"
    assert shortcuts.label(root, "z", shift=True) == "⇧⌘Z"
    monkeypatch.setattr(shortcuts, "is_mac", lambda widget: False)
    assert shortcuts.label(root, "s") == "Ctrl+S"
    assert shortcuts.label(root, "z", shift=True) == "Ctrl+Shift+Z"


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The real main window, on scratch settings, notes and backups."""
    monkeypatch.setattr(backup_store, "LEGACY_BACKUP_ROOT", str(tmp_path / "legacy-backups"))
    window = main.StenoApp()
    window.withdraw()
    window.update()
    yield window
    window.destroy()


def menu_accelerators(app):
    shown = {}
    for title, menu in app.menus:
        for i in range(menu.index("end") + 1):
            if menu.type(i) == "command" and menu.entrycget(i, "accelerator"):
                shown[menu.entrycget(i, "label")] = menu.entrycget(i, "accelerator")
    return shown


def test_menus_and_toolbar_name_the_mac_shortcuts(app):
    if not on_mac(app):
        pytest.skip("only a Mac has a Command key")
    # Native Mac menus read "Command-S" and draw it as ⌘S.
    shown = menu_accelerators(app)
    assert shown["Save Dictionary"] == "Command-S"
    assert shown["Redo"] == "Shift-Command-Z"
    assert not [a for a in shown.values() if "Ctrl" in a], shown
    tips = {key: tip.text for key, tip in app.toolbar.tooltips.items()}
    assert tips["save"] == "Save Dictionary  (⌘S)"
    assert tips["redo"] == "Redo  (⇧⌘Z)"
    assert not [t for t in tips.values() if "Ctrl" in t], tips


def test_the_replace_all_question_names_the_mac_undo(root, tmp_path, monkeypatch):
    if not on_mac(root):
        pytest.skip("only a Mac has a Command key")
    from tkinter import messagebox
    from ui.find_replace_dialog import FindReplaceDialog
    asked = []
    monkeypatch.setattr(messagebox, "askyesno", lambda title, text, **k: asked.append(text) or False)
    tab = make_tab(root, tmp_path, [("KAT", "cat")])
    dlg = FindReplaceDialog(root, lambda: tab)
    try:
        dlg.field_var.set("Steno")
        dlg.find_var.set("KAT")
        dlg.replace_var.set("KAT/-S")
        dlg._replace_all()
    finally:
        dlg.destroy()

    assert asked and "⌘Z" in asked[0] and "Ctrl" not in asked[0]


# --- Deleting entries -------------------------------------------------------------

def test_command_backspace_is_not_taken_by_the_search_on_a_mac(root, monkeypatch):
    monkeypatch.setattr(shortcuts, "is_mac", lambda widget: True)
    typed = []
    window = type_ahead_window(root, typed)
    event = SimpleNamespace(keysym="BackSpace", char="\x08", state=0x8)

    assert main.StenoApp._maybe_route_type_ahead(window, event) is None
    assert typed == []


def test_command_backspace_deletes_the_selected_entry_on_a_mac(root, tmp_path, monkeypatch):
    # A Mac keyboard's delete key is Backspace; ⌘⌫ deletes, as in the Finder.
    if not on_mac(root):
        pytest.skip("only a Mac has a Command key")
    from tkinter import messagebox
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("TKOG", "dog")])
    tab.pack(fill="both", expand=True)
    root.deiconify()
    root.update()
    try:
        tab._select_rows([0])
        tab.sheet.MT.focus_force()
        root.update()
        tab.sheet.MT.event_generate("<Command-KeyPress-BackSpace>", when="now")
        root.update()
    finally:
        tab.pack_forget()
        root.withdraw()

    assert [e["steno"] for e in tab.entries] == ["TKOG"]


def test_the_delete_menu_names_the_mac_key(app):
    if not on_mac(app):
        pytest.skip("only a Mac has a Command key")
    assert menu_accelerators(app)["Delete Selected"] == "Command-Backspace"



# --- Menu bar ---------------------------------------------------------------------

def menu_titles(bar):
    return [bar.entrycget(i, "label") for i in range(bar.index("end") + 1)
            if bar.type(i) == "cascade"]


def test_a_mac_gets_the_menus_at_the_top_of_the_screen(app):
    if not on_mac(app):
        pytest.skip("only a Mac has a screen-wide menu bar")
    bar = app.nametowidget(app["menu"])
    assert menu_titles(bar) == ["File", "Edit", "Tools", "View", "Window", "Help"]
    assert not getattr(app, "menubar", None), "no second menu bar inside the window"
    help_menu = bar.entrycget(bar.index("Help"), "menu")
    assert help_menu.endswith(".help"), "macOS adds its search box to this one"
    file_menu = dict(app.menus)["File"]
    labels = [file_menu.entrycget(i, "label") for i in range(file_menu.index("end") + 1)
              if file_menu.type(i) == "command"]
    assert "Exit" not in labels, "Quit StenoLab is in the StenoLab menu"


def test_the_pc_keeps_its_menus_inside_the_window(tmp_path, monkeypatch):
    monkeypatch.setattr(shortcuts, "is_mac", lambda widget: False)
    monkeypatch.setattr(backup_store, "LEGACY_BACKUP_ROOT", str(tmp_path / "legacy-backups"))
    window = main.StenoApp()
    try:
        window.withdraw()
        window.update()
        assert window["menu"] == ""
        assert [title for title, _menu, _label in window.menubar._items] == \
            ["File", "Edit", "Tools", "View", "Help"]
        assert menu_accelerators(window)["Save Dictionary"] == "Ctrl+S"
        assert menu_accelerators(window)["Delete Selected"] == "Del"
    finally:
        window.destroy()
