import json

import pytest

pq = pytest.importorskip("pyarrow.parquet")

from citescout.index.db import connect, title_key
from citescout.index.export import export_dataset


@pytest.fixture
def db(tmp_path):
    d = connect(tmp_path / "e.sqlite")
    rows = [
        (1, "ccf", "arxiv", "An arXiv abstract", "https://arxiv.org/pdf/1"),
        (2, "ccf", "usenix", "Publisher text", "data/pdfs/local.pdf"),
        (3, "preprint", "s2bulk", "Bulk abstract", None),
        (4, None, "openalex", "Co-located, not released", None),
        (5, "workshop", "s2", "From the API", None),
    ]
    for pid, tier, src, abstract, link in rows:
        d.execute(
            "INSERT INTO papers (id, dblp_key, title, norm_title, authors, year, tier,"
            " abstract, abstract_src, pdf_url, main_track, non_paper)"
            " VALUES (?,?,?,?,?,2024,?,?,?,?,1,0)",
            (
                pid,
                f"k{pid}",
                f"T{pid}",
                title_key(f"T{pid}"),
                json.dumps(["A B"]),
                tier,
                abstract,
                src,
                link,
            ),
        )
    d.execute("INSERT INTO refs (citing, cited_paper, src) VALUES (1, 3, 'openalex')")
    d.execute(
        "INSERT INTO refs (citing, cited_openalex, src) VALUES (1, 'W9', 'openalex')"
    )
    d.execute(
        "INSERT INTO refs (citing, cited_text, src) VALUES (1, '{\"title\": \"x\"}', 'grobid')"
    )
    d.execute("INSERT INTO refs (citing, cited_paper, src) VALUES (4, 1, 'openalex')")
    d.execute(
        "INSERT INTO external_works (openalex_id, title, year, venue, doi, cited_by, abstract)"
        " VALUES ('W9','Belady',1966,'IBM','10.1/b',500,'secret abstract')"
    )
    d.commit()
    return d


def test_export_writes_only_redistributable_parts(db, tmp_path):
    out = tmp_path / "release"
    st = export_dataset(db, out, version="v-test")
    papers = pq.read_table(out / "papers.parquet").to_pylist()
    assert [p["id"] for p in papers] == [1, 2, 3, 5]  # the co-located row stays out
    assert {p["id"]: p["pdf_url"] for p in papers} == {
        1: "https://arxiv.org/pdf/1",
        2: None,
        3: None,
        5: None,  # no local paths
    }
    assert papers[0]["authors"] == ["A B"]
    abstracts = pq.read_table(out / "abstracts.parquet").to_pylist()
    assert {a["id"]: a["source"] for a in abstracts} == {1: "arxiv", 3: "s2bulk"}
    cites = pq.read_table(out / "citations.parquet").to_pylist()
    assert [(c["citing"], c["cited_paper"], c["cited_openalex"]) for c in cites] == [
        (1, 3, None),
        (1, None, "W9"),  # no reference strings, no unreleased citing paper
    ]
    ext = pq.read_table(out / "external_works.parquet")
    assert "abstract" not in ext.column_names
    man = json.loads((out / "manifest.json").read_text())
    assert man["version"] == "v-test" and man["papers"] == 4 and man["abstracts"] == 2
    assert man["pdf_links"] == 1 and st.citations_resolved == 1
    sums = (out / "SHA256SUMS").read_text()
    assert "papers.parquet" in sums and "manifest.json" not in sums


def test_card_is_written_from_the_manifest(db, tmp_path):
    from citescout.index.export import write_card

    out = tmp_path / "r"
    export_dataset(db, out, version="v-test")
    write_card(out)
    card = (out / "README.md").read_text()
    assert card.startswith("---\nlicense: odc-by")
    assert "CiteScout CS papers (v-test)" in card and "arxiv 1, s2bulk 1" in card
