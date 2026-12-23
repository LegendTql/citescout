import pytest

from citescout import apply as ap
from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.scan import ScanItem, ScanReport
from citescout.slot_models import CiteSlot, PageSuggestion, SlotCandidate, SlotResult

ZERO = ScoreBreakdown(
    recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=0
)
MAIN = "\\documentclass{article}\n\\begin{document}\n\\input{sec/intro}\n\\bibliography{refs}\n\\end{document}\n"
INTRO = "We compare Zstandard and Brotli on logs. Git LFS stores large files.\nNothing here.\n"
S1 = "We compare Zstandard and Brotli on logs."
S2 = "Git LFS stores large files."
BIB = "@misc{old, title={Old}}\n"


def cand(key, title, bib=None, evidence="it supports the claim"):
    rec = Recommendation(
        paper=Paper(title=title, year=2020),
        cite_key=key,
        bibtex=f"@inproceedings{{{key},\n  title = {{{title}}}\n}}",
        verdict="supports",
        reason="",
        evidence=evidence,
        depth="abstract",
        score=ZERO,
    )
    return SlotCandidate(rec=rec, existing_bib_key=bib)


def res(sentence, anchor, keys, reason="certain", status="found", cands=(), pages=()):
    a = sentence.index(anchor)
    slot = CiteSlot(
        id="s",
        anchor_text=anchor,
        span=(a, a + len(anchor)),
        attaches_to="name",
        role="example",  # the analysis's default role for a name
        form="single",
    )
    return SlotResult(
        slot=slot,
        status=status,
        candidates=list(cands),
        pages=list(pages),
        auto_keys=list(keys),
        auto_reason=reason if keys else "",
    )


def project(tmp_path, intro=INTRO, bibs=("refs.bib",), newline=None):
    (tmp_path / "sec").mkdir()
    (tmp_path / "main.tex").write_text(MAIN)
    with open(tmp_path / "sec" / "intro.tex", "w", newline=newline or "") as f:
        f.write(intro)
    for b in bibs:
        (tmp_path / b).write_text(BIB)
    files = {
        "main.tex": MAIN,
        "sec/intro.tex": intro.replace("\r\n", "\n"),
        **{b: BIB for b in bibs},
    }
    return files


def report():
    page = PageSuggestion(
        title="Git LFS",
        url="https://git-lfs.com",
        raw_reference="",
        times_cited=0,
        bibtex="@misc{gitlfs,\n  title = {Git LFS},\n  howpublished = {\\url{https://git-lfs.com}}\n}",
    )
    return ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex",
                line=1,
                section="intro",
                sentence=S1,
                needs_citation=True,
                slot_results=[
                    res(S1, "Zstandard", ["zstd"], cands=[cand("zstd", "Zstandard")]),
                    res(
                        S1,
                        "Brotli",
                        ["old"],
                        cands=[cand("brotli18", "Brotli", bib="old")],
                    ),
                    res(
                        S1,
                        "logs",
                        ["a", "b", "zstd"],
                        "likely",
                        cands=[
                            cand("a", "A"),
                            cand("b", "B"),
                            cand("zstd", "Zstandard"),
                        ],
                    ),
                ],
            ),
            ScanItem(
                file="sec/intro.tex",
                line=1,
                section="intro",
                sentence=S2,
                needs_citation=True,
                slot_results=[
                    res(
                        S2,
                        "Git LFS",
                        ["gitlfs"],
                        "tool page",
                        "needs_non_paper_source",
                        pages=[page],
                    ),
                    res(
                        S2,
                        "large files",
                        [],
                        status="check_needed",
                        cands=[cand("x", "Maybe X")],
                    ),
                ],
            ),
        ]
    )


def plan_of(tmp_path, files, **kw):
    return ap.plan_citations(
        report(), tmp_path, files, MAIN + files["sec/intro.tex"], **kw
    )


def test_plan_places_joins_dedupes_and_adds_only_new_entries(tmp_path):
    files = project(tmp_path)
    plan = plan_of(tmp_path, files)
    new = plan.texts["sec/intro.tex"]
    assert new.splitlines()[0] == (
        "We compare Zstandard~\\cite{zstd} and Brotli~\\cite{old} on logs~\\cite{a,b}. "
        "Git LFS~\\cite{gitlfs} stores large files."
    )  # zstd is not cited a second time in the sentence; a and b share one command
    assert [(i.key, i.reason, i.new_entry) for i in plan.inserted] == [
        ("zstd", "certain", True),
        ("old", "certain", False),
        ("a", "likely", True),
        ("b", "likely", True),
        ("gitlfs", "tool page", True),
    ]
    assert plan.bib_file == "refs.bib" and not plan.bib_created
    bib = plan.texts["refs.bib"]
    assert bib.startswith(BIB) and bib.count("@") == 5 and "brotli18" not in bib
    assert [(s.anchor, s.status, s.suggestions) for s in plan.skipped] == [
        ("large files", "check_needed", ["x: Maybe X"])
    ]
    assert "+We compare Zstandard~\\cite{zstd}" in ap.diff_text(plan)


