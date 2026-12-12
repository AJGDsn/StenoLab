"""
Regression tests for how edits change entries, metadata, undo and the
unsaved-changes flag.  They drive the real dialogs where the bugs were.
"""
import json
import tkinter as tk
from tkinter import messagebox

import pytest

import logic.backup_store as backup_store
import logic.metadata_store as metadata_store
import logic.settings_store as settings_store
from logic.dictionary_loader import load_dictionary_with_metadata
from ui.dictionary_tab import DictionaryTab
from ui.find_replace_dialog import FindReplaceDialog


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
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(messagebox, "showinfo", lambda *a, **k: None)


def make_tab(root, tmp_path, pairs, metadata=None):
    """Open a dictionary written from (steno, english) pairs, like main.py does."""
    path = tmp_path / "dict.json"
    path.write_text(
        "{" + ",".join(f"{json.dumps(s)}: {json.dumps(e)}" for s, e in pairs) + "}",
        encoding="utf-8",
    )
    if metadata:
        metadata_store.save_metadata(str(path), metadata)
    entries, meta, _ = load_dictionary_with_metadata(str(path))
    tab = DictionaryTab(root, name="dict")
    tab.dict_path = str(path)
    tab.load_entries(entries, meta)
    tab.apply_search(tab.searchbar.get_config())
    return tab


def _widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _widgets(child)


