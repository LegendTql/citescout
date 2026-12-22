import pytest

from citescout.evaluation.whole_paper import (
    Gold,
    GoldSite,
    GoldWork,
    align,
    prepare,
    score,
    strip_cites,
)

MAIN = r"""\documentclass{article}
\newcommand{\sys}{Zorp}
\title{\sys: Fast Logs}
\begin{document}
Compressors such as Brotli~\cite{Brotli} and LZ77~\cite{lz77,lzw} exploit redundancy.
\input{sections/b}
\bibliography{refs}
\end{document}
"""
B = "We build on Raft \\citep[p.~3]{raft}.\nNothing is cited here.\n"
BIB = "@inproceedings{Brotli, title={Brotli: A General-Purpose Compressor}, year={2018}}\n@misc{raft, title={In Search of an Understandable Consensus Algorithm}, year={2014}}\n"


def test_strip_cites_keeps_lines_and_text():
    assert (
        strip_cites("as X~\\cite{a,b} and Y \\citep[p.~3]{c}.\nnext")
        == "as X and Y.\nnext"
    )


def test_prepare_writes_the_test_copy_and_the_ground_truth(tmp_path):
    from citescout.evaluation.whole_paper import load_gold, read_project

    src = tmp_path / "src"
    (src / "sections").mkdir(parents=True)
    (src / "figures").mkdir()
    (src / "main.tex").write_text(MAIN)
    (src / "sections" / "b.tex").write_text(B)
    (src / "refs.bib").write_text(BIB)
    (src / "main.bbl").write_text("\\bibitem{raft} Raft.")
    (src / "figures" / "a.pdf").write_bytes(b"%PDF")
    (src / "my.cls").write_text("\\newcommand{\\x}{\\cite{inside-a-class-file}}")
    out = tmp_path / "paper-test"
    gold = prepare(src, out)
    assert gold.title == "Zorp: Fast Logs"
    assert [(s.file, s.line, s.keys) for s in gold.sites] == [
        ("main.tex", 5, ["Brotli", "lz77", "lzw"]),  # "Brotli" named and cited: kept
        ("sections/b.tex", 1, ["raft"]),
    ]
    # each site spells out what the authors cite there
    assert [(r.key, r.title[:6]) for r in gold.sites[0].references] == [
        ("Brotli", "Brotli"),
        ("lz77", ""),
        ("lzw", ""),
    ]
    assert (
        gold.works["Brotli"].title.startswith("Brotli")
        and gold.works["lzw"].title == ""
    )
    # the test folder is the paper itself, without citations
    assert "\\cite" not in (out / "main.tex").read_text()
    assert (out / "refs.bib").read_text() == ""  # cold start
    assert (out / "sections" / "b.tex").read_text().splitlines()[
        0
    ] == "We build on Raft."
    assert (out / "figures" / "a.pdf").exists() and not (out / "main.bbl").exists()
    assert (out / "my.cls").read_text() == (
        src / "my.cls"
    ).read_text()  # not the paper's text
    assert load_gold(out).sites[1].sentence == "We build on Raft."
    assert (src / "main.tex").read_text() == MAIN  # the source is never touched
    # a run leaves .citescout/ behind: not part of the paper; preparing again starts fresh
    (out / ".citescout" / "backup").mkdir(parents=True)
    (out / ".citescout" / "backup" / "old.tex").write_text("\\cite{x}")
    (out / "main.tex").write_text("changed by a run \\cite{x}")
    assert "old.tex" not in " ".join(read_project(out))
    prepare(src, out)
    assert (
        "\\cite" not in (out / "main.tex").read_text()
        and not (out / ".citescout").exists()
    )
    # never over another folder, never over the source
    other = tmp_path / "mine"
    other.mkdir()
    (other / "thesis.tex").write_text("x")
    for bad in (other, src):
        with pytest.raises(ValueError):
            prepare(src, bad)
    assert (other / "thesis.tex").read_text() == "x"


