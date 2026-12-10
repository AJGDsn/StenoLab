"""
Tests for how the main window wires the tabs to files, notes and backups.
They call StenoApp's own methods on a stand-in window, so no window opens.
"""
import json
import tkinter as tk
from tkinter import filedialog, messagebox
from types import SimpleNamespace

import pytest

import logic.backup_store as backup_store
import logic.metadata_store as metadata_store
import logic.settings_store as settings_store
import main
from logic.dictionary_loader import load_dictionary_with_metadata
from logic.storage_paths import dictionary_identity
from ui.dictionary_tab import DictionaryTab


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
    monkeypatch.setattr(backup_store, "LEGACY_BACKUP_ROOT", str(tmp_path / "legacy-backups"))
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(messagebox, "showinfo", lambda *a, **k: None)
    monkeypatch.setattr(messagebox, "showerror", lambda *a, **k: None)


NOTE = {"comments": "my note", "brief": True, "date_added": "2020-01-01",
        "modified": "2020-01-01", "bookmarked": False, "frequency": 0}


def write_json(path, pairs):
    path.write_text(
        "{" + ",".join(f"{json.dumps(s)}: {json.dumps(e)}" for s, e in pairs) + "}",
        encoding="utf-8",
    )


def open_tab(root, path):
    entries, meta, _ = load_dictionary_with_metadata(str(path))
    tab = DictionaryTab(root, name=path.stem)
    tab.dict_path = str(path)
    tab.load_entries(entries, meta)
    tab.apply_search(tab.searchbar.get_config())
    return tab


def save_as(tab, new_path, monkeypatch):
    """File > Save As for `tab`, with the file dialog answered."""
    monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **k: str(new_path))
    app = SimpleNamespace(
        tabs={dictionary_identity(tab.dict_path): tab},
        _get_active_tab=lambda: tab,
        _tab_key_for_path=dictionary_identity,
        notebook=SimpleNamespace(tab=lambda *a, **k: None),
    )
    main.StenoApp._save_as_dictionary(app)


def test_save_as_takes_the_notes_to_the_new_file(root, tmp_path, monkeypatch):
    original = tmp_path / "mine.json"
    write_json(original, [("KAT", "cat")])
    metadata_store.save_metadata(str(original), {"KAT": dict(NOTE)})
    tab = open_tab(root, original)

    copy = tmp_path / "mine-copy.json"
    save_as(tab, copy, monkeypatch)     # nothing was edited first

    assert tab.dict_path == str(copy)
    assert metadata_store.load_metadata(str(copy))["KAT"]["comments"] == "my note"
    assert metadata_store.load_metadata(str(original))["KAT"]["comments"] == "my note"


def test_save_as_over_another_dictionary_replaces_its_notes(root, tmp_path, monkeypatch):
    other = tmp_path / "proposed.json"
    write_json(other, [("KAT", "kat")])
    metadata_store.save_metadata(str(other), {"KAT": dict(NOTE, comments="for the other")})
    original = tmp_path / "mine.json"
    write_json(original, [("KAT", "cat")])
    tab = open_tab(root, original)

    save_as(tab, other, monkeypatch)

    assert json.loads(other.read_text(encoding="utf-8")) == {"KAT": "cat"}
    assert metadata_store.load_metadata(str(other))["KAT"]["comments"] == ""
    # The notes that were replaced are in the backup taken before the save.
    [backup] = backup_store.list_backups(str(other))
    with open(backup["metadata_path"], encoding="utf-8") as f:
        assert json.load(f)["KAT"]["comments"] == "for the other"


def test_a_mac_quit_request_goes_through_the_close_routine(root):
    # Cmd-Q, Quit in the menu or the Dock, logging out: Tk on a Mac calls
    # ::tk::mac::Quit for these and, if nothing defines it, exits at once.
    if root.tk.call("tk", "windowingsystem") != "aqua":
        pytest.skip("only a Mac sends quit requests this way")
    closed = []
    app = SimpleNamespace(tk=root.tk, createcommand=root.createcommand,
                          _on_close=lambda: closed.append(True))
    try:
        main.StenoApp._route_quit_requests(app)
        root.tk.eval("::tk::mac::Quit")
    finally:
        if root.tk.eval("info commands ::tk::mac::Quit"):
            root.deletecommand("::tk::mac::Quit")

    assert closed == [True]


def test_the_status_bar_counts_the_active_tab_when_another_tab_changes():
    # Copy to / Move to change a tab that is not the one in front.
    shown = []
    app = SimpleNamespace(
        _get_active_tab=lambda: SimpleNamespace(entries=[{}, {}, {}]),
        statusbar=SimpleNamespace(update_status=lambda entries: shown.append(entries)),
        _refresh_unsaved_status=lambda: None,
        _refresh_undo_buttons=lambda: None,
    )

    main.StenoApp._on_entries_changed(app, 50)      # the other tab now has 50

    assert shown == [3]
