import os

import pytest

import logic.file_io as file_io


def test_atomic_write_replaces_contents_and_leaves_no_temp_file(tmp_path):
    target = tmp_path / "dict.json"
    target.write_text("old", encoding="utf-8")

    file_io.atomic_write_text(str(target), "new")

    assert target.read_text(encoding="utf-8") == "new"
    assert os.listdir(tmp_path) == ["dict.json"]


def test_failed_atomic_write_keeps_the_original_file(tmp_path, monkeypatch):
    target = tmp_path / "dict.json"
    target.write_text("original", encoding="utf-8")

    def fail(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(file_io.os, "replace", fail)

    with pytest.raises(OSError):
        file_io.atomic_write_text(str(target), "half-written")

    assert target.read_text(encoding="utf-8") == "original"
    assert os.listdir(tmp_path) == ["dict.json"]


def test_writing_through_a_link_changes_the_file_it_points_at(tmp_path):
    cloud = tmp_path / "cloud"
    cloud.mkdir()
    real = cloud / "main.json"
    real.write_text("old", encoding="utf-8")
    link = tmp_path / "main.json"
    try:
        os.symlink(real, link)
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let the test make a link")

    file_io.atomic_write_text(str(link), "new")

    assert os.path.islink(link), "the link was replaced by a separate file"
    assert real.read_text(encoding="utf-8") == "new"
    assert os.listdir(cloud) == ["main.json"]


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such permissions")
def test_writing_keeps_the_files_permissions(tmp_path):
    target = tmp_path / "dict.json"
    target.write_text("old", encoding="utf-8")
    os.chmod(target, 0o644)

    file_io.atomic_write_text(str(target), "new")

    assert os.stat(target).st_mode & 0o777 == 0o644