def _gold():
    return Gold(
        sites=[
            GoldSite(
                file="main.tex",
                line=5,
                section="",
                sentence="Compressors such as Brotli exploit redundancy.",
                keys=["br"],
            ),
            GoldSite(
                file="b.tex",
                line=1,
                section="",
                sentence="We build on Raft.",
                keys=["raft", "web"],
            ),
        ],
        works={
            "br": GoldWork(key="br", node="p:1"),
            "raft": GoldWork(key="raft", node="p:2"),
            "web": GoldWork(key="web"),
        },
    )


def _item(file, line, sentence, nodes, flagged=True):
    cands = [{"rec": {"paper": {"title": f"T{n}", "index_id": n}}} for n in nodes]
    return {
        "file": file,
        "line": line,
        "sentence": sentence,
        "needs_citation": flagged,
        "slot_results": [{"candidates": cands}],
    }


def test_align_matches_by_file_line_and_text():
    items = [
        _item("main.tex", 5, "Something else entirely about cats.", []),
        _item("main.tex", 5, "Compressors such as Brotli exploit redundancy.", []),
        _item("b.tex", 9, "We build on Raft.", []),  # too far away
    ]
    assert align(_gold().sites, items) == [1, None]


def test_score_counts_sites_works_and_extras():
    items = [
        _item("main.tex", 5, "Compressors such as Brotli exploit redundancy.", [1, 7]),
        _item("b.tex", 1, "We build on Raft.", [], flagged=False),  # missed site
        _item("b.tex", 2, "An extra flagged sentence.", [3]),
    ]
    s = score(
        _gold(),
        {"items": items},
        None,
        "C",
        own_nodes={"p:2"},
        usage={"usd": 0.5, "tokens": 10},
    )
    assert (s.sites, s.sites_found, s.extra_spots) == (2, 1, 1)
    assert (s.works, s.works_in_index, s.works_found) == (3, 2, 1)
    assert (s.shown, s.shown_author, s.shown_other) == (2, 1, 1)
    assert (s.own_works, s.own_found, s.usd, s.tokens) == (1, 0, 0.5, 10)


def test_entry_url_and_same_page():
    from citescout.evaluation.whole_paper import entry_url, same_page

    assert (
        entry_url({"howpublished": "\\url{https://github.com/git-lfs/git-lfs}"})
        == "https://github.com/git-lfs/git-lfs"
    )
    assert (
        entry_url({}, "note = {see https://aws.amazon.com/s3/.}")
        == "https://aws.amazon.com/s3/"
    )
    assert same_page(
        "https://github.com/git-lfs/git-lfs", "https://github.com/git-lfs/git-lfs/wiki"
    )
    assert same_page("https://aws.amazon.com/s3/", "https://www.aws.amazon.com/s3")
    assert not same_page(
        "https://github.com/git-lfs/git-lfs", "https://github.com/other/repo"
    )
    assert not same_page("https://github.com/git-lfs/git-lfs", "https://git-lfs.com")
    assert not same_page("https://huggingface.co/blog/x", "https://huggingface.co/")


def test_score_counts_suggested_pages_for_non_paper_works():
    gold = Gold(
        sites=[
            GoldSite(
                file="a.tex",
                line=1,
                section="",
                sentence="We store files with Git LFS.",
                keys=["lfs"],
            )
        ],
        works={"lfs": GoldWork(key="lfs", url="https://github.com/git-lfs/git-lfs")},
    )
    item = {
        "file": "a.tex",
        "line": 1,
        "sentence": "We store files with Git LFS.",
        "needs_citation": True,
        "slot_results": [
            {"candidates": [], "pages": [{"url": "https://github.com/git-lfs/git-lfs"}]}
        ],
    }
    s = score(gold, {"items": [item]}, None)
    assert (s.web_works, s.web_found, s.pages_shown) == (1, 1, 1)


