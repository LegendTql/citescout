from datetime import date

import pytest

from citescout.index.conf_dates import parse_conf_date, read_dblp, store
from citescout.index.db import connect, published_before_sql, row_to_paper

TITLES = [
    (
        "23rd USENIX Symposium on Networked Systems Design and Implementation, NSDI 2026, Renton, WA, May 4-6, 2026.",
        2026,
        date(2026, 5, 4),
    ),
    (
        "Proceedings of the ACM SIGOPS 32nd Symposium on Operating Systems Principles, SOSP 2026, Prague, Czech Republic, 29 September 2026 - 2 October 2026",
        2026,
        date(2026, 9, 29),
    ),
    (
        "2025 USENIX Annual Technical Conference, USENIX ATC 2025, Boston, MA, USA, July 7-9, 2025",
        2025,
        date(2025, 7, 7),
    ),
    (
        "Proceedings of the Conference, Vienna, Austria, July 30 - August 1, 2024",
        2024,
        date(2024, 7, 30),
    ),
    ("31st Symposium, Somewhere, 4-6 May 2026", 2026, date(2026, 5, 4)),
    ("A Conference, Lisbon, 29 September - 2 October 2026", 2026, date(2026, 9, 29)),
    (
        "Findings of EMNLP 2026, Budapest, Hungary, October 24-29, 2026",
        2026,
        date(2026, 10, 24),
    ),
    (
        "Proceedings of the 2025 Workshop, held in December 2024 style",
        2025,
        None,
    ),  # no day
    (
        "The Thirteenth International Conference, ICLR 2025, Singapore, April 24-28, 2025",
        2025,
        date(2025, 4, 24),
    ),
    (
        "Festschrift for a society founded May 3, 1971, Springer 2026",
        2026,
        None,
    ),  # another event's date
    ("Proceedings without any date, 2026", 2026, None),
]


@pytest.mark.parametrize(("title", "year", "want"), TITLES)
def test_the_first_day_is_read_from_a_proceedings_title(title, year, want):
    assert parse_conf_date(title, year) == want


XML = """<dblp>
<inproceedings mdate="2026-05-18" key="conf/nsdi/WangLSYC26">
<author>A</author><title>ZipLLM: Efficient LLM Storage.</title>
<year>2026</year><crossref>conf/nsdi/2026</crossref>
</inproceedings><proceedings mdate="2026-05-18" key="conf/nsdi/2026">
<title>23rd USENIX Symposium, NSDI 2026, Renton, WA, May 4-6, 2026.</title>
<year>2026</year>
</proceedings>
<article key="journals/pvldb/X26"><title>No conference.</title><year>2026</year></article>
<inproceedings key="conf/x/Y26"><title>Linked to nothing dated</title><crossref>conf/x/2026</crossref></inproceedings>
<proceedings key="conf/x/2026"><title>X 2026, Proceedings</title><year>2026</year></proceedings>
</dblp>"""


def test_dblp_records_give_dates_and_links():
    dates, cross = read_dblp(XML.splitlines(keepends=True))
    assert dates == {"conf/nsdi/2026": date(2026, 5, 4)}
    assert cross == {
        "conf/nsdi/WangLSYC26": "conf/nsdi/2026",
        "conf/x/Y26": "conf/x/2026",
    }


def test_the_cutoff_uses_the_conference_day_only_where_no_date_is_known(tmp_path):
    db = connect(tmp_path / "p.sqlite")
    rows = [
        (1, "conf/nsdi/WangLSYC26", "ZipLLM", 2026, None),  # dated by its conference
        (2, "conf/x/Y26", "No date at all", 2026, None),
        (3, "conf/nsdi/Old26", "Has its own date", 2026, "2026-11-30"),
        (4, "conf/z/Q25", "Last year", 2025, None),
    ]
    db.executemany(
        "INSERT INTO papers (id, dblp_key, type, title, norm_title, authors, year, "
        "pub_date, main_track) VALUES (?, ?, 'inproceedings', ?, ?, '[]', ?, ?, 1)",
        [(i, k, t, t.lower(), y, d) for i, k, t, y, d in rows],
    )
    dates = {"conf/nsdi/2026": date(2026, 5, 4)}
    cross = {
        "conf/nsdi/WangLSYC26": "conf/nsdi/2026",
        "conf/nsdi/Old26": "conf/nsdi/2026",
    }
    assert store(db, dates, cross) == 2
    got = dict(db.execute("SELECT id, conf_date FROM papers"))
    assert got == {1: "2026-05-04", 2: None, 3: "2026-05-04", 4: None}
    assert dict(db.execute("SELECT id, pub_date FROM papers"))[1] is None  # untouched

    def before(day: str) -> list[int]:
        sql = f"SELECT id FROM papers p WHERE {published_before_sql('p')} ORDER BY id"
        return [r[0] for r in db.execute(sql, (day, int(day[:4])))]

    # cutoff in September 2026: the May conference paper is visible, the undated
    # paper of the cutoff year and the one published in November are not
    assert before("2026-09-28") == [1, 4]
    assert before("2026-04-01") == [4]  # before the conference
    assert before("2027-01-15") == [1, 2, 3, 4]
    p1 = row_to_paper(db.execute("SELECT * FROM papers WHERE id = 1").fetchone())
    p3 = row_to_paper(db.execute("SELECT * FROM papers WHERE id = 3").fetchone())
    assert p1.publication_date == date(2026, 5, 4)
    assert p3.publication_date == date(2026, 11, 30)  # its own date wins


def test_journal_volume_and_number_are_read_and_stored(tmp_path):
    from citescout.index.conf_dates import store_volumes

    xml = """<dblp>
<article key="journals/pacmmod/XiangWXYZO25"><title>NeurStore</title>
<volume>3</volume><number>6</number><pages>344:1-344:26</pages><year>2025</year></article>
<article key="journals/tpami/Old11"><title>Old</title><volume>33</volume><year>2011</year></article>
<article key="journals/x/None"><title>No volume</title></article>
</dblp>"""
    volumes: dict = {}
    read_dblp(xml.splitlines(keepends=True), volumes)
    assert volumes == {
        "journals/pacmmod/XiangWXYZO25": ("3", "6"),
        "journals/tpami/Old11": ("33", ""),
    }
    db = connect(tmp_path / "p.sqlite")
    db.execute(
        "INSERT INTO papers (id, dblp_key, type, title, norm_title, authors, year) "
        "VALUES (1, 'journals/pacmmod/XiangWXYZO25', 'article', 'NeurStore', 'n', '[]', 2025), "
        "(2, 'journals/tpami/Old11', 'article', 'Old', 'o', '[]', 2011)"
    )
    assert store_volumes(db, volumes) == 2
    p1 = row_to_paper(db.execute("SELECT * FROM papers WHERE id = 1").fetchone())
    p2 = row_to_paper(db.execute("SELECT * FROM papers WHERE id = 2").fetchone())
    assert (p1.volume, p1.number) == ("3", "6") and (p2.volume, p2.number) == (
        "33",
        None,
    )
