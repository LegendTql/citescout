import re

from citescout.evaluation.latex import (
    _MAX_DEPTH,
    _resolve,
    _strip_comments,
    all_sentences,
    find_main_tex,
    flatten,
    flatten_map,
)
from citescout.scan import AuditResult, ScanItem, ScanPlan, ScanReport
from citescout.scan_report import render_markdown, to_json


def _old_flatten(files, main):
    pat = re.compile(r"\\(?:input|include)\s*\{([^}]*)\}")

    def expand(path, depth):
        text = _strip_comments(files.get(path, ""))
        if depth >= _MAX_DEPTH:
            return text

        def sub(m):
            target = _resolve(files, m.group(1))
            return expand(target, depth + 1) if target else ""

        return pat.sub(sub, text)

    return expand(main, 0)


FILES = {
    "main.tex": "Intro.\n\\input{sec/a}\nEnd.\n",
    "sec/a.tex": "A one.\nA two \\input{sec/b} tail.\n",
    "sec/b.tex": "B one.\nB two \\cite{k}.\n",
}


def test_file_line_map_nested_and_midline():
    text, lmap = flatten_map(FILES, "main.tex")
    assert len(lmap) == len(text.split("\n"))
    sents = all_sentences(text)
    s = next(s for s in sents if "k" in s.keys)
    assert lmap[s.line - 1] == ("sec/b.tex", 2)
    assert lmap[0] == ("main.tex", 1)
    # a line that starts with an \input maps into the inlined file
    assert lmap[1] == ("sec/a.tex", 1)
    # the line after the inlined text is the parent's again
    assert lmap[-2] == ("main.tex", 3)


def test_flatten_unchanged(latex_files):
    cases = [
        (latex_files, find_main_tex(latex_files)),
        (latex_files, "main.tex"),
        (FILES, "main.tex"),
        ({"m.tex": "x \\input{m}\n"}, "m.tex"),  # self-recursion
        ({"m.tex": "a\\input{nope}b\n% c\n\\include{ s }\n", "s.tex": "z"}, "m.tex"),
    ]
    for files, main in cases:
        assert flatten(files, main) == _old_flatten(files, main)
        text, lmap = flatten_map(files, main)
        assert text == _old_flatten(files, main)
        assert len(lmap) == len(text.split("\n"))


def _report(*uses):
    items = [
        ScanItem(file="a.tex", line=n, section="s", sentence=f"sent {n}", cites=[c])
        for n, c in enumerate(uses, start=1)
    ]
    return ScanReport(items=items), ScanPlan([], {}, [], [])


def test_report_summary_by_unique_key():
    rep, plan = _report(
        *[AuditResult(key="k", status="exists", support="supports")] * 3,
        AuditResult(key="z", status="exists", support="no"),
    )
    md = render_markdown(rep, plan)
    assert (
        "Citations checked: 4 uses of 2 keys (2 exist, 0 flagged, 0 not papers; "
        "1 with doubtful support)" in md
    )
    assert "## Citations by key" in md
    assert re.search(r"\| `k` \| exists \| 3 \| a.tex:1, a.tex:2, a.tex:3 \|", md)
    assert md.index("`z`") < md.index("`k`")  # flagged key first
    assert "**a.tex:4:**" in md and "flattened document" not in md


def test_header_counts_partition_keys_with_doubtful_support():
    rep, plan = _report(
        AuditResult(key="a", status="exists", support="no"),
        AuditResult(key="b", status="exists", support="supports"),
        AuditResult(key="c", status="not_a_paper"),
        AuditResult(key="d", status="unverified"),
    )
    md = render_markdown(rep, plan)
    m = re.search(
        r"(\d+) uses of (\d+) keys \((\d+) exist, (\d+) flagged, (\d+) not papers; "
        r"(\d+) with doubtful support\)",
        md,
    )
    assert m, md
    uses, k, e, f, p, s = map(int, m.groups())
    assert (uses, k, e, f, p, s) == (4, 4, 2, 1, 1, 1)
    assert e + f + p == k
    sm = to_json(rep, plan)["summary"]
    assert sm["keys_total"] == 4 and sm["uses_total"] == 4
    assert sm["keys_by_status"] == {"exists": 2, "unverified": 1, "not_a_paper": 1}
    assert sm["keys_doubtful_support"] == 1
    assert sum(sm["keys_by_status"].values()) == sm["keys_total"]
    assert sm["uses_by_status"] == {"exists": 2, "unverified": 1, "not_a_paper": 1}
    # per-use fields keep their pre-branch meaning
    assert sm["exists"] == 2 and sm["flagged"] == 1 and sm["not_a_paper"] == 1


def test_where_is_capped_at_five():
    rep, plan = _report(*[AuditResult(key="k", status="exists")] * 7)
    assert "a.tex:5, +2 more" in render_markdown(rep, plan)


def test_json_has_keys_section():
    rep, plan = _report(
        AuditResult(key="k", status="exists", support="partial"),
        AuditResult(key="k", status="exists", support="partial"),
    )
    keys = to_json(rep, plan)["keys"]
    assert keys == [
        {
            "key": "k",
            "status": "exists",
            "uses": 2,
            "where": ["a.tex:1", "a.tex:2"],
            "support": {"partial": 2},
        }
    ]


def _loc_of_key(files, key):
    text, lmap = flatten_map(files, "m.tex")
    s = next(s for s in all_sentences(text) if key in s.keys)
    return lmap[s.line - 1]


def test_file_line_map_text_after_input_without_trailing_newline():
    files = {"m.tex": "Top.\nAfter \\input{b} then \\cite{x}.\n", "b.tex": "B1.\nB2"}
    assert _loc_of_key(files, "x") == ("m.tex", 2)
    nested = {**files, "b.tex": "B1.\n\\input{c}", "c.tex": "C1.\nC2"}
    assert _loc_of_key(nested, "x") == ("m.tex", 2)


def test_file_line_map_prefix_before_input():
    files = {
        "m.tex": "Top.\nPre \\input{b}\nEnd \\cite{y}.\n",
        "b.tex": "B1.\nB2 \\cite{z}.\n",
    }
    lmap = flatten_map(files, "m.tex")[1]
    assert lmap[1] == ("m.tex", 2)  # "Pre B1." has parent text
    assert _loc_of_key(files, "z") == ("b.tex", 2)
    assert _loc_of_key(files, "y") == ("m.tex", 3)