def test_write_backs_up_reports_and_undo_restores(tmp_path):
    files = project(tmp_path)
    plan = plan_of(tmp_path, files)
    written, changed, backup = ap.write_plan(plan)
    assert sorted(written) == ["refs.bib", "sec/intro.tex"] and not changed
    assert (backup / "sec" / "intro.tex").read_text() == INTRO
    assert (tmp_path / ".citescout" / ".gitignore").read_text() == "*\n"
    assert "\\cite{zstd}" in (tmp_path / "sec" / "intro.tex").read_text()
    text = ap.report_md(plan, written, changed, backup, cost="$0.10")
    assert (
        "Citations inserted: **5** (3 certain, 1 likely, 1 tool page)".replace(
            "3 certain, 1 likely", "2 certain, 2 likely"
        )
        in text
    )
    assert "`\\cite{gitlfs}` after “Git LFS” · *tool page* · new .bib entry" in text
    assert (
        "Why: it supports the claim" in text
        and "Left for you" in text
        and "x: Maybe X" in text
    )
    # a second run finds everything cited already: nothing to write
    files2 = {
        **files,
        "sec/intro.tex": (tmp_path / "sec" / "intro.tex").read_text(),
        "refs.bib": (tmp_path / "refs.bib").read_text(),
    }
    assert plan_of(tmp_path, files2).empty
    restored, kept, used = ap.undo(tmp_path)
    assert (
        sorted(restored) == ["refs.bib", "sec/intro.tex"]
        and not kept
        and used == backup
    )
    assert (tmp_path / "sec" / "intro.tex").read_text() == INTRO and (
        tmp_path / "refs.bib"
    ).read_text() == BIB
    assert ap.undo(tmp_path) == ([], [], None)  # nothing left to undo


def test_nothing_is_written_when_any_file_changed_on_disk(tmp_path):
    files = project(tmp_path)
    plan = plan_of(tmp_path, files)
    # the author saved the .bib while CiteScout was working
    (tmp_path / "refs.bib").write_text(BIB + "@misc{mine, title={Typed meanwhile}}\n")
    written, blocked, backup = ap.write_plan(plan)
    assert (written, blocked, backup) == ([], ["refs.bib"], None)
    # the .tex is untouched: no \cite without its entry
    assert (tmp_path / "sec" / "intro.tex").read_text() == INTRO
    assert "Typed meanwhile" in (tmp_path / "refs.bib").read_text()
    assert "Nothing was written" in ap.report_md(plan, written, blocked, backup)


def test_a_write_that_fails_part_way_is_rolled_back(tmp_path, monkeypatch):
    files = project(tmp_path)
    plan = plan_of(tmp_path, files)
    real = ap._write_atomic
    calls = []

    def flaky(path, data):
        if path == tmp_path / "sec" / "intro.tex" and data != INTRO.encode():
            calls.append(path)
            raise PermissionError("read-only file")
        return real(path, data)

    monkeypatch.setattr(ap, "_write_atomic", flaky)
    written, failed, backup = ap.write_plan(plan)
    assert calls and (written, failed, backup) == ([], ["sec/intro.tex"], None)
    assert (
        tmp_path / "refs.bib"
    ).read_text() == BIB  # the .bib written first was put back
    assert (tmp_path / "sec" / "intro.tex").read_text() == INTRO
    assert ap.undo(tmp_path) == ([], [], None)  # nothing left to undo


def test_undo_leaves_a_file_edited_after_the_run_alone(tmp_path):
    files = project(tmp_path)
    plan = plan_of(tmp_path, files)
    written, blocked, backup = ap.write_plan(plan)
    assert sorted(written) == ["refs.bib", "sec/intro.tex"] and not blocked
    manifest = __import__("json").loads((backup / "manifest.json").read_text())
    assert all(v["done"] for v in manifest.values())
    (tmp_path / "refs.bib").write_text("edited after the run\n")
    restored, kept, _ = ap.undo(tmp_path)
    assert restored == ["sec/intro.tex"] and kept == ["refs.bib"]
    assert ap.undo(tmp_path, force=True)[0] == ["refs.bib", "sec/intro.tex"]


def test_crlf_files_keep_their_line_endings(tmp_path):
    files = project(tmp_path, intro=INTRO.replace("\n", "\r\n"))
    plan = plan_of(tmp_path, files)
    new = plan.texts["sec/intro.tex"]
    assert (
        new.count("\r\n") == 2
        and "\n" not in new.replace("\r\n", "")
        and "\\cite{zstd}" in new
    )


def test_several_bibs_need_a_choice_and_none_creates_one(tmp_path):
    files = project(tmp_path, bibs=("refs.bib", "other.bib"))
    main2 = MAIN.replace("\\bibliography{refs}", "\\bibliography{refs,other}")
    with pytest.raises(ValueError, match="several .bib files .*choose one with --bib"):
        ap.plan_citations(report(), tmp_path, files, main2 + INTRO)
    assert (
        ap.plan_citations(
            report(), tmp_path, files, main2 + INTRO, bib="other.bib"
        ).bib_file
        == "other.bib"
    )
    for b in ("refs.bib", "other.bib"):
        (tmp_path / b).unlink()
    none = {k: v for k, v in files.items() if not k.endswith(".bib")}
    plan = ap.plan_citations(
        report(), tmp_path, none, MAIN.replace("\\bibliography{refs}\n", "") + INTRO
    )
    assert plan.bib_file == "references.bib" and plan.bib_created
    assert any("add \\bibliography{references}" in n for n in plan.notes)
    _written, _, _ = ap.write_plan(plan)
    assert (tmp_path / "references.bib").exists()
    ap.undo(tmp_path)
    assert not (tmp_path / "references.bib").exists()  # a created file is removed


def test_a_sentence_that_is_not_in_the_file_is_reported_not_guessed(tmp_path):
    files = project(tmp_path)
    rep = ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex",
                line=1,
                section="",
                sentence="A sentence that is not in this file at all.",
                needs_citation=True,
                slot_results=[
                    res(
                        "A sentence that is not in this file at all.",
                        "sentence",
                        ["k"],
                        cands=[cand("k", "K")],
                    )
                ],
            )
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + INTRO)
    assert plan.empty and [u.note for u in plan.unplaced] == [
        "the sentence was not found in the file"
    ]


def test_cite_command_follows_the_draft_and_the_project_root_is_found(tmp_path):
    assert ap.cite_command(["We use X \\citep{a} and \\citet{b}."]) == "citep"
    assert ap.cite_command(["We use X \\cite{a} and \\citep{b}."]) == "cite"
    assert ap.cite_command(["% \\citep{a}\nno cites"]) == "cite"
    project(tmp_path)
    assert ap.find_project_root([tmp_path / "sec" / "intro.tex"]) == tmp_path.resolve()
    assert ap.find_project_root([tmp_path]) == tmp_path.resolve()