def save_dialog(tab, steno=None, english=None):
    """Fill the open Add/Edit dialog and press Save."""
    dlg = [w for w in tab.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    widgets = list(_widgets(dlg))
    fields = [w for w in widgets if w.winfo_class() == "TEntry"]
    for field, value in zip(fields, (steno, english)):
        if value is not None:
            field.delete(0, "end")
            field.insert(0, value)
    next(w for w in widgets
         if w.winfo_class() == "TButton" and w.cget("text") == "Save").invoke()


def edit(tab, entry, **values):
    tab._select_rows([tab.filtered_entries.index(entry)])
    tab._open_edit_dialog(entry)
    save_dialog(tab, **values)


def add(tab, steno, english):
    tab._open_add_dialog()
    save_dialog(tab, steno=steno, english=english)


NOTE = {"comments": "keep me", "brief": True, "date_added": "2020-01-01",
        "modified": "2020-01-01", "bookmarked": False, "frequency": 7}


def test_edit_does_not_write_metadata_before_the_dictionary_is_saved(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat")], {"KAT": dict(NOTE)})

    edit(tab, tab.entries[0], steno="KAEUT")

    # Discarding now must leave the saved dictionary and metadata consistent.
    assert list(metadata_store.load_metadata(tab.dict_path)) == ["KAT"]
    assert tab._json_dirty

    assert tab.save_json()
    on_disk = metadata_store.load_metadata(tab.dict_path)
    assert list(on_disk) == ["KAEUT"]
    assert on_disk["KAEUT"]["comments"] == "keep me"


def test_restroking_one_of_two_shared_rows_keeps_the_others_metadata(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("KAT", "kat")], {"KAT": dict(NOTE)})

    edit(tab, tab.entries[1], steno="KA*T")

    assert tab.metadata["KAT"]["comments"] == "keep me"
    assert tab.metadata["KA*T"]["comments"] == "keep me"

    tab.undo()
    assert tab.metadata["KAT"] == NOTE
    assert "KA*T" not in tab.metadata
    assert [e["steno"] for e in tab.entries] == ["KAT", "KAT"]


def test_adding_an_existing_steno_keeps_its_metadata_and_undo_restores_it(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat")], {"KAT": dict(NOTE)})

    add(tab, "KAT", "Kat")

    assert tab.metadata["KAT"]["comments"] == "keep me"
    assert tab.metadata["KAT"]["brief"] is True
    assert tab.metadata["KAT"]["date_added"] == "2020-01-01"

    tab.undo()
    assert tab.metadata["KAT"] == NOTE
    assert len(tab.entries) == 1


def test_deleting_one_shared_row_keeps_metadata_until_the_last_goes(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("KAT", "kat")], {"KAT": dict(NOTE)})

    tab._select_rows([tab.filtered_entries.index(tab.entries[0])])
    tab.delete_selected(confirm=False)
    assert tab.metadata["KAT"] == NOTE

    tab._select_rows([0])
    tab.delete_selected(confirm=False)
    assert "KAT" not in tab.metadata

    tab.undo()
    tab.undo()
    assert [e["english"] for e in tab.entries] == ["cat", "kat"]
    assert tab.metadata["KAT"] == NOTE


def test_received_entries_are_undoable_and_keep_the_tab_unsaved(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat")])

    tab.receive_entries([({"steno": "TKOG", "english": "dog"}, {})])
    edit(tab, tab.entries[0], english="cats")
    tab.undo()

    assert tab._json_dirty, "the copied-in TKOG entry is still unsaved"
    tab.undo()
    assert [e["steno"] for e in tab.entries] == ["KAT"]
    assert not tab._json_dirty


def test_replace_all_is_one_undoable_change(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("KAT", "kat"), ("TKOG", "dog")],
                   {"KAT": dict(NOTE)})
    dlg = FindReplaceDialog(root, lambda: tab)
    try:
        dlg.field_var.set("Steno")
        dlg.find_var.set("KAT")
        dlg.replace_var.set("KA*T")
        dlg._replace_all()
    finally:
        dlg.destroy()

    assert sorted(e["steno"] for e in tab.entries) == ["KA*T", "KA*T", "TKOG"]
    assert tab.metadata["KA*T"]["comments"] == "keep me"
    assert "KAT" not in tab.metadata
    assert tab._json_dirty

    tab.undo()
    assert sorted(e["steno"] for e in tab.entries) == ["KAT", "KAT", "TKOG"]
    assert tab.metadata["KAT"] == NOTE
    assert "KA*T" not in tab.metadata
    assert not tab._json_dirty


def test_replacement_text_is_inserted_exactly_as_typed(root, tmp_path):
    tab = make_tab(root, tmp_path, [("-G", "testing")])
    dlg = FindReplaceDialog(root, lambda: tab)
    try:
        dlg.find_var.set("ing")
        dlg.replace_var.set(r"\d\1{^\n^}")
        dlg._replace_all()
    finally:
        dlg.destroy()

    assert tab.entries[0]["english"] == r"test\d\1{^\n^}"


def _error_text(tab):
    dlg = [w for w in tab.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    return next(w for w in _widgets(dlg) if w.winfo_class() == "TLabel"
                and "Save again" in str(w.cget("text")))


def test_translation_edit_of_a_palantype_entry_is_not_blocked(root, tmp_path):
    tab = make_tab(root, tmp_path, [("PRAI^S", "praise")])

    edit(tab, tab.entries[0], english="praises")

    assert tab.entries[0]["english"] == "praises"


def test_invalid_new_steno_is_saved_on_the_second_press(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat")])
    tab._select_rows([0])
    tab._open_edit_dialog(tab.entries[0])

    save_dialog(tab, steno="AKT")
    assert tab.entries[0]["steno"] == "KAT", "first press only warns"
    assert _error_text(tab)

    save_dialog(tab)
    assert tab.entries[0]["steno"] == "AKT"


def test_copy_menu_labels_use_tab_names(root, tmp_path):
    class App:
        tabs = {}
    first = make_tab(root, tmp_path, [("KAT", "cat")])
    second = DictionaryTab(root, name="main")
    second.dict_path = str(tmp_path / "a" / "main.json")
    third = DictionaryTab(root, name="main")
    third.dict_path = str(tmp_path / "b" / "main.json")
    App.tabs = {"k1": first, "k2": second, "k3": third}
    first.winfo_toplevel = lambda: App

    assert sorted(first._get_other_tabs()) == ["main  (a)", "main  (b)"]


# --- Cached display rows and sort order ------------------------------------

def shown(tab, column):
    """Values the table currently shows in one column, top to bottom."""
    idx = tab.column_order.index(column)
    return [row[idx] for row in tab.sheet.get_sheet_data()]


def test_table_shows_edits_in_sorted_position_and_undo_restores_them(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("TKOG", "dog"), ("PWEUFRD", "bird")])
    assert shown(tab, "english") == ["bird", "cat", "dog"]

    edit(tab, next(e for e in tab.entries if e["english"] == "bird"), english="zebra")
    assert shown(tab, "english") == ["cat", "dog", "zebra"]

    tab.undo()
    assert shown(tab, "english") == ["bird", "cat", "dog"]


def test_changing_shared_metadata_redraws_every_row_on_that_steno(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("KAT", "kat")])
    entry = tab.entries[0]
    tab._select_rows([tab.filtered_entries.index(entry)])
    tab._open_edit_dialog(entry)
    dlg = [w for w in tab.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    next(w for w in _widgets(dlg) if w.winfo_class() == "Text").insert("1.0", "shared note")
    save_dialog(tab)

    assert shown(tab, "comments") == ["shared note", "shared note"]


def test_sort_order_survives_searching_and_clearing(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("TKOG", "dog"), ("KAUT", "caught")])
    tab._sort_by("steno")
    assert shown(tab, "steno") == ["KAT", "KAUT", "TKOG"]
    tab._sort_by("steno")  # second click reverses
    assert shown(tab, "steno") == ["TKOG", "KAUT", "KAT"]

    config = dict(tab.searchbar.get_config(), text_query="ca")
    tab.apply_search(config)
    assert shown(tab, "steno") == ["KAUT", "KAT"]
    tab.apply_search(dict(config, text_query=""))
    assert shown(tab, "steno") == ["TKOG", "KAUT", "KAT"]


def test_toggling_the_frequency_column_rebuilds_rows(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat")],
                   {"KAT": dict(NOTE)})
    width = len(tab.sheet.get_sheet_data()[0])
    tab.show_freq_column.set(True)
    tab._apply_freq_column(True)
    try:
        assert len(tab.sheet.get_sheet_data()[0]) == width + 1
        assert shown(tab, "F") == ["7"]
    finally:
        tab.show_freq_column.set(False)
        tab._apply_freq_column(False)


def test_bulk_metadata_change_shows_after_invalidate_all(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat")])
    tab.metadata["KAT"]["brief"] = True   # as frequency import does, in place
    tab.invalidate_all_cached()
    tab._apply_filters()
    assert shown(tab, "B") == ["✓"]


def test_fast_text_search_ignores_case_and_padding(root, tmp_path):
    # The fast path compares cached lowered, stripped translations; null
    # translations count as empty.
    pairs = [("KAT", "Cat"), ("KAUT", " caught "), ("TKOG", "dog"), ("SKAT", "scat"),
             ("TPHUL", None)]
    tab = make_tab(root, tmp_path, pairs)
    for method, query, expected in (
        ("Begins With", "ca", {"KAT", "KAUT"}),
        ("Contains", "at", {"KAT", "SKAT"}),
        ("Ends With", "ght", {"KAUT"}),
    ):
        tab.apply_search(dict(tab.searchbar.get_config(), text_query=query, text_method=method))
        assert {e["steno"] for e in tab.filtered_entries} == expected

    # After an edit the cache is rebuilt, so new text is searchable.
    tab.apply_search(dict(tab.searchbar.get_config(), text_query=""))
    edit(tab, next(e for e in tab.entries if e["steno"] == "TKOG"), english="cart")
    tab.apply_search(dict(tab.searchbar.get_config(), text_query="car", text_method="Begins With"))
    assert {e["steno"] for e in tab.filtered_entries} == {"TKOG"}


@pytest.mark.parametrize("column", ["english", "steno", "W", "comments", "B"])
@pytest.mark.parametrize("reverse", [False, True])
def test_incremental_sort_order_matches_a_full_sort(root, tmp_path, column, reverse):
    import random
    rng = random.Random(f"{column}{reverse}")
    words = ["cat", "dog", "bird", "a b", "Zed", "echo", "fox", "go on", "hat", "ink"]
    tab = make_tab(root, tmp_path, [(f"S{i}", rng.choice(words)) for i in range(40)])
    tab.sort_column, tab.sort_reverse = column, reverse
    tab._sorted_entries = None

    for _ in range(60):
        action = rng.choice(["add", "edit", "delete", "undo", "redo", "meta"])
        if action == "add":
            change = tab._begin_change("Add")
            steno = f"S{rng.randrange(60)}"
            change.add({"steno": steno, "english": rng.choice(words)})
            if steno not in tab.metadata:
                change.set_meta(steno, metadata_store.default_metadata("2020-01-01", "2020-01-01"))
            change.commit()
        elif action in ("edit", "meta") and tab.entries:
            entry = rng.choice(tab.entries)
            change = tab._begin_change("Edit")
            if action == "edit":
                change.update(entry, english=rng.choice(words))
            meta = dict(tab.metadata.get(entry["steno"]) or {})
            meta.update(comments=rng.choice(["", "x", "note"]), brief=rng.random() < 0.5)
            change.set_meta(entry["steno"], meta)
            change.commit()
        elif action == "delete" and tab.entries:
            change = tab._begin_change("Delete")
            change.remove([rng.choice(tab.entries)])
            change.commit()
        elif action == "undo":
            tab.undo()
        elif action == "redo":
            tab.redo()

        key = tab._sort_key(column)
        ordered = tab._entries_in_sort_order()
        assert sorted(map(id, ordered)) == sorted(map(id, tab.entries))
        keys = [key(e) for e in ordered]
        assert keys == sorted(keys, reverse=reverse)


# --- Following a selection across tabs ---------------------------------------

def select_cell(tab, entry, column):
    tab.sheet.deselect("all")
    tab.sheet.select_cell(tab.filtered_entries.index(entry), tab.column_order.index(column))


def selected(tab):
    sel = tab.sheet.get_currently_selected()
    return (tab.filtered_entries[sel.row]["steno"], sel.type_,
            tab.column_order[sel.column]) if sel else None


def test_follow_matches_translation_or_steno_by_selected_cell(root, tmp_path):
    source = make_tab(root, tmp_path, [("KAT", "cat"), ("TKOG", "Dog")])
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    target = make_tab(root, other_dir, [("KA*T", "CAT"), ("TKOEG", "dogs"), ("TKOG", "hound")])

    select_cell(source, source.entries[0], "english")
    assert target.follow(source.follow_target())
    assert selected(target) == ("KA*T", "cells", "english"), "exact match ignoring case"

    select_cell(source, source.entries[1], "english")
    target.follow(source.follow_target())
    assert selected(target) == ("TKOEG", "cells", "english"), "falls back to begins-with"

    select_cell(source, source.entries[1], "steno")
    target.follow(source.follow_target())
    assert selected(target) == ("TKOG", "cells", "steno"), "a steno cell matches by steno"

    source._select_rows([source.filtered_entries.index(source.entries[0])])
    target.follow(source.follow_target())
    assert selected(target)[:2] == ("KA*T", "rows"), "a whole row matches by translation"


def test_a_column_selection_from_sorting_is_not_followed(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("TKOG", "dog")])
    tab.sheet.select_column(tab.column_order.index("english"))
    assert tab.follow_target() is None


def test_follow_uses_cached_translations_when_nothing_is_filtered(root, tmp_path):
    source = make_tab(root, tmp_path, [("KAT", "Dogs")])
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    target = make_tab(root, other_dir, [("TKOG", " DOGS "), ("KAT", "cat")])
    select_cell(source, source.entries[0], "english")
    assert target.follow(source.follow_target())
    assert selected(target)[0] == "TKOG"


def test_follow_searches_only_visible_rows_and_leaves_state_when_unmatched(root, tmp_path):
    source = make_tab(root, tmp_path, [("KAT", "cat")])
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    target = make_tab(root, other_dir, [("KAT", "cat"), ("TKOG", "dog")])
    target.apply_search(dict(target.searchbar.get_config(), text_query="dog"))
    target.sheet.select_cell(0, 0)

    select_cell(source, source.entries[0], "english")
    assert not target.follow(source.follow_target())
    assert target.search_config["text_query"] == "dog", "search left as found"
    assert [e["steno"] for e in target.filtered_entries] == ["TKOG"]
    assert selected(target) == ("TKOG", "cells", "steno"), "selection left as found"


# --- Flexible column ----------------------------------------------------------

def test_comments_absorbs_width_changes_and_its_width_is_not_saved(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat")])
    tab.pack(fill="both", expand=True)
    root.geometry("1200x500")
    root.deiconify()
    root.update()
    try:
        def widths():
            return dict(zip(tab.column_order, tab.sheet.get_column_widths()))
        total = sum(widths().values())
        comments_before = widths()["comments"]

        english = tab.column_order.index("english")
        tab.sheet.column_width(english, widths()["english"] + 100, redraw=True)
        tab._on_column_resized()
        root.update()

        assert widths()["comments"] == pytest.approx(comments_before - 100, abs=2)
        assert sum(widths().values()) == pytest.approx(total, abs=2), "still fills the window"
        assert tab.column_widths["english"] == widths()["english"], "user's width persists"
        saved = settings_store.load_settings()["column_widths"]
        assert "comments" not in saved or saved["comments"] != widths()["comments"]
    finally:
        tab.pack_forget()
        root.withdraw()


def two_tabs(root, tmp_path, source_pairs, source_meta, target_pairs, target_meta=None):
    """Two open dictionaries, each in its own folder."""
    for folder in ("mine", "proposed"):
        (tmp_path / folder).mkdir()
    source = make_tab(root, tmp_path / "mine", source_pairs, source_meta)
    target = make_tab(root, tmp_path / "proposed", target_pairs, target_meta)
    return source, target


def test_moving_an_entry_onto_a_shared_steno_keeps_its_comment(root, tmp_path):
    source, target = two_tabs(
        root, tmp_path,
        [("KAT", "cat")], {"KAT": dict(NOTE)},
        [("KAT", "Kat")], {"KAT": {**NOTE, "comments": "theirs", "brief": False}},
    )

    source._select_rows([0])
    source._move_selected_to(target)

    assert source.entries == []
    assert [e["english"] for e in target.entries] == ["Kat", "cat"]
    # The note left the first dictionary with its entry, so it must arrive.
    assert target.metadata["KAT"]["comments"] == "theirs\nkeep me"
    assert target.metadata["KAT"]["brief"] is True

    target.undo()
    assert target.metadata["KAT"]["comments"] == "theirs"
    assert target.metadata["KAT"]["brief"] is False


def note(text):
    return {**NOTE, "comments": text, "brief": False, "frequency": 0}


def replace_all(root, tab, find, replacement, field="Steno"):
    dlg = FindReplaceDialog(root, lambda: tab)
    try:
        dlg.field_var.set(field)
        dlg.case_var.set(True)
        dlg.find_var.set(find)
        dlg.replace_var.set(replacement)
        dlg._replace_all()
    finally:
        dlg.destroy()


def test_replace_all_onto_an_existing_steno_keeps_both_comments(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("KA*T", "Kat")],
                   {"KAT": note("note on cat"), "KA*T": note("note on Kat")})

    replace_all(root, tab, "KAT", "KA*T")

    assert [e["steno"] for e in tab.entries] == ["KA*T", "KA*T"]
    assert tab.metadata["KA*T"]["comments"] == "note on Kat\nnote on cat"
    assert "KAT" not in tab.metadata

    tab.undo()
    assert tab.metadata["KAT"]["comments"] == "note on cat"
    assert tab.metadata["KA*T"]["comments"] == "note on Kat"


def test_replace_all_keeps_each_comment_when_a_new_steno_is_itself_renamed(root, tmp_path):
    # T -> TS renames KAT to KATS and, in the same pass, KATS to KATSS.
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("KATS", "cats")],
                   {"KAT": note("note on cat"), "KATS": note("note on cats")})

    replace_all(root, tab, "T", "TS")

    assert {e["english"]: e["steno"] for e in tab.entries} == {"cat": "KATS", "cats": "KATSS"}
    assert tab.metadata["KATS"]["comments"] == "note on cat"
    assert tab.metadata["KATSS"]["comments"] == "note on cats"
    assert "KAT" not in tab.metadata


