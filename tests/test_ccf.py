import pytest

from citescout.ccf import ccf_lookup, load_table
from citescout.models import Paper

REQUIRED_A = {
    "conf/osdi": "OSDI",
    "conf/sosp": "SOSP",
    "conf/fast": "FAST",
    "conf/asplos": "ASPLOS",
    "conf/isca": "ISCA",
    "conf/micro": "MICRO",
    "conf/hpca": "HPCA",
    "conf/usenix": "USENIX ATC",
    "conf/eurosys": "EuroSys",
    "conf/ppopp": "PPoPP",
    "conf/sc": "SC",
    "conf/nsdi": "NSDI",
    "conf/sigcomm": "SIGCOMM",
    "journals/tocs": "TOCS",
    "journals/tos": "TOS",
    "journals/tc": "TC",
    "journals/tpds": "TPDS",
}


def test_required_rows_present():
    table = {v.dblp_prefix: v for v in load_table()}
    for prefix, abbr in REQUIRED_A.items():
        assert table[prefix].abbr == abbr
        assert table[prefix].tier == "A"


def test_lookup_by_dblp_prefix():
    v = ccf_lookup(Paper(title="x", dblp_key="conf/fast/LiW23"))
    assert v is not None
    assert (v.abbr, v.tier, v.kind) == ("FAST", "A", "conference")


def test_lookup_by_long_venue_string():
    p = Paper(
        title="x",
        venue="Proceedings of the 2023 USENIX Conference on File and Storage Technologies (FAST 23)",
    )
    v = ccf_lookup(p)
    assert v is not None and v.abbr == "FAST"


def test_lookup_journal():
    v = ccf_lookup(Paper(title="x", venue="ACM Transactions on Storage"))
    assert v is not None
    assert (v.abbr, v.kind) == ("TOS", "journal")


def test_lookup_by_abbr_exact():
    v = ccf_lookup(Paper(title="x", venue="OSDI"))
    assert v is not None and v.abbr == "OSDI"


def test_unknown_venue_none():
    assert ccf_lookup(Paper(title="x", venue="Some Workshop")) is None
    assert ccf_lookup(Paper(title="x")) is None


def test_no_false_word_match():
    v = ccf_lookup(Paper(title="x", venue="Breakfast Symposium"))
    assert v is None or v.abbr != "FAST"


@pytest.mark.parametrize(
    "venue",
    [
        "Proceedings of the Summer Conference on SC Problems",
        "Journal of TC and ATC Matters",
        "Workshop on Fast Storage",
    ],
)
def test_short_abbr_not_matched_in_plain_text(venue):
    assert ccf_lookup(Paper(title="x", venue=venue)) is None


def test_short_abbr_in_parentheses_matches():
    v = ccf_lookup(
        Paper(title="x", venue="Proc. of the International Conference for HPC (SC '23)")
    )
    assert v is not None and v.abbr == "SC"


def test_distinctive_uppercase_abbr_with_year():
    v = ccf_lookup(Paper(title="x", venue="OSDI 2020 Proceedings"))
    assert v is not None and v.abbr == "OSDI"


def test_ambiguous_abbr_uses_venue_kind():
    p = Paper(title="x", venue="ASE", venue_kind="journal")
    v = ccf_lookup(p)
    assert v is not None and v.kind == "journal"
    assert ccf_lookup(Paper(title="x", venue="ASE")) is None


@pytest.mark.parametrize(
    "venue,abbr",
    [
        # Reviewer's probe table: API venue strings that used to return None.
        ("Symposium on Operating Systems Principles", "SOSP"),
        ("ACM SIGOPS 29th Symposium on Operating Systems Principles", "SOSP"),
        ("USENIX Symposium on Operating Systems Design and Implementation", "OSDI"),
        ("Symposium on Networked Systems Design and Implementation", "NSDI"),
        (
            "Proceedings of the 50th Annual International Symposium on Computer Architecture",
            "ISCA",
        ),
        (
            "Architectural Support for Programming Languages and Operating Systems",
            "ASPLOS",
        ),
        # Still hit.
        (
            "Proceedings of the 2023 USENIX Conference on File and Storage Technologies (FAST 23)",
            "FAST",
        ),
        ("21st USENIX Conference on File and Storage Technologies", "FAST"),
        ("International Symposium on Computer Architecture", "ISCA"),
        ("ACM Transactions on Storage", "TOS"),
        ("IEEE Transactions on Parallel and Distributed Systems", "TPDS"),
        ("2023 USENIX Annual Technical Conference (USENIX ATC 23)", "USENIX ATC"),
        ("USENIX Annual Technical Conference", "USENIX ATC"),
        (
            "Proceedings of the Eighteenth European Conference on Computer Systems",
            "EuroSys",
        ),
        ("EuroSys", "EuroSys"),
        # Other aliases / normalization.
        (
            (
                "Proceedings of the 28th ACM International Conference on Architectural "
                "Support for Programming Languages and Operating Systems, Volume 2"
            ),
            "ASPLOS",
        ),
        ("Design, Automation and Test in Europe", "DATE"),
        ("Asia and South Pacific Design Automation Conference", "ASP-DAC"),
        ("Proceedings of the Workshop on Hot Topics in Operating Systems", "HotOS"),
        ("International Conference on Functional Programming", "ICFP"),
        ("Proceedings of the ACM on Programming Languages", "PACM PL"),
        # RTSS is CCF A in ccf_extra.csv, which the lookup reads since ruling R5
        ("IEEE Real-Time Systems Symposium", "RTSS"),
    ],
)
def test_ccf_probe_table(venue, abbr):
    v = ccf_lookup(Paper(title="x", venue=venue))
    assert v is not None and v.abbr == abbr, (venue, v)


