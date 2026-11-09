"""
Round trips over every kind of translation found in real dictionaries.

tests/fixtures/rtf_round_trip.json holds [translation, read_back] pairs.
The translations are the distinct syntax "shapes" of every non-plain
translation in Plover's default dictionaries and a dozen real theories,
with letters replaced by "ab", digits by "0" and other letters by "é", so
no dictionary's content is copied.  read_back is what saving as RTF and
reading the file again gives; where it differs from the translation it is
an equivalent Plover form, such as {^}ing for {^ing}.

If a change to the RTF code deliberately alters a read_back, check the
new values and rebuild them with:  py -3.14 -m tests.logic.test_rtf_round_trip
"""
import json
import os

import pytest

import logic.metadata_store as metadata_store
from logic.dictionary_loader import load_dictionary_with_metadata
from logic.dictionary_writer import write_dictionary
from logic.rtf_dictionary import read_rtf_dictionary, write_rtf_dictionary

FIXTURE = os.path.join(os.path.dirname(__file__), "..", "fixtures", "rtf_round_trip.json")


def load_pairs():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def round_trip(translations):
    """Save translations as one RTF file and read them back."""
    rtf = write_rtf_dictionary(
        [{"steno": f"S{i}", "english": t} for i, t in enumerate(translations)])
    _, entries = read_rtf_dictionary(rtf)
    assert [steno for steno, _, _ in entries] == [f"S{i}" for i in range(len(translations))]
    return [english for _, english, _ in entries]


@pytest.fixture(scope="module")
def pairs():
    return load_pairs()


def test_fixture_covers_the_tricky_cases(pairs):
    translations = [t for t, _ in pairs]
    assert len(translations) > 1000
    assert len(set(translations)) == len(translations)
    assert any(t.endswith(" ") for t in translations)
    assert any("\\" in t for t in translations)


def test_rtf_round_trip_reads_back_as_recorded(pairs):
    translations = [t for t, _ in pairs]
    got = round_trip(translations)
    wrong = [(t, want, back) for (t, want), back in zip(pairs, got) if back != want]
    assert wrong == []


def test_a_second_rtf_round_trip_changes_nothing(pairs):
    read_back = [back for _, back in pairs]
    assert round_trip(read_back) == read_back


def test_spaces_starting_or_ending_a_translation_survive_rtf(pairs):
    spaced = [(t, back) for t, back in pairs if t != t.strip(" ")]
    assert len(spaced) > 50
    for translation, back in spaced:
        lead = len(translation) - len(translation.lstrip(" "))
        trail = len(translation) - len(translation.rstrip(" "))
        assert len(back) - len(back.lstrip(" ")) == lead, translation
        assert len(back) - len(back.rstrip(" ")) == trail, translation


@pytest.mark.parametrize("suffix", [".json", ".rtf"])
def test_saving_and_loading_a_dictionary_keeps_every_translation(tmp_path, monkeypatch, suffix, pairs):
    monkeypatch.setattr(metadata_store, "METADATA_ROOT", str(tmp_path / "metadata"))
    monkeypatch.setattr(metadata_store, "LEGACY_METADATA_ROOT", str(tmp_path / "legacy"))
    path = tmp_path / f"shapes{suffix}"
    entries = [{"steno": f"S{i}", "english": t} for i, (t, _) in enumerate(pairs)]
    write_dictionary(entries, str(path))
    loaded, _, _ = load_dictionary_with_metadata(str(path))
    want = [t for t, _ in pairs] if suffix == ".json" else [back for _, back in pairs]
    assert [e["english"] for e in loaded] == want


if __name__ == "__main__":
    pairs = load_pairs()
    translations = [t for t, _ in pairs]
    with open(FIXTURE, "w", encoding="utf-8", newline="\n") as f:
        f.write("[\n" + ",\n".join(
            json.dumps([t, back], ensure_ascii=False)
            for t, back in zip(translations, round_trip(translations))) + "\n]\n")
    print(f"Rebuilt {len(translations)} pairs in {FIXTURE}")