def test_replace_all_never_leaves_an_entry_without_a_steno(root, tmp_path, monkeypatch):
    told = []
    monkeypatch.setattr(messagebox, "showinfo", lambda _title, text, **k: told.append(text))
    tab = make_tab(root, tmp_path, [("S", "is"), ("SAT", "sat")])

    replace_all(root, tab, "S", "")

    assert {e["english"]: e["steno"] for e in tab.entries} == {"is": "S", "sat": "AT"}
    assert "1 entry" in told[-1] and "left as" in told[-1]


def test_replace_moves_on_to_the_next_match(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("KOP", "copycat"), ("TKOG", "dogcat")])
    dlg = FindReplaceDialog(root, lambda: tab)
    try:
        dlg.field_var.set("Translation")
        dlg.find_var.set("cat")
        dlg.replace_var.set("cats")     # still matches after it is replaced
        dlg._find_next()
        for _press in range(3):
            dlg._replace()
    finally:
        dlg.destroy()

    assert sorted(e["english"] for e in tab.entries) == ["cats", "copycats", "dogcats"]


def selected_pairs(tab):
    return [(e["steno"], e["english"]) for e in tab._selected_entries()]


def test_filtering_with_several_rows_selected_does_not_fail(root, tmp_path):
    tab = make_tab(root, tmp_path, [(f"S{i}", f"w{i:02d}") for i in range(12)])
    tab._select_rows([2, 3, 4, 5, 6])
    tab.toggle_bookmark_selected()
    tab.filter_bookmarked.set(True)
    tab._apply_filters()            # the list gets shorter than the selection

    assert shown(tab, "steno") == ["S2", "S3", "S4", "S5", "S6"]


