from citescout.models import Paper
from citescout.pipeline.context import (
    ContextHit,
    ProjectContext,
    bib_key_for,
    build_project_context,
    resolve_in_context,
)
from citescout.slot_models import CiteSlot

SENT = "Caches such as ARC and Memcached are widely deployed."
ENTRIES = {
    "arc03": {
        "title": "ARC: A Self-Tuning, Low Overhead Replacement Cache",
        "author": "Megiddo, Nimrod and Modha, Dharmendra S.",
        "year": "2003",
        "doi": "",
    },
    "memcached": {
        "title": "A distributed memory object caching system",
        "author": "Fitzpatrick, Brad",
        "year": "2004",
        "doi": "",
    },
    "gfs": {
        "title": "The Google File System",
        "author": "Ghemawat, Sanjay",
        "year": "2003",
    },
    "gray96": {
        "title": "The dangers of replication and a solution",
        "author": "Gray, Jim and Helland, Pat and O'Neil, Patrick",
        "year": "1996",
    },
}


def slot(thing="", attaches_to="name", role="example", **kw):
    return CiteSlot(
        id="s1",
        anchor_text=thing or "x",
        span=(0, 1),
        attaches_to=attaches_to,
        role=role,
        thing=thing,
        form="single",
        **kw,
    )


def ctx(**kw):
    kw.setdefault("entries", ENTRIES)
    return ProjectContext(**kw)


def test_name_in_bib_title_reuses_key():
    hit = resolve_in_context(slot("ARC"), SENT, ctx())
    assert hit.status == "reuse_existing"
    assert hit.key == "arc03"
    assert hit.entry["year"] == "2003"


def test_name_cited_elsewhere_in_draft():
    c = ctx(
        cited_after={"memcached": ["memcached"]},
        entries={"memcached": ENTRIES["memcached"]},
    )
    assert resolve_in_context(slot("Memcached"), SENT, c).key == "memcached"
    c2 = ctx(
        entries={"mc07": ENTRIES["memcached"]}, cited_after={"memcached": ["mc07"]}
    )
    assert resolve_in_context(slot("Memcached"), SENT, c2).key == "mc07"


def test_authors_slot_matches_surnames_and_year():
    s = slot("Gray et al.", attaches_to="authors", role="credit")
    assert resolve_in_context(s, "Gray et al. (1996) showed it.", ctx()).key == "gray96"
    assert resolve_in_context(s, "Gray et al. (1999) showed it.", ctx()) is None


def test_ambiguous_bib_match_returns_none():
    e = dict(ENTRIES)
    e["arc2"] = {"title": "ARC: revisited", "author": "X", "year": "2010"}
    assert resolve_in_context(slot("ARC"), SENT, ctx(entries=e)) is None


def test_short_common_name_needs_word_boundary():
    assert resolve_in_context(slot("Go"), "We use Go.", ctx()) is None
    c = ctx(
        cited_after={"go": ["go14"]}, entries={"go14": {"title": "The Go language"}}
    )
    assert resolve_in_context(slot("Go"), "We use Go.", c).key == "go14"


def test_first_person_is_author_must_supply():
    # a described work with no thing: its anchor is what is checked (final review)
    s = _slot(
        "", anchor="our previous work", attaches_to="described_work", role="background"
    )
    hit = resolve_in_context(s, "In our previous work we showed X.", ctx())
    assert hit.status == "author_must_supply"


def test_use_role_without_name_is_author_must_supply():
    s = slot("", attaches_to="fact", role="use", own_artifact=True)
    hit = resolve_in_context(s, "We use an in-house simulator.", ctx())
    assert isinstance(hit, ContextHit)
    assert hit.status == "author_must_supply"


def test_use_role_with_name_continues():
    s = slot("DPDK", role="use")
    assert resolve_in_context(s, "We use DPDK.", ctx()) is None


def test_own_authors_match_is_not_must_supply():
    s = slot("Smith et al.", attaches_to="authors", role="use")
    c = ctx(own_authors=["smith"])
    assert (
        resolve_in_context(s, "Smith et al. built it, as in our earlier work.", c)
        is None
    )


def test_no_context_only_wording_rules_apply():
    s = slot("ARC")
    assert resolve_in_context(s, SENT, None) is None
    s2 = _slot("", anchor="We previously showed X", attaches_to="described_work",
               role="background")  # fmt: skip
    assert resolve_in_context(s2, "We previously showed X.", None).status == (
        "author_must_supply"
    )


