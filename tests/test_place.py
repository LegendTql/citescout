import json
from pathlib import Path

import pytest

from citescout.place import (
    DocIndex,
    Edit,
    Span,
    apply_edits,
    cite_edit,
    insertion_point,
    locate,
    mask_dead_text,
    spot_point,
)

CASES = json.loads(
    (Path(__file__).parents[1] / "extensions/shared/placement-cases.json").read_text()
)
MARK = "▮"


def _named(kind):
    return [pytest.param(c, id=c["name"]) for c in CASES[kind]]


@pytest.mark.parametrize("case", _named("insertion_point"))
def test_insertion_point(case):
    raw = case["text"]
    want = raw.replace("⟦", "").replace("⟧", "").index(MARK)
    clean = raw.replace(MARK, "")
    start = clean.index("⟦")
    end = clean.index("⟧") - 1
    text = clean.replace("⟦", "").replace("⟧", "")
    assert insertion_point(text, Span(start, end)) == want, (
        text[:want] + MARK + text[want:]
    )


@pytest.mark.parametrize("case", _named("cite_edit"))
def test_cite_edit(case):
    at = case["text"].index(MARK)
    text = case["text"].replace(MARK, "")
    e = cite_edit(text, at, case["key"])
    got = None if e is None else apply_edits(text, [e])
    assert got == case["expect"]


@pytest.mark.parametrize("case", _named("locate"))
def test_locate(case):
    got = locate(case["text"], case["sentence"], case["line"])
    if case["expect"] is None:
        assert got is None
        return
    assert got is not None
    span, _approx = got
    assert case["text"][span.start : span.end] == case["expect"]
    if "expect_start_line" in case:
        assert case["text"].count("\n", 0, span.start) + 1 == case["expect_start_line"]


def test_spot_point_goes_after_the_spots_last_word():
    text = "We compare \\emph{Zstandard} and Brotli with LZ77 on logs."
    span, _ = locate(text, "We compare Zstandard and Brotli with LZ77 on logs.", 1)
    sent = "We compare Zstandard and Brotli with LZ77 on logs."
    z = sent.index("Zstandard")
    at = spot_point(text, span, sent, (z, z + len("Zstandard")))
    assert text[:at].endswith("\\emph{Zstandard}")
    b = sent.index("Brotli")
    assert text[: spot_point(text, span, sent, (b, b + 6))].endswith("Brotli")
    # a spot that ends the sentence, or the whole sentence: before the full stop
    assert text[: spot_point(text, span, sent, (0, len(sent)))].endswith("on logs")
    logs = sent.index("logs")
    assert text[: spot_point(text, span, sent, (logs, logs + 4))].endswith("on logs")


def test_two_keys_at_one_spot_share_a_cite_command():
    text = "We use Raft. Next."
    at = text.index(".")
    e1 = cite_edit(text, at, "a")
    t1 = apply_edits(text, [e1])
    e2 = cite_edit(t1, at, "b")
    assert apply_edits(t1, [e2]) == "We use Raft~\\cite{a,b}. Next."
    assert cite_edit(text, at, "a", command="citep") == Edit(at, at, "~\\citep{a}")


# --- where a citation lands inside the sentence (found by reading a written paper) ---


def _cite_at(src: str, sentence: str, anchor: str, line: int = 1) -> str:
    idx = DocIndex(mask_dead_text(src))
    got = locate(idx, sentence, line)
    assert got is not None
    a = sentence.index(anchor)
    at = spot_point(idx.text, got[0], sentence, (a, a + len(anchor)))
    e = cite_edit(src, at, "k")
    assert e is not None
    return apply_edits(src, [e])


def test_cite_stays_inside_a_parenthesis_opened_before_the_spot():
    src = "We store blobs in object stores (e.g., S3, R2). Next one."
    sent = "We store blobs in object stores (e.g., S3, R2)."
    assert "(e.g., S3, R2~\\cite{k})." in _cite_at(src, sent, "R2")
    assert "(e.g., S3~\\cite{k}, R2)." in _cite_at(src, sent, "S3")
    src = "Systems assume it is there (e.g., via model cards); it is not."
    assert "via model cards~\\cite{k});" in _cite_at(src, src, "model cards")


def test_cite_goes_after_a_parenthesis_that_the_spot_opened():
    src = "Content-Defined Chunking (CDC) recovers that redundancy."
    assert "(CDC)~\\cite{k} recovers" in _cite_at(
        src, src, "Content-Defined Chunking (CDC)"
    )
    src = "Standard metrics (e.g., cosine) operate at the value level."
    assert "cosine)~\\cite{k} operate" in _cite_at(
        src, src, "Standard metrics (e.g., cosine)"
    )


def test_whole_sentence_spot_still_ends_after_the_parenthesis():
    src = "Tail latency grows quickly (by 3x). Next one."
    sent = "Tail latency grows quickly (by 3x)."
    assert "(by 3x)~\\cite{k}." in _cite_at(src, sent, sent[:-1])


def test_cite_never_splits_a_name():
    src = "It is a compact CountSketch-based fingerprint of the data."
    assert "CountSketch-based~\\cite{k} fingerprint" in _cite_at(
        src, src, "CountSketch"
    )
    src = "The codec FM++ is lossless and fast."
    assert "FM++~\\cite{k} is" in _cite_at(src, src, "FM")
    src = "The difference---by subtraction---is small."
    assert "difference~\\cite{k}---by" in _cite_at(src, src, "difference")


def test_cite_is_not_put_inside_a_run_in_heading():
    src = "\\noindent\\textbf{Data Deduplication.}\nDeduplication keeps only unique blocks."
    sent = "Data Deduplication. Deduplication keeps only unique blocks."
    out = _cite_at(src, sent, "Deduplication")
    assert "\\textbf{Data Deduplication.}\nDeduplication~\\cite{k} keeps" in out
    # the heading's words do not come again: the sentence end
    src = "\\paragraph{Storage layout.} Blobs are kept in one file."
    sent = "Storage layout. Blobs are kept in one file."
    assert _cite_at(src, sent, "Storage layout").endswith("one file~\\cite{k}.")
    # \\paragraph's argument is a heading also without a final mark
    src = "\\paragraph{Storage layout} The storage layout keeps blobs in one file."
    sent = "Storage layout The storage layout keeps blobs in one file."
    assert "\\paragraph{Storage layout} The storage layout~\\cite{k} keeps" in _cite_at(
        src, sent, "Storage layout"
    )
    # bold words that open a sentence without ending it are not a heading
    src = "\\textbf{Zstandard} is a compressor we use."
    assert "\\textbf{Zstandard~\\cite{k}} is" in _cite_at(
        src, src.replace("\\textbf{", "").replace("}", ""), "Zstandard"
    )


def test_cite_may_sit_in_an_item_label_that_names_a_system():
    src = "\\item \\textbf{ZipNN:} groups floating-point numbers by byte."
    sent = "ZipNN: groups floating-point numbers by byte."
    assert "\\textbf{ZipNN~\\cite{k}:}" in _cite_at(src, sent, "ZipNN")


def test_a_comment_only_line_does_not_end_the_sentence_for_placement():
    src = "Mappings are stored in a\n%lightweight\nmetadata database (PostgreSQL)\n%(SQLite),\nfor lookups. Next."
    sent = "Mappings are stored in a metadata database (PostgreSQL) for lookups."
    assert "(PostgreSQL~\\cite{k})\n%(SQLite),\nfor lookups." in _cite_at(
        src, sent, "PostgreSQL"
    )