def test_deleting_a_block_of_rows_twice_does_not_fail(root, tmp_path):
    tab = make_tab(root, tmp_path, [(f"S{i}", f"w{i:02d}") for i in range(12)])
    for _press in range(2):
        tab._select_rows([3, 4, 5, 6])
        tab.delete_selected(confirm=False)

    assert len(tab.entries) == 4
    assert len(tab.sheet.get_sheet_data()) == 4


def test_selection_stays_on_the_edited_entry_when_it_moves(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("TKOG", "dog"), ("PWEUFRD", "bird")])
    bird = next(e for e in tab.entries if e["english"] == "bird")

    edit(tab, bird, english="zebra")        # sorts from the first row to the last

    assert selected_pairs(tab) == [("PWEUFRD", "zebra")]


def test_selection_follows_its_entry_through_sort_and_search(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("TKOG", "dog"),
                                    ("PWEUFRD", "bird"), ("TKOEG", "doge")])
    tab._select_rows([0])
    assert selected_pairs(tab) == [("PWEUFRD", "bird")]

    tab._sort_by("english")                 # a click on the heading reverses the order
    assert selected_pairs(tab) == [("PWEUFRD", "bird")]

    tab.apply_search(dict(tab.searchbar.get_config(), text_query="do"))
    assert selected_pairs(tab) == []        # bird is hidden; no other row takes its place


