"""A dictionary reached by two routes (a folder and a link to it) is one dictionary."""
import json
import os
import time

import pytest

import logic.backup_store as backup_store
import logic.metadata_store as metadata_store
from logic.metadata_store import import_sidecar_metadata, load_metadata, save_metadata


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_store, "BACKUP_ROOT", str(tmp_path / "backups"))
    monkeypatch.setattr(backup_store, "LEGACY_BACKUP_ROOT", str(tmp_path / "legacy-backups"))
    monkeypatch.setattr(metadata_store, "METADATA_ROOT", str(tmp_path / "metadata"))
    monkeypatch.setattr(metadata_store, "LEGACY_METADATA_ROOT", str(tmp_path / "legacy"))


@pytest.fixture
def routes(tmp_path):
    """The same dictionary by its real folder and by a link to that folder."""
    real = tmp_path / "CloudStorage" / "Dropbox"
    real.mkdir(parents=True)
    link = tmp_path / "Dropbox"
    try:
        os.symlink(real, link, target_is_directory=True)
    except OSError:
        pytest.skip("this system does not let the test make a link")
    (real / "d.json").write_text('{"KAT": "cat", "TKOG": "dog"}', encoding="utf-8")
    return str(real / "d.json"), str(link / "d.json")


def write_delivery(dict_path, data, mtime):
    sidecar = metadata_store.sidecar_path_for(dict_path)
    with open(sidecar, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.utime(sidecar, (mtime, mtime))


def store_under_the_typed_path(typed_path):
    """Put the stored files where StenoLab kept them before it followed links."""
    current = metadata_store._metadata_file_for(typed_path)
    older = metadata_store._as_given_metadata_file_for(typed_path)
    assert older != current
    os.replace(current, older)
    if os.path.exists(metadata_store._delivered_name(current)):
        os.replace(metadata_store._delivered_name(current), metadata_store._delivered_name(older))
    return older


def test_notes_saved_by_one_route_are_found_by_the_other(routes):
    real, link = routes
    save_metadata(link, {"KAT": {"comments": "mine"}})

    assert load_metadata(real)["KAT"]["comments"] == "mine"
    assert metadata_store._metadata_file_for(real) == metadata_store._metadata_file_for(link)
    assert len(os.listdir(metadata_store.METADATA_ROOT)) == 1


def test_notes_stored_under_the_typed_path_follow_the_dictionary(routes):
    real, link = routes
    save_metadata(link, {"KAT": {"comments": "mine"}})
    older = store_under_the_typed_path(link)

    # Only the typed path leads back to the older name, so that route adopts it.
    assert load_metadata(link)["KAT"]["comments"] == "mine"
    assert load_metadata(real)["KAT"]["comments"] == "mine"
    assert not os.path.exists(older)
    assert os.listdir(metadata_store.METADATA_ROOT) == [
        os.path.basename(metadata_store._metadata_file_for(real))
    ]


def test_notes_already_under_the_real_path_are_not_replaced(routes):
    real, link = routes
    save_metadata(link, {"KAT": {"comments": "older"}})
    older = store_under_the_typed_path(link)
    save_metadata(real, {"KAT": {"comments": "newer"}})

    assert load_metadata(link)["KAT"]["comments"] == "newer"
    assert os.path.exists(older)


def test_a_new_delivery_merges_against_the_one_imported_by_the_typed_path(routes):
    real, link = routes
    write_delivery(real, {"KAT": {"comments": "rule: a"}, "TKOG": {"comments": "rule: o"}},
                   mtime=1_000_000)
    assert import_sidecar_metadata(link) == 0
    stored = load_metadata(link)
    stored["KAT"]["comments"] = "my own note"          # edited in StenoLab
    save_metadata(link, stored)
    store_under_the_typed_path(link)

    write_delivery(real, {"KAT": {"comments": "rule: a"}, "TKOG": {"comments": "rule: o, long"}},
                   mtime=2_000_000)

    assert import_sidecar_metadata(link) == 0          # no clash: the base came along
    merged = load_metadata(real)
    assert merged["KAT"]["comments"] == "my own note"
    assert merged["TKOG"]["comments"] == "rule: o, long"
    assert not merged["KAT"].get("bookmarked")


def test_backups_made_by_one_route_are_listed_and_pruned_by_the_other(routes):
    real, link = routes
    for version, path in enumerate((link, real, link, real)):
        with open(real, "w", encoding="utf-8") as f:
            json.dump({"KAT": f"cat {version}"}, f)   # an unchanged file is not copied again
        backup_store.backup_dictionary(path, kind="save")
        time.sleep(0.01)  # distinct millisecond timestamps

    by_real = backup_store.list_backups(real)
    assert len(by_real) == backup_store.MAX_SAVE_BACKUPS
    assert [b["dict_path"] for b in backup_store.list_backups(link)] == \
           [b["dict_path"] for b in by_real]


def test_a_backup_takes_notes_still_stored_under_the_typed_path(routes):
    real, link = routes
    save_metadata(link, {"KAT": {"comments": "mine"}})
    store_under_the_typed_path(link)

    # As when a dictionary is opened: the backup comes before the notes are loaded.
    backup_store.backup_dictionary(link, kind="open")

    [backup] = backup_store.list_backups(link)
    with open(backup["metadata_path"], encoding="utf-8") as f:
        assert json.load(f)["KAT"]["comments"] == "mine"


def test_backups_named_after_the_typed_path_still_count(routes):
    real, link = routes
    backup_store.backup_dictionary(link, kind="open")
    made = os.listdir(backup_store.BACKUP_ROOT)[0]
    typed_name = made.replace(backup_store._prefix_for(link), backup_store._as_given_prefix_for(link))
    assert typed_name != made
    os.replace(os.path.join(backup_store.BACKUP_ROOT, made),
               os.path.join(backup_store.BACKUP_ROOT, typed_name))

    assert [os.path.basename(b["dict_path"]) for b in backup_store.list_backups(link)] == [typed_name]

    for version in range(backup_store.MAX_OPEN_BACKUPS):
        time.sleep(0.01)
        with open(real, "w", encoding="utf-8") as f:
            json.dump({"KAT": f"cat {version}"}, f)   # an unchanged file is not copied again
        backup_store.backup_dictionary(link, kind="open")
    names = os.listdir(backup_store.BACKUP_ROOT)
    assert len(names) == backup_store.MAX_OPEN_BACKUPS and typed_name not in names