def test_a_citation_is_never_placed_in_a_comment_or_a_disabled_block(tmp_path):
    intro = (
        "% We compare Zstandard and Brotli on logs.\n"
        "\\if 0\nWe compare Zstandard and Brotli on logs.\n\\fi\n"
        "We compare Zstandard and Brotli on logs. Git LFS stores large files.\n"
    )
    files = project(tmp_path, intro=intro)
    rep = ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex",
                line=5,
                section="intro",
                sentence=S1,
                needs_citation=True,
                slot_results=[
                    res(S1, "Zstandard", ["zstd"], cands=[cand("zstd", "Zstandard")])
                ],
            ),
        ]
    )
    # even with a wrong line hint, the dead copies are never chosen
    for line in (5, 1, 3):
        rep.items[0].line = line
        plan = ap.plan_citations(rep, tmp_path, files, MAIN + intro)
        new = plan.texts["sec/intro.tex"].split("\n")
        assert (
            new[0] == "% We compare Zstandard and Brotli on logs."
            and "\\cite" not in new[2]
        )
        assert new[4].startswith(
            "We compare Zstandard~\\cite{zstd} and Brotli on logs."
        )


def test_one_key_never_stands_for_two_papers(tmp_path):
    files = project(tmp_path)
    rep = ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex",
                line=1,
                section="intro",
                sentence=S1,
                needs_citation=True,
                slot_results=[
                    res(
                        S1, "Zstandard", ["smith20"], cands=[cand("smith20", "Paper A")]
                    )
                ],
            ),
            ScanItem(
                file="sec/intro.tex",
                line=1,
                section="intro",
                sentence=S2,
                needs_citation=True,
                slot_results=[
                    res(
                        S2,
                        "Git LFS",
                        ["smith20"],
                        cands=[cand("smith20", "A Different Paper B")],
                    )
                ],
            ),
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + INTRO)
    assert [(i.key, i.title) for i in plan.inserted] == [("smith20", "Paper A")]
    assert (
        plan.texts["refs.bib"].count("smith20") == 1
        and "Paper B" not in plan.texts["refs.bib"]
    )
    assert any(
        "already stands for another paper" in n and "smith20" in n for n in plan.notes
    )


def test_spots_that_lost_an_outside_source_are_counted_in_the_notes(tmp_path):
    files = project(tmp_path)
    r = res(S1, "Zstandard", ["zstd"], cands=[cand("zstd", "Zstandard")])
    r.degraded = ["web:semantic_scholar"]
    rep = ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex",
                line=1,
                section="",
                sentence=S1,
                needs_citation=True,
                slot_results=[r],
            )
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + INTRO)
    assert (
        "1 spots were searched without the outside source semantic_scholar"
        in plan.notes
    )


def test_a_new_key_that_differs_only_in_case_from_the_users_is_not_written(tmp_path):
    files = project(tmp_path)
    files["refs.bib"] = "@misc{Zstd, title={Something else of mine}}\n"
    (tmp_path / "refs.bib").write_text(files["refs.bib"])
    rep = ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex",
                line=1,
                section="",
                sentence=S1,
                needs_citation=True,
                slot_results=[
                    res(S1, "Zstandard", ["zstd"], cands=[cand("zstd", "Zstandard")]),
                    res(S1, "Brotli", ["brotli18"], cands=[cand("brotli18", "Brotli")]),
                ],
            ),
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + INTRO)
    assert [i.key for i in plan.inserted] == ["brotli18"]  # zstd would point at "Zstd"
    assert "\\cite{zstd}" not in plan.texts["sec/intro.tex"]
    assert any("already uses the key" in n and "zstd" in n for n in plan.notes)


def test_make_cite_key_avoids_keys_that_differ_only_in_case():
    from citescout.pipeline.bibtex import make_cite_key

    p = Paper(title="Efficient Things", authors=["Wei Zhang"], year=2023)
    assert make_cite_key(p, {"Zhang2023Efficient"}) == "zhang2023efficientb"


def test_writing_through_a_symlink_keeps_the_link(tmp_path):
    real = tmp_path / "real.tex"
    real.write_text("old")
    link = tmp_path / "link.tex"
    link.symlink_to(real)
    ap._write_atomic(link, b"new")
    assert link.is_symlink() and real.read_text() == "new"


def test_web_search_pages_say_how_they_were_found_and_unconfirmed_ones_are_listed(
    tmp_path,
):
    files = project(tmp_path)

    def page(url, verified):
        return PageSuggestion(
            title="Git LFS",
            url=url,
            raw_reference="web search: official git-lfs repository",
            times_cited=0,
            bibtex="@misc{gitlfs,\n  title = {Git LFS},\n  howpublished = {\\url{"
            + url
            + "}},\n  note = {Accessed: 2026-12-20}\n}",
            found_by="web search",
            verified=verified,
        )

    def one(p, keys):
        return ScanReport(
            items=[
                ScanItem(
                    file="sec/intro.tex",
                    line=1,
                    section="intro",
                    sentence=S2,
                    needs_citation=True,
                    slot_results=[
                        res(S2, "Git LFS", keys, "tool page" if keys else "",
                            "needs_non_paper_source", pages=[p])
                    ],
                )
            ]
        )  # fmt: skip

    flat = MAIN + files["sec/intro.tex"]
    ok = ap.plan_citations(
        one(page("https://github.com/git-lfs/git-lfs", True), ["gitlfs"]),
        tmp_path, files, flat,
    )  # fmt: skip
    [i] = ok.inserted
    assert (i.key, i.reason, i.url) == (
        "gitlfs",
        "tool page",
        "https://github.com/git-lfs/git-lfs",
    )
    assert i.why == "web search: official git-lfs repository"
    assert "Accessed: 2026-12-20" in ok.texts["refs.bib"]
    doubt = ap.plan_citations(
        one(page("https://manpages.debian.org/git-lfs", False), []),
        tmp_path,
        files,
        flat,
    )
    assert doubt.inserted == [] and doubt.empty
    assert doubt.skipped[0].suggestions == [
        "Git LFS <https://manpages.debian.org/git-lfs> (from a web search, not confirmed)"
    ]


