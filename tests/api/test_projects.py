import io
import zipfile

import pytest

from citescout.api import projects
from citescout.api.projects import (
    ProjectError,
    ProjectStore,
    files_from_zip,
    guess_main,
)


def make_zip(entries: dict[str, bytes | str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_zip_keeps_only_latex_files_and_strips_top_folder():
    z = make_zip(
        {"proj/main.tex": "A", "proj/refs.bib": "B", "proj/fig.png": b"\x89PNG"}
    )
    assert files_from_zip(z) == {"main.tex": "A", "refs.bib": "B"}


def test_zip_drops_traversal_and_absolute():
    z = make_zip(
        {
            "../evil.tex": "x",
            "/etc/passwd.tex": "x",
            "a/../../b.tex": "x",
            "ok.tex": "fine",
        }
    )
    assert files_from_zip(z) == {"ok.tex": "fine"}


def test_zip_non_utf8_decodes_latin1():
    z = make_zip({"main.tex": "café".encode("latin-1")})
    assert files_from_zip(z) == {"main.tex": "café"}


def test_zip_too_large(monkeypatch):
    monkeypatch.setattr(projects, "MAX_ZIP_BYTES", 10)
    with pytest.raises(ProjectError) as e:
        files_from_zip(make_zip({"main.tex": "x" * 100}))
    assert e.value.code == "zip_too_large"


def test_bad_zip():
    with pytest.raises(ProjectError) as e:
        files_from_zip(b"not a zip")
    assert e.value.code == "bad_zip"


def test_store_no_tex_raises():
    with pytest.raises(ProjectError) as e:
        ProjectStore().add({"refs.bib": ""}, None)
    assert e.value.code == "no_tex"


def test_store_add_get_and_expires():
    now = [0.0]
    store = ProjectStore(ttl_s=10, clock=lambda: now[0])
    info = store.add({"main.tex": r"\documentclass{article}", "r.bib": ""}, None)
    assert info.main == "main.tex"
    assert info.tex_files == ["main.tex"] and info.bib_files == ["r.bib"]
    files, main = store.get(info.project_id)
    assert main == "main.tex" and "main.tex" in files
    now[0] = 11
    assert store.get(info.project_id) is None


def test_guess_main_prefers_main_tex():
    dc = r"\documentclass{article}"
    assert guess_main({"a.tex": dc, "main.tex": dc}) == "main.tex"
    assert guess_main({"b.tex": dc, "a.tex": dc, "main.tex": "x"}) == "a.tex"
    assert guess_main({"a.tex": "x"}) is None


def test_zip_corrupt_deflate_is_bad_zip():
    import random

    rnd = random.Random(1)
    text = " ".join(str(rnd.random()) for _ in range(300))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("main.tex", text)
    raw = bytearray(buf.getvalue())
    for i in range(40, 200):
        raw[i] ^= 0xFF
    with pytest.raises(ProjectError) as e:
        files_from_zip(bytes(raw))
    assert e.value.code == "bad_zip"


def test_zip_skips_symlinks():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        link = zipfile.ZipInfo("link.tex")
        link.external_attr = 0o120777 << 16
        z.writestr(link, "/etc/passwd")
        z.writestr("ok.tex", "fine")
    assert files_from_zip(buf.getvalue()) == {"ok.tex": "fine"}


def test_zip_unpacked_cap(monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("a.tex", "x" * 3000)
        zf.writestr("b.tex", "y" * 3000)
    z = buf.getvalue()
    assert len(z) < 1000
    monkeypatch.setattr(projects, "MAX_ZIP_BYTES", 5000)
    with pytest.raises(ProjectError) as e:
        files_from_zip(z)
    assert e.value.code == "zip_too_large"


def test_zip_backslash_paths():
    z = make_zip({"..\\evil.tex": "x", "a\\b.tex": "ok", "c.tex": "c"})
    assert files_from_zip(z) == {"a/b.tex": "ok", "c.tex": "c"}


def test_extension_case_insensitive():
    z = make_zip({"Main.TEX": r"\documentclass{x}", "R.BIB": "b"})
    files = files_from_zip(z)
    assert set(files) == {"Main.TEX", "R.BIB"}
    info = ProjectStore().add(files, None)
    assert info.tex_files == ["Main.TEX"] and info.bib_files == ["R.BIB"]
    assert info.main == "Main.TEX"


def test_store_keeps_at_most_max_items_evicting_oldest():
    now = [0.0]
    store = ProjectStore(clock=lambda: now[0], max_items=3)
    ids = []
    for i in range(5):
        now[0] = float(i)
        ids.append(store.add({"main.tex": f"{i}"}, None).project_id)
    assert [store.get(p) is not None for p in ids] == [False, False, True, True, True]


def test_store_default_cap_is_20():
    store = ProjectStore()
    ids = [store.add({"main.tex": "x"}, None).project_id for _ in range(21)]
    assert store.get(ids[0]) is None and store.get(ids[1]) is not None


def test_each_project_has_its_own_memory_kept_for_its_lifetime():
    t = [0.0]
    store = ProjectStore(ttl_s=10, clock=lambda: t[0])
    a = store.add({"main.tex": "A"}, None).project_id
    b = store.add({"main.tex": "B"}, None).project_id
    assert store.memory(a) is store.memory(a)
    assert store.memory(a) is not store.memory(b)
    assert store.memory("nope") is None
    t[0] = 11
    assert store.memory(a) is None
