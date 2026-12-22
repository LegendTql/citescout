import json

import pytest

from citescout.index.db import connect, title_key
from citescout.index.enrich_s2_batch import enrich_s2_batch


@pytest.fixture
def db(tmp_path):
    d = connect(tmp_path / "b.sqlite")
    for i, (venue, arxiv, doi) in enumerate(
        [
            ("NeurIPS", "2106.00001", None),
            ("ICML", None, "10.1/icml"),
            ("NeurIPS", None, None),
            ("OSDI", "2101.00009", None),
        ],
        start=1,
    ):
        d.execute(
            "INSERT INTO papers (id, dblp_key, title, norm_title, year, venue_abbr, main_track,"
            " non_paper, tier, arxiv_id, doi) VALUES (?,?,?,?,2021,?,1,0,'ccf',?,?)",
            (i, f"k{i}", f"Paper {i}", title_key(f"Paper {i}"), venue, arxiv, doi),
        )
    d.commit()
    return d


def test_batch_fills_abstract_links_and_references(db):
    calls = []

    def post(ids, fields):
        calls.append(list(ids))
        out = []
        for i in ids:
            if i == "ARXIV:2106.00001":
                out.append(
                    {
                        "paperId": "S1",
                        "abstract": "We train models.",
                        "citationCount": 7,
                        "externalIds": {"ArXiv": "2106.00001"},
                        "openAccessPdf": {"url": "https://arxiv.org/pdf/2106.00001"},
                        "references": [
                            {
                                "title": "Attention Is All You Need",
                                "year": 2017,
                                "externalIds": {"ArXiv": "1706.03762"},
                            },
                            {
                                "title": "Some DOI Paper",
                                "year": 2019,
                                "externalIds": {"DOI": "10.5/X"},
                            },
                            {"title": None, "externalIds": {}},
                        ],
                    }
                )
            else:
                out.append(None)
        return 200, out, {}

    stats = enrich_s2_batch(db, post, ["NeurIPS", "ICML"], sleep=lambda s: None)
    assert calls == [
        ["ARXIV:2106.00001", "DOI:10.1/icml"]
    ]  # paper 3 has no id; OSDI not asked
    assert (stats.done, stats.found, stats.abstracts, stats.with_refs, stats.refs) == (
        2,
        1,
        1,
        1,
        2,
    )
    row = db.execute(
        "SELECT abstract, abstract_src, pdf_url, s2_id, refs_status, s2b_status FROM papers WHERE id=1"
    ).fetchone()
    assert tuple(row) == (
        "We train models.",
        "s2",
        "https://arxiv.org/pdf/2106.00001",
        "S1",
        "s2",
        "ok",
    )
    refs = db.execute(
        "SELECT cited_doi, cited_text, src FROM refs WHERE citing=1 ORDER BY rowid"
    ).fetchall()
    assert [r[0] for r in refs] == [None, "10.5/x"]
    assert json.loads(refs[0][1]) == {
        "title": "Attention Is All You Need",
        "year": 2017,
        "arxiv": "1706.03762",
    }
    assert {r[2] for r in refs} == {"s2"}
    assert (
        db.execute("SELECT s2b_status FROM papers WHERE id=2").fetchone()[0]
        == "notfound"
    )
    # a second run asks nothing again
    assert (
        enrich_s2_batch(db, post, ["NeurIPS", "ICML"], sleep=lambda s: None).done == 0
    )


def test_batch_keeps_existing_data_and_retries_on_429(db):
    db.execute("UPDATE papers SET abstract='mine', pdf_url='local.pdf' WHERE id=1")
    db.commit()
    seq = iter(
        [
            (429, None, {"Retry-After": "1"}),
            (
                200,
                [
                    {
                        "paperId": "S1",
                        "abstract": "theirs",
                        "openAccessPdf": {"url": "u"},
                        "references": [],
                    },
                    None,
                ],
                {},
            ),
        ]
    )
    waits = []
    enrich_s2_batch(
        db, lambda ids, f: next(seq), ["NeurIPS", "ICML"], sleep=waits.append
    )
    assert 1.0 in waits
    row = db.execute(
        "SELECT abstract, pdf_url, refs_status, s2b_status FROM papers WHERE id=1"
    ).fetchone()
    assert tuple(row) == (
        "mine",
        "local.pdf",
        None,
        "ok",
    )  # no references: refs_status untouched
