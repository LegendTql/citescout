"""Local title table built from the DBLP dump and arXiv harvest parts (I3a)."""

import gzip
import json
import sqlite3

from typer.testing import CliRunner

from citescout.evaluation.cli import eval_app
from citescout.evaluation.fabrication import TITLES_PREFIX_SQL
from citescout.evaluation.titles import build_titles, open_titles
from citescout.index.db import title_key

DTD = """<!ELEMENT dblp (article|inproceedings|proceedings|www)*>
<!ENTITY uuml "&#252;">
<!ENTITY eacute "&#233;">
"""
XML = """<?xml version="1.0" encoding="ISO-8859-1"?>
<!DOCTYPE dblp SYSTEM "dblp.dtd">
<dblp>
<article key="journals/corr/abs-1901-00001"><author>J&uuml;rgen M&uuml;ller 0002</author>
<title>Caf&eacute; <i>Caching</i> for Key-Value Stores.</title><year>2019</year></article>
<inproceedings key="conf/usenix/Doe20"><author>Jane Doe</author><author>Bo Li</author>
<title>Serverless Cold Starts Revisited</title><year>2020</year></inproceedings>
<www key="homepages/x/Y"><author>Jane Doe</author><title>Home Page</title></www>
<inproceedings key="conf/osdi/Dup21"><author>Other Person</author>
<title>Serverless cold starts revisited.</title><year>2021</year></inproceedings>
<proceedings key="conf/osdi/2021"><editor>Ed Itor</editor>
<title>15th USENIX Symposium on Operating Systems Design</title><year>2021</year></proceedings>
</dblp>
"""


def _fixture(tmp_path):
    d = tmp_path / "dblp"
    d.mkdir()
    (d / "dblp.dtd").write_text(DTD)
    with gzip.open(d / "dblp.xml.gz", "wb") as f:
        f.write(XML.encode("iso-8859-1"))
    parts = tmp_path / "arxiv"
    parts.mkdir()
    recs = [
        {"arxiv": "2101.00001", "title": "An  arXiv-only\n Preprint on Paging",
         "created": "2021-01-04", "authors": ["Smith", "Jones"]},
        {"arxiv": "2101.00002", "title": "Serverless Cold Starts Revisited",
         "created": "2022-01-01", "authors": ["Zed"]},
    ]  # fmt: skip
    with gzip.open(parts / "part_00000.jsonl.gz", "wt") as f:
        f.write("\n".join(json.dumps(r) for r in recs) + '\n{"arxiv": "trunc')
    return d / "dblp.xml.gz", parts


def test_build_titles_from_dblp_and_arxiv(tmp_path):
    dblp, parts = _fixture(tmp_path)
    out = tmp_path / "titles.sqlite"
    msgs = []
    counts = build_titles(out, dblp, parts, progress=msgs.append, batch=2)
    assert counts == {"dblp": 4, "arxiv": 2, "titles": 4}
    assert msgs and "dblp" in msgs[0]
    db = sqlite3.connect(out)
    rows = {r[0]: r[1:] for r in db.execute("SELECT * FROM titles")}
    assert rows[title_key("Café Caching for Key-Value Stores")] == (
        "Café Caching for Key-Value Stores",
        2019,
        "müller",
        "dblp:journals/corr/abs-1901-00001",
    )
    assert rows[title_key("Serverless Cold Starts Revisited")][1:3] == (
        2020,
        "doe",
    )  # first record wins (DBLP before arXiv, file order within DBLP)
    assert rows[title_key("An arXiv-only Preprint on Paging")] == (
        "An arXiv-only Preprint on Paging",
        2021,
        "smith",
        "arxiv:2101.00001",
    )
    assert title_key("Home Page") not in rows
    plan = " ".join(
        r[3]
        for r in db.execute("EXPLAIN QUERY PLAN " + TITLES_PREFIX_SQL, ("ab", "ab{"))
    )
    assert "SCAN" not in plan
    db.close()
    assert open_titles(tmp_path / "missing.sqlite") is None
    t = open_titles(out)
    assert t.execute("SELECT count(*) FROM titles").fetchone()[0] == 4
    t.close()


def test_build_titles_cli(tmp_path):
    dblp, parts = _fixture(tmp_path)
    out = tmp_path / "t" / "titles.sqlite"
    r = CliRunner().invoke(
        eval_app,
        ["build-titles", "--dblp", str(dblp), "--arxiv-parts", str(parts),
         "--out", str(out)],
    )  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "4 titles" in r.output and out.is_file()
    r = CliRunner().invoke(
        eval_app, ["build-titles", "--dblp", str(tmp_path / "nope.xml.gz")]
    )
    assert r.exit_code == 2