def test_refresh_does_not_select_the_other_row_on_the_same_steno(root, tmp_path):
    tab = make_tab(root, tmp_path, [("KAT", "cat"), ("KAT", "kat"), ("TKOG", "dog")])
    kat = next(e for e in tab.entries if e["english"] == "kat")
    tab._select_rows([tab.filtered_entries.index(kat)])

    tab.toggle_bookmark_selected()          # any refresh of the table will do
    assert selected_pairs(tab) == [("KAT", "kat")]

    tab.delete_selected(confirm=False)
    assert [e["english"] for e in tab.entries] == ["cat", "dog"]


def test_saving_the_edit_dialog_keeps_an_untouched_translation_exactly(root, tmp_path):
    # RTF dictionaries keep a translation's own edge spaces on purpose.
    tab = make_tab(root, tmp_path, [("TH", "this "), ("TPHUL", None)])
    this, null = tab.entries

    edit(tab, this)                 # open, perhaps change the comment, Save
    edit(tab, null)

    assert this["english"] == "this "
    assert null["english"] is None


def test_only_one_edit_dialog_opens_for_a_tab(root, tmp_path):
    # Ctrl+E is bound on the table and on the window, so one press asks
    # twice.  A second dialog, hidden under the first and still showing the
    # old values, put them back when its Save was pressed.
    tab = make_tab(root, tmp_path, [("KAT", "cat")])
    tab._select_rows([0])
    assert tab._on_ctrl_e() == "break"          # the table's own binding
    tab._open_edit_dialog_for_selected()        # the window's binding

    assert len([w for w in tab.winfo_children() if isinstance(w, tk.Toplevel)]) == 1
    save_dialog(tab, english="cats")
    assert tab.entries[0]["english"] == "cats"
    assert not [w for w in tab.winfo_children() if isinstance(w, tk.Toplevel)]