@pytest.mark.parametrize(
    "venue",
    [
        "SIGCOMM '22 Workshop on Networking",
        "ICSE-SEIP",
        (
            "2023 IEEE/ACM 45th International Conference on Software Engineering: "
            "Software Engineering in Practice (ICSE-SEIP)"
        ),
        "Conference on Software Engineering Education and Training",
        "International Journal of Parallel Computing",
    ],
)
def test_ccf_rejects_workshops_tracks_and_lookalikes(venue):
    assert ccf_lookup(Paper(title="x", venue=venue)) is None


def test_aliases_never_change_rows():
    # Aliases are alternative names only: every row still has a unique prefix and
    # its alias list is parsed from the `|`-separated column.
    table = load_table()
    assert len({v.dblp_prefix for v in table}) == len(table)
    sosp = next(v for v in table if v.abbr == "SOSP")
    assert (sosp.tier, sosp.kind, sosp.dblp_prefix) == ("A", "conference", "conf/sosp")
    osdi = next(v for v in table if v.abbr == "OSDI")
    assert "Symposium on Operating Systems Design and Implementation" in osdi.aliases


# --- W2: PACM rows are build-only; ccf.csv + ccf_extra.csv; PACM index rows by venue --


@pytest.mark.parametrize(
    "venue, want",
    [
        ("FSE", ("FSE", "A", "conf/sigsoft")),
        ("CoNEXT", ("CoNEXT", "B", "conf/conext")),
        ("SIGMETRICS", ("SIGMETRICS", "B", "conf/sigmetrics")),
        (
            "Proceedings of the 2019 ACM SIGMETRICS Conference",
            ("SIGMETRICS", "B", "conf/sigmetrics"),
        ),
    ],
)
def test_abbreviated_venue_text_resolves_as_before_pacm(venue, want):
    v = ccf_lookup(Paper(title="x", venue=venue))
    assert v is not None and (v.abbr, v.tier, v.dblp_prefix) == want


def test_pacm_rows_not_in_lookup_table():
    prefixes = {v.dblp_prefix for v in load_table()}
    pacm = {
        "journals/pacmmod",
        "journals/pacmse",
        "journals/pomacs",
        "journals/pacmnet",
    }
    assert not prefixes & pacm


def _index_row(key, venue):
    return Paper(
        title="x",
        dblp_key=key,
        venue=venue,
        venue_kind="conference",
        year=2024,
        source="index",
    )


def test_pacmpl_row_ranks_and_labels_as_its_conference():
    from citescout.config import RankingWeights
    from citescout.models import Recommendation, ScoreBreakdown
    from citescout.pipeline.rank import score
    from citescout.render import _venue_line

    p = _index_row("journals/pacmpl/X24", "PLDI")
    v = ccf_lookup(p)
    assert v is not None and (v.abbr, v.tier, v.kind) == ("PLDI", "A", "conference")
    s = score(p, 0, 0, 0, RankingWeights(), 2024)
    pldi = score(_index_row("conf/pldi/X24", "PLDI"), 0, 0, 0, RankingWeights(), 2024)
    assert (s.ccf_tier, s.venue_kind) == (pldi.ccf_tier, pldi.venue_kind)
    assert s.ccf_tier > 0
    rec = Recommendation(
        paper=p,
        cite_key="k",
        bibtex="",
        verdict="supports",
        reason="",
        evidence="",
        depth="title",
        score=ScoreBreakdown(
            recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=0
        ),
    )
    assert _venue_line(rec) == "PLDI 2024, CCF-A"


@pytest.mark.parametrize(
    "key, venue, want",
    [
        ("journals/pacmmod/X24", "SIGMOD", ("SIGMOD", "A", "conference")),
        ("journals/pacmse/X24", "FSE", ("FSE", "A", "conference")),
        ("journals/pomacs/X24", "SIGMETRICS", ("SIGMETRICS", "B", "conference")),
        ("journals/pacmnet/X24", "CoNEXT", ("CoNEXT", "B", "conference")),
        ("journals/pacmpl/X24", "PACM PL", ("PACM PL", "C", "journal")),
        ("journals/pacmpl/X24", "ICFP", ("ICFP", "B", "conference")),
    ],
)
def test_pacm_prefix_rows_resolve_by_stored_venue(key, venue, want):
    v = ccf_lookup(_index_row(key, venue))
    assert v is not None and (v.abbr, v.tier, v.kind) == want


def test_conf_sigmod_row_is_sigmod_a():
    v = ccf_lookup(_index_row("conf/sigmod/X24", "SIGMOD"))
    assert v is not None and (v.abbr, v.tier, v.dblp_prefix) == (
        "SIGMOD",
        "A",
        "conf/sigmod",
    )


def test_shared_prefix_picks_row_by_stored_venue():
    # conf/ccs holds CCS (A) and AsiaCCS (C) in ccf_extra.csv
    asia = ccf_lookup(_index_row("conf/ccs/X24", "AsiaCCS"))
    ccs = ccf_lookup(_index_row("conf/ccs/Y24", "CCS"))
    assert (asia.abbr, asia.tier) == ("AsiaCCS", "C")
    assert (ccs.abbr, ccs.tier) == ("CCS", "A")
