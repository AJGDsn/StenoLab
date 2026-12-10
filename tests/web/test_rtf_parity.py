"""web/rtf.js must read RTF exactly as logic/rtf_dictionary.py does."""
import json
import os
import shutil
import subprocess

import pytest

from logic.rtf_dictionary import read_rtf_dictionary

HERE = os.path.dirname(os.path.abspath(__file__))

BODIES = [
    r"hello world", r"\cxds ing", r"un\cxds ", r"\cxds -\cxds ", r"{\cxds  ,564}",
    r"{\cxds 15 \cxds}", r"{\cxp. }", r"{\cxp, }", r"\cxfc ", r"{\cxfing a}", r"\par ",
    r"caf\u233?", r"caf\'e9", r"\{brace\}", r"{\*\cxplovermeta #Return}",
    r"{\*\cxplovermacro undo}", r" 'em", r"{\i italic}", r"x\'81y", r"\"{^}{-|}",
    r"{\cxconf [{\cxc\cxds", r"cat{\*\cxsvatdictentrydate\yr2006\mo5\da15}",
    r"\u-10179?\u-8704?", r"Jr.?\u32  ", r"\u32  \u32  ", r"\u32  'em  ", r"  x\'20",
    r"{\*\cxplovermacro retro_surround:\\(:\\)}", r"{\*\cxplovermacro insert:caf\u233?}",
]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_js_reader_matches_python(tmp_path):
    body = "\r\n".join(f"{{\\*\\cxs S{i}}}{b}" for i, b in enumerate(BODIES))
    text = "{\\rtf1\\ansi\\cxdict{\\*\\cxsystem Test}\r\n" + body + "\r\n}"
    path = tmp_path / "sample.rtf"
    path.write_bytes(text.encode("cp1252"))

    _, triples = read_rtf_dictionary(text)
    python = [[steno, english] for steno, english, _extra in triples]
    js = json.loads(subprocess.run(
        ["node", os.path.join(HERE, "rtf_dump.js"), str(path)],
        capture_output=True, check=True, encoding="utf-8").stdout)
    assert len(python) == len(BODIES)
    assert js == python


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_js_reader_matches_python_on_every_translation_shape(tmp_path):
    from logic.rtf_dictionary import write_rtf_dictionary
    from tests.logic.test_rtf_round_trip import load_pairs

    entries = [{"steno": f"S{i}", "english": t} for i, (t, _) in enumerate(load_pairs())]
    path = tmp_path / "shapes.rtf"
    # UTF-8, as StenoLab saves it: non-ASCII inside a Plover meta stays as is.
    path.write_text(write_rtf_dictionary(entries), encoding="utf-8", newline="")

    _, triples = read_rtf_dictionary(path.read_text(encoding="utf-8"))
    python = [[steno, english] for steno, english, _extra in triples]
    js = json.loads(subprocess.run(
        ["node", os.path.join(HERE, "rtf_dump.js"), str(path)],
        capture_output=True, check=True, encoding="utf-8").stdout)
    assert js == python


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
@pytest.mark.parametrize("ending", ["dog\r\n", "do", "dog{\\*\\cxcomment hi}\r\n", "a{b\r\n}"])
def test_js_reader_matches_python_on_a_file_cut_short(tmp_path, ending):
    text = "{\\rtf1\\ansi\\cxdict{\\*\\cxsystem Test}\r\n{\\*\\cxs KAT}cat\r\n{\\*\\cxs TKOG}" + ending
    path = tmp_path / "short.rtf"
    path.write_bytes(text.encode("cp1252"))

    _, triples = read_rtf_dictionary(text)
    python = [[steno, english] for steno, english, _extra in triples]
    js = json.loads(subprocess.run(
        ["node", os.path.join(HERE, "rtf_dump.js"), str(path)],
        capture_output=True, check=True, encoding="utf-8").stdout)
    assert js == python
    assert python[0] == ["KAT", "cat"] and python[1][1] != ""