def test_bib_key_for_matches_arxiv_and_conference_versions():
    e = {
        "a": {"title": "Other", "doi": "10.1/XYZ"},
        "b": {"title": "Attention Is All You Need"},
        "c": {"title": "Different name", "eprint": "1706.03762"},
    }
    c = ctx(entries=e)
    assert bib_key_for(Paper(title="zzz", doi="10.1/xyz"), c) == "a"
    assert bib_key_for(Paper(title="Attention is all you need!"), c) == "b"
    assert bib_key_for(Paper(title="Novel", arxiv_id="1706.03762"), c) == "c"
    assert bib_key_for(Paper(title="Nothing"), c) is None
    assert bib_key_for(Paper(title="Nothing"), None) is None


def test_build_project_context_reads_cited_after_and_authors():
    files = {
        "main.tex": (
            "\\documentclass{article}\n\\author{Alice Smith \\and Bob van Dyke}\n"
            "\\begin{document}\nWe build on Memcached~\\cite{memcached} and the Google "
            "File System \\citep[see][]{gfs,gfs2}.\n\\bibliography{refs}\n"
            "\\end{document}\n"
        ),
        "refs.bib": "@article{memcached,title={A distributed memory object caching "
        "system},author={Fitzpatrick, Brad},year={2004}}\n",
    }
    c = build_project_context(files)
    assert "memcached" in c.entries
    assert c.cited_after["memcached"] == ["memcached"]
    assert "google file system" not in c.cited_after  # multi-key cite teaches nothing
    assert c.own_authors == ["smith", "dyke"]
    assert build_project_context(files, own_authors=["X"]).own_authors == ["x"]
    assert build_project_context({"a.txt": ""}) == ProjectContext()


def _slot(thing="", anchor=None, **kw):
    s = slot(thing, **kw)
    return s.model_copy(
        update={"anchor_text": anchor if anchor is not None else s.anchor_text}
    )


def test_title_match_only_whole_title_head_or_key():
    e = dict(ENTRIES)
    e["cache2"] = {"title": "Cache Wars: a study", "author": "A"}
    e["hstore"] = {"title": "H-Store: a high-performance database", "author": "B"}
    e["raft14"] = {"title": "In search of an understandable consensus algorithm"}
    c = ctx(entries=e)
    for thing in ("Google", "Wars", "Store", "file system", "consensus"):
        assert resolve_in_context(slot(thing), SENT, c) is None, thing
    assert resolve_in_context(slot("H-Store"), SENT, c).key == "hstore"
    assert resolve_in_context(slot("Cache Wars"), SENT, c).key == "cache2"
    assert resolve_in_context(slot("The Google File System"), SENT, c).key == "gfs"
    assert resolve_in_context(slot("Raft"), SENT, c).key == "raft14"


def test_cited_after_full_name_only_and_single_key_only():
    from citescout.pipeline.context import _cited_after

    tex = (
        "\\begin{document}\nThe Google File System~\\cite{gfs} and Paxos "
        "\\cite{a,b}. Stores such as gRPC~\\cite{g} and etcd~\\cite{e}.\\end{document}"
    )
    ca = _cited_after(tex)
    assert ca == {"google file system": ["gfs"], "grpc": ["g"]}
    c = ctx(entries={"gfs": ENTRIES["gfs"]}, cited_after=ca)
    assert resolve_in_context(slot("file system"), SENT, c) is None
    assert resolve_in_context(slot("Google File System"), SENT, c).key == "gfs"


def test_cited_after_rejects_common_words_and_lowercase():
    from citescout.pipeline.context import _cited_after

    for text, want in [
        ("However~\\cite{x}", {}),
        ("It works. Figure~\\cite{f}", {}),
        ("Table~\\cite{f}", {}),
        ("Stores such as caching~\\cite{c}", {}),
        ("We use etcd~\\cite{e}", {}),
        ("Recently, Smith~\\cite{y}", {"smith": ["y"]}),
        ("We use Open vSwitch~\\cite{ovs}", {"open vswitch": ["ovs"]}),
        ("We use RocksDB~\\cite{r}", {"rocksdb": ["r"]}),
        ("Done. Using Memcached~\\cite{m}", {"memcached": ["m"]}),
    ]:
        assert _cited_after(text) == want, text


def test_cited_after_only_for_name_or_term_slots():
    c = ctx(entries={}, cited_after={"memcached": ["mc"]})
    assert resolve_in_context(slot("Memcached"), SENT, c).key == "mc"
    assert (
        resolve_in_context(slot("Memcached", attaches_to="term"), SENT, c).key == "mc"
    )
    cls = slot("Memcached", attaches_to="class", role="example")
    assert resolve_in_context(cls, SENT, c) is None