def test_spots_made_while_a_model_call_failed_are_counted_in_the_notes(tmp_path):
    files = project(tmp_path)
    r = res(S1, "Zstandard", [], cands=[cand("zstd", "Zstandard")])
    r.degraded = ["llm"]
    rep = ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex",
                line=1,
                section="",
                sentence=S1,
                needs_citation=True,
                slot_results=[r],
            )
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + INTRO)
    note = [n for n in plan.notes if "a model call failed" in n]
    assert len(note) == 1 and note[0].startswith("1 spots were made while")
    assert "run the same command again" in note[0]


def test_spots_that_hit_a_tool_defect_are_counted_in_the_notes(tmp_path):
    files = project(tmp_path)
    r = res(S1, "Zstandard", [], cands=[cand("zstd", "Zstandard")])
    r.degraded = ["defect:expand", "web:openalex"]
    rep = ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex",
                line=1,
                section="",
                sentence=S1,
                needs_citation=True,
                slot_results=[r],
            )
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + INTRO)
    note = [n for n in plan.notes if "internal error" in n]
    assert len(note) == 1 and note[0].startswith("1 spots hit an internal error")
    assert "(expand)" in note[0] and "fault in CiteScout" in note[0]


def test_a_sentence_never_gets_more_than_fifteen_citations(tmp_path):
    have = ",".join(f"h{i}" for i in range(4))
    intro = f"Stores keep logs~\\cite{{{have}}} and indexes on flash. Next one.\n"
    files = project(tmp_path, intro=intro)
    sent = "Stores keep logs and indexes on flash."
    logs = [f"l{i}" for i in range(7)]
    idxs = [f"x{i}" for i in range(7)]
    rep = ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex", line=1, section="intro", sentence=sent,
                needs_citation=True,
                slot_results=[
                    res(sent, "logs", logs, "likely", cands=[cand(k, k.upper()) for k in logs]),
                    res(sent, "indexes", idxs, "likely", cands=[cand(k, k.upper()) for k in idxs]),
                ],
            )
        ]
    )  # fmt: skip
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + intro)
    new = plan.texts["sec/intro.tex"].splitlines()[0]
    # 4 are there; 11 more fit: rank by rank, 6 for the first spot and 5 for the second
    assert new == (
        f"Stores keep logs~\\cite{{{have},l0,l1,l2,l3,l4,l5}} and "
        "indexes~\\cite{x0,x1,x2,x3,x4} on flash. Next one."
    )
    assert len(plan.inserted) == 11
    assert [(t.anchor, t.suggestions) for t in plan.trimmed] == [
        ("logs", ["l6: L6"]),
        ("indexes", ["x5: X5", "x6: X6"]),
    ]
    md = ap.report_md(plan, ["sec/intro.tex"], [], None)
    assert "would pass 15 citations: **3**" in md and "Left out: x6: X6" in md
    assert '"trimmed"' in ap.result_json(plan, ["sec/intro.tex"])


def test_one_work_found_as_two_records_gets_one_key_and_one_entry(tmp_path):
    intro = (
        "Backups use delta compression. One filler line. Another filler line. "
        "A third filler line.\n\nReplication uses delta compression too.\n"
    )  # two paragraphs: within one, a named work is cited once
    files = project(tmp_path, intro=intro)
    s1, s2 = "Backups use delta compression.", "Replication uses delta compression too."
    fill = [
        ScanItem(
            file="sec/intro.tex", line=1, section="intro", sentence=t,
            needs_citation=True,
            slot_results=[res(t, "filler", [k], "likely", cands=[cand(k, k.upper())])],
        )
        for t, k in (
            ("One filler line.", "f1"),
            ("Another filler line.", "f2"),
            ("A third filler line.", "f3"),
        )
    ]  # fmt: skip

    def rec(key, title):
        c = cand(key, title)
        c.rec.paper.authors = ["Phil Shilane", "Grant Wallace"]
        return c

    a = rec("shilane2012wan", "WAN optimized replication of backup datasets")
    b = rec("shilane2012wanb", "WAN-optimized replication of backup datasets")
    page1 = PageSuggestion(
        title="Gurobi", url="http://www.gurobi.com", raw_reference="", times_cited=0,
        bibtex="@misc{gurobipage,\n  title = {{Gurobi}}\n}",
    )  # fmt: skip
    page2 = page1.model_copy(
        update={
            "url": "https://www.gurobi.com/",
            "bibtex": "@misc{ilppage,\n  title = {{Gurobi manual}}\n}",
        }
    )
    rep = ScanReport(
        items=[
            ScanItem(
                file="sec/intro.tex", line=1, section="intro", sentence=s1,
                needs_citation=True,
                slot_results=[
                    res(s1, "delta compression", ["shilane2012wan"], "likely", cands=[a]),
                    res(s1, "Backups", ["gurobipage"], "tool page",
                        "needs_non_paper_source", pages=[page1]),
                ],
            ),
            *fill,
            ScanItem(
                file="sec/intro.tex", line=1, section="intro", sentence=s2,
                needs_citation=True,
                slot_results=[
                    res(s2, "delta compression", ["shilane2012wanb"], "likely", cands=[b]),
                    res(s2, "Replication", ["ilppage"], "tool page",
                        "needs_non_paper_source", pages=[page2]),
                ],
            ),
        ]
    )  # fmt: skip
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + intro)
    new = plan.texts["sec/intro.tex"]
    assert new.count("\\cite{shilane2012wan}") == 2 and "wanb" not in new
    assert new.count("\\cite{gurobipage}") == 2 and "ilppage" not in new
    bib = plan.texts["refs.bib"]
    assert bib.count("@inproceedings{shilane2012wan,") == 1 and "wanb" not in bib
    assert bib.count("@misc{gurobipage") == 1 and "ilppage" not in bib
    assert not any("already stands for another paper" in n for n in plan.notes)
    assert any(n.startswith("1 web pages are cited") for n in plan.notes)


