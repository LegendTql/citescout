from test_scan import make_deps

from citescout.config import Settings
from citescout.evaluation.latex import flatten, flatten_map
from citescout.scan import plan_scan

SENT_B = "Garbage collection latency matters a lot for interactive services."
SENT_A = "Page replacement caching policies decide which pages stay in memory."


def paper(title: str, body_inputs: str, bib: str = "refs") -> str:
    return (
        "\\documentclass{article}\n"
        f"\\title{{{title}}}\n\\begin{{document}}\n"
        f"{body_inputs}\n\\bibliography{{{bib}}}\n\\end{{document}}\n"
    )


def bibfile(key: str, title: str) -> str:
    return f"@inproceedings{{{key},\n  title = {{{title}}},\n  year = {{2020}},\n}}\n"


def two_papers(**more) -> dict[str, str]:
    return {
        "A/main.tex": paper("Alpha paper about caches", "\\input{sections/intro}"),
        "A/sections/intro.tex": SENT_A + "\n",
        "A/refs.bib": bibfile("ak", "alpha entry"),
        "B/main.tex": paper("Beta paper about collectors", "\\input{sections/intro}"),
        "B/sections/intro.tex": SENT_B + " See \\cite{bk}.\n",
        "B/refs.bib": bibfile("bk", "beta entry"),
        **more,
    }


async def plan(files, tiny_index, main="A/main.tex", only=None):
    return await plan_scan(
        files, make_deps(tiny_index), Settings(), main=main, only=only
    )


async def test_only_in_second_paper_uses_its_main(tiny_index):
    p = await plan(two_papers(), tiny_index, only="B/sections/intro.tex")
    assert p.sentences[0].text == SENT_B
    assert any(s.keys == ["bk"] for s in p.sentences)
    assert set(p.entries) == {"bk"}
    assert p.self_title == "Beta paper about collectors"
    assert "scanning B/sections/intro.tex as part of B/main.tex" in p.notes
    assert p.main == "B/main.tex"
    assert all(pos[0] == "B/sections/intro.tex" for pos in p.positions)
    assert not any("several main files" in n for n in p.notes)
    assert not any("are reached from" in n for n in p.notes)


async def test_given_main_that_includes_only_is_kept(tiny_index):
    p = await plan(two_papers(), tiny_index, only="A/sections/intro.tex")
    assert p.main == "A/main.tex"
    assert not any("as part of" in n for n in p.notes)
    assert not any("several main files" in n for n in p.notes)


async def test_only_included_by_nobody_is_scanned_on_its_own(tiny_index):
    files = two_papers(**{"B/sections/orphan.tex": SENT_B + "\n"})
    p = await plan(files, tiny_index, only="B/sections/orphan.tex")
    assert [s.text for s in p.sentences] == [SENT_B]
    assert (
        "B/sections/orphan.tex is not included by any main file; scanned on its own"
        in p.notes
    )
    assert "no \\bibliography found; using the .bib files under B/" in p.notes
    assert set(p.entries) == {"bk"}


async def test_on_its_own_without_bib_under_folder_uses_all(tiny_index):
    files = two_papers(**{"orphan.tex": SENT_B + "\n"})
    p = await plan(files, tiny_index, only="orphan.tex")
    assert set(p.entries) == {"ak", "bk"}
    assert "no \\bibliography found; using all .bib files" in p.notes


async def test_nearest_main_wins(tiny_index):
    files = two_papers(
        **{
            "B/main2.tex": paper("Other", "\\input{sections/intro}"),
            "A/x/main.tex": paper("Deep", "\\input{../sections/intro}"),
        }
    )
    p = await plan(files, tiny_index, main="A/main.tex", only="B/sections/intro.tex")
    assert p.main == "B/main.tex"


async def test_empty_file_keeps_the_old_note(tiny_index):
    files = two_papers()
    files["A/sections/intro.tex"] = "\n"
    p = await plan(files, tiny_index, only="A/sections/intro.tex")
    assert "no sentences of A/sections/intro.tex are reached from A/main.tex" in p.notes


async def test_abstract_inlined_from_other_paper(tiny_index):
    files = two_papers()
    files["B/main.tex"] = paper(
        "Beta", "\\begin{abstract}\n\\input{sections/intro}\n\\end{abstract}"
    )
    p = await plan(files, tiny_index, only="B/sections/intro.tex")
    assert p.main == "B/main.tex"
    assert any(s.abstract for s in p.sentences)
    assert p.chunks == []


def test_include_resolution_orders():
    files = {
        "B/main.tex": "\\input{sections/intro}\n",
        "B/sections/intro.tex": "Intro.\n\\input{../common/defs}\n\\input{local}\n",
        "B/common/defs.tex": "Defs.\n",
        "B/sections/local.tex": "Local.\n",
    }
    text, lmap = flatten_map(files, "B/main.tex")
    assert ("B/sections/intro.tex", 1) in lmap
    assert ("B/common/defs.tex", 1) in lmap
    assert ("B/sections/local.tex", 1) in lmap
    assert "Defs." in text and "Local." in text


def test_include_never_leaves_the_project():
    files = {
        "B/main.tex": "A\n\\input{../../outside}\nZ\n",
        "outside.tex": "SECRET\n",
    }
    assert "SECRET" not in flatten(files, "B/main.tex")


def test_main_dir_beats_project_root():
    files = {
        "B/main.tex": "\\input{sec}\n",
        "B/sec.tex": "in B\n",
        "sec.tex": "in root\n",
    }
    assert flatten(files, "B/main.tex").strip() == "in B"


def test_root_main_unchanged():
    files = {
        "main.tex": "\\input{./a}\n\\input{d/b.tex}\n",
        "a.tex": "A\n",
        "d/b.tex": "B\n",
    }
    assert flatten(files, "main.tex") == "A\n\nB\n\n"