# --- Scrolling ------------------------------------------------------------------

def touchpad_delta(dx, dy):
    """Pack a scroll distance in pixels the way Tk 9 does for <TouchpadScroll>."""
    return (dx << 16) | (dy & 0xFFFF)


@pytest.mark.skipif(tk.TkVersion < 9.0, reason="Tk 8 has no <TouchpadScroll> event")
def test_a_trackpad_swipe_scrolls_the_table(root, tmp_path):
    # Tk 9 on the Mac sends trackpad and Magic Mouse scrolling as
    # <TouchpadScroll>, not <MouseWheel>; tksheet only listens for the latter.
    tab = make_tab(root, tmp_path, [(f"S-{i:04d}", f"word{i}") for i in range(500)])
    tab.pack(fill="both", expand=True)
    root.geometry("700x400")
    root.deiconify()
    root.update()
    try:
        table = tab.sheet.MT
        for _ in range(10):
            table.event_generate("<TouchpadScroll>", delta=touchpad_delta(0, -12), when="now")
        root.update()
        down = table.yview()[0]
        assert down > 0, "swiping moves down the dictionary"

        for _ in range(10):
            table.event_generate("<TouchpadScroll>", delta=touchpad_delta(0, 12), when="now")
        root.update()
        assert table.yview()[0] < down, "swiping back moves back up"
    finally:
        tab.pack_forget()
        root.withdraw()