def _item(sentence, results, line=1):
    return ScanItem(
        file="sec/intro.tex", line=line, section="intro", sentence=sentence,
        needs_citation=True, slot_results=results,
    )  # fmt: skip


def _open(sentence, anchor, keys, kind="class", titles=None):
    r = res(
        sentence, anchor, keys, "likely",
        cands=[cand(k, (titles or {}).get(k, k.upper())) for k in keys],
    )  # fmt: skip
    r.slot.attaches_to = kind
    return r


def test_the_general_term_before_a_cited_list_is_not_cited_too(tmp_path):
    sent = "Search relies on ANN algorithms, including hashing-based, graph-based and tree-based methods."
    files = project(tmp_path, intro=sent + "\n")
    rep = ScanReport(items=[_item(sent, [
        _open(sent, "ANN algorithms", ["u1", "u2"]),
        _open(sent, "hashing-based", ["h1"]),
        _open(sent, "graph-based", ["g1"]),
        _open(sent, "tree-based", ["t1"]),
    ])])  # fmt: skip
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + sent)
    assert plan.texts["sec/intro.tex"].strip() == (
        "Search relies on ANN algorithms, including hashing-based~\\cite{h1}, "
        "graph-based~\\cite{g1} and tree-based~\\cite{t1} methods."
    )
    [cut] = plan.trimmed
    assert cut.anchor == "ANN algorithms" and "one by one" in cut.note
    assert cut.suggestions == ["u1: U1", "u2: U2"]
    # without the cue, or with a single item after it, the first spot is kept
    plain = "Search relies on ANN algorithms and on hashing-based methods."
    rep = ScanReport(items=[_item(plain, [
        _open(plain, "ANN algorithms", ["u1"]), _open(plain, "hashing-based", ["h1"]),
    ])])  # fmt: skip
    files["sec/intro.tex"] = plain + "\n"
    (tmp_path / "sec/intro.tex").write_text(plain + "\n")
    assert (
        "algorithms~\\cite{u1}"
        in ap.plan_citations(rep, tmp_path, files, MAIN + plain).texts["sec/intro.tex"]
    )


def test_the_bracket_goes_on_the_works_own_name(tmp_path):
    sent = "Chunking uses rolling hashes, and is adopted in Data Domain, FastCDC, and TiDedup."
    files = project(tmp_path, intro=sent + "\n")
    titles = {
        "xia2016": "FastCDC: a Fast and Efficient Chunking Approach",
        "oh2023": "A study of chunking",
    }
    rep = ScanReport(
        items=[
            _item(
                sent,
                [_open(sent, "rolling hashes", ["xia2016", "oh2023"], titles=titles)],
            )
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + sent)
    assert plan.texts["sec/intro.tex"].strip() == (
        "Chunking uses rolling hashes~\\cite{oh2023}, and is adopted in Data Domain, "
        "FastCDC~\\cite{xia2016}, and TiDedup."
    )
    assert {i.key: i.anchor for i in plan.inserted} == {
        "xia2016": "FastCDC",
        "oh2023": "rolling hashes",
    }
    assert ap.work_name("Quake: Adaptive Indexing for Vector Search") == "Quake"
    assert ap.work_name("A Low-Bandwidth Network File System") == ""
    assert ap.work_name("An Overly Long Head Of A Title: the rest") == ""
    assert ap.name_span("We extend FM-Delta and FM++ here.", "FM") is None
    assert ap.name_span("Quake re-partitions the index.", "Quake") is None  # first word
    assert ap.name_span("Later, Quake re-partitions.", "Quake") == (7, 12)


def test_a_term_or_category_is_cited_once_and_a_work_may_follow_itself(tmp_path):
    # a technique or a category gets its works where it first stands; a work that
    # the next sentences take something from again is cited there again (the
    # authors repeat a work back to back; no spacing window)
    sents = [
        "Delta compression stores differences.",
        "Entropy coders shrink symbols.",
        "Another filler about hubs.",
        "A third filler about sketches.",
        "We apply delta compression per tensor.",
        "Hubs grow fast.",
        "Entropy coders are old.",
    ]
    files = project(tmp_path, intro=" ".join(sents) + "\n")

    def term(sentence, anchor, key):
        r = res(sentence, anchor, [key], "certain", cands=[cand(key, key.upper())])
        r.slot.attaches_to, r.slot.thing = "term", "delta compression"
        return r

    def category(sentence, anchor, key):
        r = _open(sentence, anchor, [key])
        r.slot.reason = "category"
        return r

    rep = ScanReport(items=[
        _item(sents[0], [term(sents[0], "Delta compression", "d1")]),
        _item(sents[1], [category(sents[1], "Entropy coders", "c1")]),
        _item(sents[2], [_open(sents[2], "hubs", ["h1"])]),
        _item(sents[3], [_open(sents[3], "sketches", ["s1"])]),
        _item(sents[4], [term(sents[4], "delta compression", "d2")]),  # the term again
        _item(sents[5], [_open(sents[5], "Hubs", ["s1"])]),  # s1 again, two sentences on
        _item(sents[6], [category(sents[6], "Entropy coders", "c2")]),  # the category again
    ])  # fmt: skip
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + " ".join(sents))
    assert [i.key for i in plan.inserted] == ["d1", "c1", "h1", "s1", "s1"]
    assert any(
        n.startswith("2 chosen citations were not written a second time")
        for n in plan.notes
    )