def test_condition_d_is_the_session_with_the_engines_own_choice():
    from citescout.evaluation.whole_paper import CONDITIONS

    assert CONDITIONS["D"] == {
        "paper_memory": True,
        "session": True,
        "auto_cite": True,
    }


def test_score_written_judges_each_insert_against_its_sentence():
    from citescout.evaluation.whole_paper import score_written

    gold = Gold(
        sites=[
            GoldSite(
                file="a.tex",
                line=1,
                section="",
                sentence="We use Raft and Git LFS for it.",
                keys=["raft", "lfs"],
            ),
            GoldSite(
                file="a.tex",
                line=5,
                section="",
                sentence="Paxos is older than that.",
                keys=["paxos"],
            ),
        ],
        works={
            "raft": GoldWork(key="raft", node="p:1"),
            "paxos": GoldWork(key="paxos", node="p:2"),
            "lfs": GoldWork(key="lfs", url="https://github.com/git-lfs/git-lfs"),
        },
    )

    def ins(line, sentence, reason, node=None, url="", title="T"):
        return {
            "file": "a.tex",
            "line": line,
            "sentence": sentence,
            "anchor": "x",
            "key": "k",
            "title": title,
            "reason": reason,
            "node": node,
            "url": url,
        }

    result = {
        "inserted": [
            ins(1, "We use Raft and Git LFS for it.", "certain", node="p:1"),
            ins(
                1,
                "We use Raft and Git LFS for it.",
                "tool page",
                url="https://github.com/git-lfs/git-lfs",
            ),
            ins(1, "We use Raft and Git LFS for it.", "likely", node="p:9"),
            ins(9, "A sentence the authors did not cite at all.", "likely", node="p:2"),
        ],
        "skipped": [{}],
        "cost": "$1",
    }
    s = score_written(gold, result, None)
    assert (
        s["groups"]["certain"]["author"] == 1
        and s["groups"]["tool page"]["author"] == 1
    )
    assert s["groups"]["likely"]["other"] == 1 and s["groups"]["likely"]["extra"] == 1
    assert (
        s["sites_with_an_insert"],
        s["works_written_at_their_sentence"],
        s["works"],
    ) == (1, 2, 3)
    assert s["total"]["author"] == 2 and s["left_for_the_author"] == 1
    assert s["pages"] == {
        "same_page": 1,
        "same_site": 0,
        "other_site": 0,
        "no_page_cited_there": 0,
    }
    # web pages are also counted apart, so an official page at another address of
    # the same site (or on another site) is visible without loosening "same page"
    S1 = "We use Raft and Git LFS for it."
    more = {
        "inserted": [
            ins(1, S1, "tool page", url="https://github.com/git-lfs/git-lfs/wiki"),
            ins(1, S1, "tool page", url="https://github.com/someone/git-lfs-fork"),
            ins(1, S1, "tool page", url="https://git-lfs.com/"),
            ins(
                5, "Paxos is older than that.", "tool page", url="https://paxos.example"
            ),
        ],
        "skipped": [],
        "cost": "$0",
    }
    s2 = score_written(gold, more, None)
    assert s2["pages"] == {
        "same_page": 1,  # under the authors' address
        "same_site": 1,  # github.com, another address
        "other_site": 1,  # git-lfs.com: the same tool on its own site
        "no_page_cited_there": 1,
    }
    assert s2["groups"]["tool page"]["author"] == 1  # the strict count is unchanged


def test_prepare_refuses_a_test_folder_around_or_inside_the_paper(tmp_path):
    src = tmp_path / "papers" / "mine"
    src.mkdir(parents=True)
    (src / "main.tex").write_text(MAIN.replace("\\input{sections/b}\n", ""))
    (tmp_path / "papers" / "ground_truth.json").write_text(
        "{}"
    )  # looks like a test folder
    for bad in (tmp_path / "papers", src / "test", src):
        with pytest.raises(ValueError, match="separate from the paper"):
            prepare(src, bad)
    assert (src / "main.tex").exists()
