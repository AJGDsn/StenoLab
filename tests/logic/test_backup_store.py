import time

import pytest

import logic.backup_store as backup_store
import logic.metadata_store as metadata_store


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_store, "BACKUP_ROOT", str(tmp_path / "backups"))
    monkeypatch.setattr(backup_store, "LEGACY_BACKUP_ROOT", str(tmp_path / "legacy-backups"))
    monkeypatch.setattr(metadata_store, "METADATA_ROOT", str(tmp_path / "metadata"))
    monkeypatch.setattr(metadata_store, "LEGACY_METADATA_ROOT", str(tmp_path / "legacy"))


def _save_versions(path, versions):
    for v in versions:
        path.write_text('{"KAT": "%s"}' % v, encoding="utf-8")
        backup_store.backup_dictionary(str(path), kind="save")
        time.sleep(0.01)  # distinct millisecond timestamps


def test_restoring_the_oldest_save_backup_survives_the_safety_snapshot(tmp_path):
    dictionary = tmp_path / "main.json"
    _save_versions(dictionary, ["v1", "v2", "v3"])
    saves = [b for b in backup_store.list_backups(str(dictionary)) if b["kind"] == "save"]
    oldest = saves[-1]

    # Same order as main._restore_backup: read, snapshot, write.
    dict_bytes, meta_bytes = backup_store.read_backup_contents(oldest)
    backup_store.backup_dictionary(str(dictionary), kind="save")
    backup_store.write_restored_contents(str(dictionary), dict_bytes, meta_bytes)

    assert dictionary.read_text(encoding="utf-8") == '{"KAT": "v2"}'


def test_restoring_a_backup_without_metadata_removes_current_metadata(tmp_path):
    dictionary = tmp_path / "main.json"
    dictionary.write_text('{"KAT": "cat"}', encoding="utf-8")
    metadata_store.save_metadata(str(dictionary), {"KAT": {"comments": "stale"}})

    backup_store.write_restored_contents(str(dictionary), b'{"KAT": "old"}', None)

    assert dictionary.read_text(encoding="utf-8") == '{"KAT": "old"}'
    assert metadata_store.load_metadata(str(dictionary)) == {}


def test_backups_are_listed_newest_first_when_the_dictionary_has_not_changed(tmp_path):
    # A backup keeps the dictionary's own modification time, so three backups
    # of an unchanged dictionary all carry the same one.
    dictionary = tmp_path / "main.json"
    dictionary.write_text('{"KAT": "cat"}', encoding="utf-8")
    for kind in ("open", "save", "open", "save", "open"):
        backup_store.backup_dictionary(str(dictionary), kind=kind)
        time.sleep(0.01)

    taken = [b["timestamp"] for b in backup_store.list_backups(str(dictionary))]

    assert taken == sorted(taken, reverse=True)


def _kept_versions(dictionary):
    kept = set()
    for backup in backup_store.list_backups(str(dictionary)):
        with open(backup["dict_path"], encoding="utf-8") as f:
            kept.add(f.read())
    return kept


@pytest.mark.parametrize("kind", ["open", "save"])
def test_identical_backups_do_not_push_out_the_last_different_one(tmp_path, kind):
    # Opening an unchanged dictionary again and again (or saving with
    # nothing changed) must not fill every slot with the same copy.
    dictionary = tmp_path / "mine.json"
    dictionary.write_text('{"KAT": "cat", "TKOG": "dog"}', encoding="utf-8")
    backup_store.backup_dictionary(str(dictionary), kind=kind)

    dictionary.write_text('{"KAT": "cat"}', encoding="utf-8")   # an entry is lost
    for _again in range(4):
        time.sleep(0.01)
        ok, _ = backup_store.backup_dictionary(str(dictionary), kind=kind)
        assert ok

    assert _kept_versions(dictionary) == {'{"KAT": "cat", "TKOG": "dog"}', '{"KAT": "cat"}'}


def test_a_backup_is_taken_again_when_only_the_notes_changed(tmp_path):
    dictionary = tmp_path / "mine.json"
    dictionary.write_text('{"KAT": "cat"}', encoding="utf-8")
    metadata_store.save_metadata(str(dictionary), {"KAT": {"comments": "first"}})
    backup_store.backup_dictionary(str(dictionary), kind="open")
    time.sleep(0.01)
    metadata_store.save_metadata(str(dictionary), {"KAT": {"comments": "second"}})
    backup_store.backup_dictionary(str(dictionary), kind="open")

    notes = []
    for backup in backup_store.list_backups(str(dictionary)):
        with open(backup["metadata_path"], encoding="utf-8") as f:
            notes.append(f.read())
    assert len(notes) == 2 and "second" in notes[0] and "first" in notes[1]


def test_a_notes_backup_that_cannot_be_read_stops_the_restore(tmp_path):
    # Read as "this backup has no notes", it would have the restore delete
    # the notes the dictionary has now.
    import os
    dictionary = tmp_path / "main.json"
    dictionary.write_text('{"KAT": "v1"}', encoding="utf-8")
    metadata_store.save_metadata(str(dictionary), {"KAT": {"comments": "old note"}})
    backup_store.backup_dictionary(str(dictionary), kind="save")
    [backup] = backup_store.list_backups(str(dictionary))
    os.remove(backup["metadata_path"])      # a folder stands in for a file that
    os.mkdir(backup["metadata_path"])       # is locked or damaged, on any system

    with pytest.raises(OSError):
        backup_store.read_backup_contents(backup)