def test_a_named_system_is_cited_again_in_a_new_section_and_in_a_table(tmp_path):
    # where a reader meets the name anew: its first mention in a further section and
    # each table or caption; a "Name:" label in a section that cited it already is a
    # mention like any other
    intro = (
        "ZipNN reorders float bytes. ZipNN is fast.\n"
        "\\section{Evaluation}\nWe run ZipNN on a cluster. ZipNN wins.\n"
        "\\begin{itemize}\n\\item \\textbf{ZipNN:} groups floats by byte.\n\\end{itemize}\n"
        "\\begin{tabular}{ll}\nZipNN & 3.1 \\\\\n\\end{tabular}\n"
    )
    files = project(tmp_path, intro=intro)
    s1 = "ZipNN reorders float bytes."
    r = res(
        s1,
        "ZipNN",
        ["zipnn"],
        "certain",
        cands=[cand("zipnn", "ZipNN: Lossless Compression")],
    )
    r.slot.thing = "ZipNN"
    table = ScanItem(
        file="sec/intro.tex", line=8, section="evaluation", sentence="ZipNN & 3.1",
        part="table",
    )  # fmt: skip
    rep = ScanReport(items=[_item(s1, [r]), table])
    mentions = [
        ("sec/intro.tex", 1, s1, "intro"),
        ("sec/intro.tex", 1, "ZipNN is fast.", "intro"),
        ("sec/intro.tex", 3, "We run ZipNN on a cluster.", "evaluation"),
        ("sec/intro.tex", 3, "ZipNN wins.", "evaluation"),
        ("sec/intro.tex", 5, "ZipNN: groups floats by byte.", "evaluation"),
        ("sec/intro.tex", 8, "ZipNN & 3.1", "evaluation"),
    ]
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + intro, mentions=mentions)
    new = plan.texts["sec/intro.tex"]
    assert new == (
        "ZipNN~\\cite{zipnn} reorders float bytes. ZipNN is fast.\n"
        "\\section{Evaluation}\nWe run ZipNN~\\cite{zipnn} on a cluster. ZipNN wins.\n"
        "\\begin{itemize}\n\\item \\textbf{ZipNN:} groups floats by byte.\n\\end{itemize}\n"
        "\\begin{tabular}{ll}\nZipNN~\\cite{zipnn} & 3.1 \\\\\n\\end{tabular}\n"
    )
    assert [i.why for i in plan.inserted[1:]] == [ap.AGAIN_SECTION, ap.AGAIN_FLOAT]
    assert plan.texts["refs.bib"].count("@inproceedings{zipnn,") == 1
    # without the sentence list nothing is repeated
    assert len(ap.plan_citations(rep, tmp_path, files, MAIN + intro).inserted) == 1


def test_a_mention_that_takes_nothing_is_cited_only_where_the_work_is_first_cited(
    tmp_path,
):
    # a citation says the sentence comes from the work: "Ours beats ZipLLM" is the
    # paper's own result, so ZipLLM (cited before) is not cited there; FM-Delta, met
    # there first, is; "ZipLLM pairs whole models" takes something from ZipLLM again
    sents = [
        "ZipLLM stores each tensor once.",
        "A filler about codecs.",
        "Another filler about hubs.",
        "A third filler about sketches.",
        "Ours beats ZipLLM and FM-Delta by 20 points.",
        "ZipLLM pairs whole models.",
    ]
    # the last sentence opens a new paragraph: within one, a named work is cited once
    text = " ".join(sents[:5]) + "\n\n" + sents[5] + "\n"
    files = project(tmp_path, intro=text)
    zip_ = cand("zipllm", "ZipLLM: Efficient LLM Storage")
    fm = cand("fmdelta", "FM-Delta: Lossless Compression")

    def name(sentence, anchor, c, attributes=True):
        r = res(sentence, anchor, [c.rec.cite_key], "certain", cands=[c])
        r.slot.thing, r.slot.attributes = anchor, attributes
        return r

    rep = ScanReport(items=[
        _item(sents[0], [name(sents[0], "ZipLLM", zip_)]),
        _item(sents[1], [_open(sents[1], "codecs", ["c1"])]),
        _item(sents[2], [_open(sents[2], "hubs", ["h1"])]),
        _item(sents[3], [_open(sents[3], "sketches", ["k1"])]),
        _item(sents[4], [
            name(sents[4], "ZipLLM", zip_, attributes=False),
            name(sents[4], "FM-Delta", fm, attributes=False),
        ]),
        _item(sents[5], [name(sents[5], "ZipLLM", zip_)]),
    ])  # fmt: skip
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + text)
    assert [(i.sentence, i.key) for i in plan.inserted] == [
        (sents[0], "zipllm"),
        (sents[1], "c1"),
        (sents[2], "h1"),
        (sents[3], "k1"),
        (sents[4], "fmdelta"),
        (sents[5], "zipllm"),
    ]
    assert any(
        n.startswith("1 mentions of a work cited earlier were not cited again")
        for n in plan.notes
    )