def test_own_authors_acm_and_ieee_forms():
    from citescout.pipeline.context import _own_authors

    acm = (
        "\\author{Alice Smith}\\affiliation{\\institution{MIT}}\\email{a@b.c}\n"
        "\\author{Bob van Dyke\\thanks{x}\\orcid{0000}}\\affiliation{X}\n"
    )
    assert _own_authors(acm) == ["smith", "dyke"]
    ieee = (
        "\\author{\\IEEEauthorblockN{Alice Smith\\footnote{f} \\and Carol Jones}"
        "\\IEEEauthorblockA{Dept of Things, University}}"
    )
    assert _own_authors(ieee) == ["smith", "jones"]
    plain = "\\author{Dan Lee\\inst{1} \\and Eve Wu\\inst{2}}"
    assert _own_authors(plain) == ["lee", "wu"]


def test_first_person_not_when_thing_names_external_work():
    sent = "We compare against Raft; in our earlier paper, we showed X."
    s = slot("Raft", attaches_to="described_work", role="compare")
    assert resolve_in_context(s, sent, ctx()) is None
    s0 = _slot("", anchor="our earlier paper", attaches_to="described_work",
               role="background")  # fmt: skip
    assert resolve_in_context(s0, sent, ctx()).status == "author_must_supply"
    for variant in (
        "In our prior works we did Y.",
        "As we showed in the past, Z.",
        "See our earlier studies.",
        "In previous work, we did W.",
    ):
        assert resolve_in_context(s0, variant, ctx()) is not None, variant
    assert resolve_in_context(s0, "Our results show that X.", ctx()) is None


def test_baseline_and_compare_without_name_is_author_must_supply():
    for role in ("baseline", "compare", "use"):
        s = _slot("", anchor="a simple baseline", attaches_to="fact", role=role,
                  own_artifact=True)  # fmt: skip
        hit = resolve_in_context(s, "We compare to a simple baseline.", ctx())
        assert hit.status == "author_must_supply", role


def test_empty_thing_with_named_anchor_continues():
    s = _slot("", anchor="DPDK", attaches_to="name", role="use")
    assert resolve_in_context(s, "We use DPDK.", ctx()) is None
    s = _slot("", anchor="Linux 5.4", attaches_to="name", role="use")
    assert resolve_in_context(s, "We use Linux 5.4.", ctx()) is None


def test_cited_after_sentence_initial_multi_token_names():
    from citescout.pipeline.context import _cited_after

    tex = (
        "Open vSwitch~\\cite{ovs} is a switch. Google File System~\\cite{gfs} "
        "stores data. However~\\cite{x} Figure~\\cite{f} Recently, Smith~\\cite{y} "
        "and gRPC~\\cite{g}. See Figure 3~\\cite{f3}."
    )
    ca = _cited_after(tex)
    assert ca == {
        "open vswitch": ["ovs"],
        "google file system": ["gfs"],
        "smith": ["y"],
        "grpc": ["g"],
    }
    entries = {"ovs": {"title": "x"}, "gfs": ENTRIES["gfs"], "g": {"title": "y"}}
    c = ctx(entries=entries, cited_after=ca)
    for thing in ("file system", "vSwitch", "Google"):
        assert resolve_in_context(slot(thing), SENT, c) is None, thing
    for thing, key in (
        ("Open vSwitch", "ovs"),
        ("Google File System", "gfs"),
        ("gRPC", "g"),
    ):
        assert resolve_in_context(slot(thing), SENT, c).key == key


def test_class_anchor_with_role_compare_is_not_author_must_supply():
    sent = "Our contexts are comparable to current long-context datasets."
    s = _slot("", anchor="current long-context datasets", attaches_to="class",
              role="compare")  # fmt: skip
    assert not s.own_artifact
    assert resolve_in_context(s, sent, ctx()) is None
    own = s.model_copy(update={"own_artifact": True})
    hit = resolve_in_context(own, sent, ctx())
    assert hit is not None and hit.status == "author_must_supply"


def test_own_artifact_with_a_name_token_is_not_author_must_supply():
    s = _slot("", anchor="CacheLib", attaches_to="class", role="use", own_artifact=True)
    assert resolve_in_context(s, "We use CacheLib.", ctx()) is None


def test_own_artifact_does_not_change_the_first_person_rule():
    s = _slot("", anchor="our previous work", attaches_to="described_work",
              role="background")  # fmt: skip
    assert s.own_artifact is False
    hit = resolve_in_context(s, "In our previous work we showed X.", ctx())
    assert hit is not None and hit.status == "author_must_supply"