def test_the_page_written_is_the_page_the_rule_chose(tmp_path):
    # every page of a spot carries the thing's key: the best ranked one was chosen,
    # and it is the one written (not the last, an unconfirmed blog post)
    files = project(tmp_path)

    def page(url, title, verified=True):
        return PageSuggestion(
            title=title, url=url, raw_reference="", times_cited=1, verified=verified,
            bibtex=f"@misc{{gitlfspage,\n  title = {{{title}}},\n  howpublished = {{\\url{{{url}}}}}\n}}",
        )  # fmt: skip

    pages = [
        page("https://github.com/git-lfs/git-lfs", "Git LFS"),
        page("https://example.org/blog/chunks", "A blog post", verified=False),
    ]
    rep = ScanReport(
        items=[
            _item(S2, [res(S2, "Git LFS", ["gitlfspage"], "tool page", pages=pages)])
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + INTRO)
    [one] = plan.inserted
    assert (one.title, one.url) == ("Git LFS", "https://github.com/git-lfs/git-lfs")
    assert "github.com/git-lfs/git-lfs" in plan.texts["refs.bib"]
    assert "example.org" not in plan.texts["refs.bib"]


def test_numbers_and_own_artefacts_are_listed_for_the_author(tmp_path):
    sent = "Storage grew from 0.28 PB to 76 PB, measured on our in-house simulator."
    files = project(tmp_path, intro=sent + "\n")
    fact = res(
        sent,
        "0.28 PB to 76 PB",
        [],
        status="check_needed",
        cands=[cand("x", "A Report")],
    )
    fact.slot.attaches_to = "fact"
    own = res(sent, "our in-house simulator", [], status="author_must_supply")
    plan = ap.plan_citations(
        ScanReport(items=[_item(sent, [fact, own])]), tmp_path, files, MAIN + sent
    )
    assert plan.skipped == [] and plan.texts == {}
    assert [(s.anchor, s.note, s.suggestions) for s in plan.supply] == [
        ("0.28 PB to 76 PB", ap.FACT_NOTE, ["x: A Report"]),
        ("our in-house simulator", ap.OWN_NOTE, []),
    ]
    md = ap.report_md(plan, [], [], None)
    assert "## For you to supply" in md and "Found, not written: x: A Report" in md
    assert (
        "For you to supply (numbers, reported facts, your own artefacts): **2**" in md
    )


def test_the_last_check_reads_the_planned_files(tmp_path):
    files = project(tmp_path)
    plan = plan_of(tmp_path, files)
    assert ap.check_plan(plan, {"refs.bib": BIB}) == []
    plan.texts["sec/intro.tex"] += "\\section{Bad \\cite{zstd}}\n{\n"
    plan.texts["refs.bib"] = (
        plan.texts["refs.bib"]
        .replace(
            "title = {Zstandard}",
            "title = {Zstd. https://x.org}, note = {Accessed: check date}",
        )
        .replace("@inproceedings{a,", "@inproceedings{gone,")
    )
    notes = ap.check_plan(plan, {"refs.bib": BIB})
    assert any("braces no longer balance" in n for n in notes)
    assert any("a citation inside a heading" in n for n in notes)
    assert any("cited but without a .bib entry: a" in n for n in notes)
    assert any("`zstd`: it holds a placeholder" in n for n in notes)
    assert any("`zstd`: an address in its title" in n for n in notes)


def test_a_preprint_and_its_published_version_are_one_work(tmp_path):
    # two spots chose two records of one work (the arXiv preprint and the paper at
    # its venue): the second is cited by the key the first got
    s1 = "Deduplication finds repeated chunks."
    s2 = "Chunking is content-defined."
    files = project(tmp_path, intro=f"{s1}\n\n{s2}\n")  # two paragraphs
    pre = cand("smith2020arxiv", "Fast Content-Defined Chunking for Backup Storage")
    pub = cand(
        "smith2020fast", "Fast Content-Defined Chunking for Backup Storage Systems"
    )
    pre.rec.paper = pre.rec.paper.model_copy(
        update={"authors": ["Ann Smith", "Bo Li"], "arxiv_id": "2001.01234"}
    )
    pub.rec.paper = pub.rec.paper.model_copy(
        update={"authors": ["Ann Smith", "Bo Li"], "venue": "FAST", "year": 2021}
    )
    rep = ScanReport(
        items=[
            _item(s1, [res(s1, "Deduplication", ["smith2020arxiv"], cands=[pre])]),
            _item(s2, [res(s2, "Chunking", ["smith2020fast"], cands=[pub])]),
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + s1 + "\n\n" + s2)
    assert [i.key for i in plan.inserted] == ["smith2020arxiv", "smith2020arxiv"]
    assert "smith2020fast" not in plan.texts["refs.bib"]


def test_a_prior_work_phrase_cites_the_named_works_it_stands_for_first(tmp_path):
    # "Pegasus and Hermes tier rows ... Prior work on tiering ...": the phrase gets
    # the keys the two names got, then the works found for it, within its count
    s1 = "Pegasus and Hermes tier rows by access frequency."
    s2 = "Prior work on tiering keeps hot rows in memory."
    files = project(tmp_path, intro=f"{s1} {s2}\n")

    def name(anchor, key):
        r = res(s1, anchor, [key], "certain", cands=[cand(key, f"{anchor}: a store")])
        r.slot.thing = anchor
        return r

    work = _open(s2, "Prior work on tiering", ["t1", "t2", "t3", "t4"])
    work.slot.reason, work.slot.refers_to = "prior_work", ["pegasus", "Hermes"]
    work.slot.form = "examples"
    rep = ScanReport(
        items=[
            _item(s1, [name("Pegasus", "peg"), name("Hermes", "her")]),
            _item(s2, [work]),
        ]
    )
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + s1 + " " + s2)
    at_phrase = [i.key for i in plan.inserted if i.sentence == s2]
    assert at_phrase == ["peg", "her", "t1", "t2", "t3"]  # 5: what a body of work takes
    first = next(i for i in plan.inserted if i.sentence == s2)
    assert not first.new_entry and "stands for Pegasus" in first.why
    assert plan.texts["refs.bib"].count("@inproceedings{peg,") == 1


def test_a_prior_work_phrase_lists_the_confirmed_works_it_did_not_write(tmp_path):
    s = "Prior work on tiering keeps hot rows in memory."
    files = project(tmp_path, intro=s + "\n")
    keys = [f"t{i}" for i in range(8)]
    work = _open(s, "Prior work on tiering", keys[:5])
    work.candidates = [cand(k, f"Tiering study {k}") for k in keys]
    work.candidates[7].rec.verdict = "partial"  # not confirmed: not listed
    work.slot.reason, work.slot.form = "prior_work", "examples"
    work.slot.property = ""
    plan = ap.plan_citations(
        ScanReport(items=[_item(s, [work])]), tmp_path, files, MAIN + s
    )
    assert [i.key for i in plan.inserted] == keys[:5]
    [more] = plan.more
    assert more.suggestions == [
        "t5: Tiering study t5 (2020)",
        "t6: Tiering study t6 (2020)",
    ]
    text = ap.report_md(plan, [], [], None, dry_run=True)
    assert '## More works for "prior works" phrases' in text
    assert "t6: Tiering study t6 (2020)" in text


def test_the_runs_spots_are_kept_for_the_evaluation():
    import json

    s = "Prior work on tiering keeps hot rows in memory."
    work = _open(s, "Prior work on tiering", ["t0"])
    work.candidates = [cand("t0", "Tiering study"), cand("t1", "Other study")]
    work.candidates[1].rec.verdict = "partial"
    work.slot.reason = "prior_work"
    empty = ScanItem(
        file="sec/intro.tex", line=2, section="intro", sentence="Nothing here.",
        needs_citation=False,
    )  # fmt: skip
    out = json.loads(ap.spots_json(ScanReport(items=[_item(s, [work]), empty])))
    assert len(out) == 1  # sentences without a searched spot are left out
    [sp] = out[0]["spots"]
    assert (out[0]["file"], out[0]["line"], out[0]["sentence"]) == (
        "sec/intro.tex",
        1,
        s,
    )
    assert (sp["reason"], sp["anchor"], sp["auto_keys"]) == (
        "prior_work", "Prior work on tiering", ["t0"]
    )  # fmt: skip
    assert [(c["key"], c["title"], c["verdict"]) for c in sp["candidates"]] == [
        ("t0", "Tiering study", "supports"),
        ("t1", "Other study", "partial"),
    ]
    assert "abstract" not in json.dumps(out)


def test_a_name_the_paper_uses_is_cited_once_in_each_section_and_paragraph(tmp_path):
    intro = (
        "We build on SGLang for serving. SGLang batches requests well. "
        "SGLang: a serving engine with a radix cache.\n\nSGLang shows the same trend.\n"
    )
    files = project(tmp_path, intro=intro)
    sents = [
        "We build on SGLang for serving.",
        "SGLang batches requests well.",
        "SGLang: a serving engine with a radix cache.",
        "SGLang shows the same trend.",
    ]
    items = []
    for n, t in enumerate(sents):
        r = res(t, "SGLang", ["sglang"], cands=[cand("sglang", "SGLang")])
        r.slot.thing = "SGLang"
        r.slot.role = "background" if n == 3 else "use"  # n == 3: not its own use
        items.append(ScanItem(
            file="sec/intro.tex", line=1, section="intro", sentence=t,
            needs_citation=True, slot_results=[r],
        ))  # fmt: skip
    plan = ap.plan_citations(ScanReport(items=items), tmp_path, files, MAIN + intro)
    new = plan.texts["sec/intro.tex"]
    # the first mention, and the sentence of another role in the next paragraph; not
    # the second use nor the label of the same section
    assert new.count("\\cite{sglang}") == 2
    assert "SGLang batches requests well." in new
    assert "SGLang: a serving" in new
    assert any("not cited again" in n for n in plan.notes)


def test_a_category_is_cited_once_in_each_section(tmp_path):
    intro = (
        "Delta compression saves space. Delta compression is old.\n"
        "\\section{Design}\nWe apply delta compression.\n"
    )
    files = project(tmp_path, intro=intro)
    sents = ["Delta compression saves space.", "Delta compression is old.",
             "We apply delta compression."]  # fmt: skip
    items = []
    for n, t in enumerate(sents):
        r = _open(t, "Delta compression" if n < 2 else "delta compression", ["d1"])
        r.slot.reason, r.slot.thing = "category", "delta compression"
        items.append(_item(t, [r], line=1 if n < 2 else 3))
    top = ["intro", "intro", "design"]
    mentions = [("sec/intro.tex", it.line, it.sentence, t) for it, t in zip(items, top)]
    plan = ap.plan_citations(
        ScanReport(items=items), tmp_path, files, MAIN + intro, mentions=mentions
    )
    assert [i.sentence for i in plan.inserted] == [sents[0], sents[2]]


def test_a_named_work_is_cited_once_in_a_paragraph_but_a_claim_may_cite_it_again(
    tmp_path,
):
    sents = [
        "ZipLLM stores each tensor once.",
        "ZipLLM then groups tensors by family.",
        "Grouping by family cuts storage by half.",
    ]
    files = project(tmp_path, intro=" ".join(sents) + "\n")
    zip_ = cand("zipllm", "ZipLLM: Efficient LLM Storage")

    def name(sentence):
        r = res(sentence, "ZipLLM", ["zipllm"], "certain", cands=[zip_])
        r.slot.thing = "ZipLLM"
        return r

    claim = _open(sents[2], "cuts storage by half", ["zipllm"], kind="claim")
    claim.candidates = [zip_]
    rep = ScanReport(items=[
        _item(sents[0], [name(sents[0])]),
        _item(sents[1], [name(sents[1])]),
        _item(sents[2], [claim]),
    ])  # fmt: skip
    plan = ap.plan_citations(rep, tmp_path, files, MAIN + " ".join(sents))
    assert [i.sentence for i in plan.inserted] == [sents[0], sents[2]]
    assert any("not written again in the same paragraph" in n for n in plan.notes)
