"""`eval cite-score` (`score_written`): where a written citation stands, which written
works are the authors' (other versions, pages, records without an index id), what
"linked" is tested against, and which extras stand at the paper's own content."""

import sqlite3

from citescout.evaluation.whole_paper import (
    Gold,
    GoldBracket,
    GoldSite,
    GoldWork,
    own_content,
    prepare,
    score_written,
)

MAIN = r"""\documentclass{article}
\begin{document}
\section{Introduction}
While prior works~\cite{zipllm} show that delta compression is effective, real hubs are more complex than controlled experiments.
Compressors such as Zstandard~\cite{zstd} and Brotli~\cite{brotli} exploit local redundancy.
Recent works have shown that it beats direct compression~\cite{zipllm}.
\end{document}
"""
BIB = r"""@inproceedings{zipllm, title={ZipLLM: Efficient LLM Storage}, author={Wang, Zirui and Su, Tingfeng}, year={2026}, doi={10.5555/zipllm}}
@techreport{zstd, title={Zstandard Compression and the application/zstd Media Type}, author={Collet, Yann and Kucherawy, Murray}, year={2018}}
@article{brotli, title={Brotli: A General-Purpose Data Compressor}, author={Alakuijala, Jyrki}, year={2018}, journal={arXiv preprint arXiv:1801.01234}}
"""
S1, S2, S3 = (
    (
        "While prior works show that delta compression is effective, real hubs are "
        "more complex than controlled experiments."
    ),
    "Compressors such as Zstandard and Brotli exploit local redundancy.",
    "Recent works have shown that it beats direct compression.",
)


def _ins(line, sentence, key, anchor, *, node=None, url="", title="T", reason="likely"):
    return {
        "file": "main.tex",
        "line": line,
        "sentence": sentence,
        "anchor": anchor,
        "key": key,
        "title": title,
        "reason": reason,
        "node": node,
        "url": url,
    }


def _paper(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "main.tex").write_text(MAIN)
    (src / "refs.bib").write_text(BIB)
    gold = prepare(src, tmp_path / "test")
    for k, node in (("zipllm", "p:1"), ("zstd", "x:W2"), ("brotli", "p:3")):
        gold.works[k].node = node
    return gold


def test_the_ground_truth_records_where_each_bracket_of_the_authors_stands(tmp_path):
    gold = _paper(tmp_path)
    assert [s.sentence for s in gold.sites] == [S1, S2, S3]
    assert gold.sites[0].brackets == [
        GoldBracket(at=3, before="While prior works", keys=["zipllm"])
    ]
    assert [(b.at, b.keys) for b in gold.sites[1].brackets] == [
        (4, ["zstd"]),
        (6, ["brotli"]),
    ]
    assert (
        gold.sites[1].brackets[1].before == "Compressors such as Zstandard and Brotli"
    )
    assert gold.sites[2].brackets[0].at == 9  # at the end: it covers the sentence
    assert gold.sites[0].top == "introduction"
    # what identifies a work besides its index id, for matching versions and records
    z = gold.works["zipllm"]
    assert (z.doi, z.authors, z.year) == ("10.5555/zipllm", ["wang", "su"], 2026)
    assert gold.works["brotli"].arxiv == "1801.01234"


def test_author_counts_only_at_the_authors_bracket(tmp_path):
    gold = _paper(tmp_path)
    inserted = [
        # the authors' work, but on the second clause (they cite it at "prior works")
        _ins(
            4,
            S1,
            "zipllm",
            "real hubs are more complex than controlled experiments",
            node="p:1",
        ),
        # on another name: Zstandard's paper put after "Brotli"
        _ins(5, S2, "zstd", "Brotli", node="x:W2"),
        _ins(5, S2, "brotli", "Brotli", node="p:3"),
        # their bracket ends the sentence and covers it: "Recent works" is the place
        _ins(6, S3, "zipllm", "Recent works", node="p:1"),
    ]
    written = {
        "main.tex": MAIN.replace("prior works~\\cite{zipllm}", "prior works")
        .replace("experiments.", "experiments~\\cite{zipllm}.")
        .replace("Zstandard~\\cite{zstd}", "Zstandard")
        .replace("Brotli~\\cite{brotli}", "Brotli~\\cite{zstd,brotli}")
        .replace("Recent works", "Recent works~\\cite{zipllm}")
        .replace("compression~\\cite{zipllm}.", "compression.")
    }
    for files in (written, None):  # from the written files, else from the anchors
        s = score_written(gold, {"inserted": inserted}, None, files)
        assert s["total"]["author"] == 2, files
        assert s["total"]["author_other_place"] == 2
        kinds = [(c["key"], c["kind"]) for c in s["citations"]]
        assert kinds == [
            ("zipllm", "author_other_place"),
            ("zstd", "author_other_place"),
            ("brotli", "author"),
            ("zipllm", "author"),
        ]
        # the authors' works written at their sentence, anywhere in it or at the place
        assert s["works_written_at_their_sentence"] == 3
        assert s["works_written_at_their_bracket"] == 2


def test_a_bracket_of_theirs_covers_its_clause_back_to_a_colon():
    from citescout.evaluation.whole_paper import at_their_bracket, clause_breaks

    sent = (
        "A line of work keeps indexes fresh rather than rebuilding them: SPFresh "
        "splits partitions in place, and Quake re-partitions them."
    )
    brackets = [
        GoldBracket(at=12, keys=["spfresh"]),
        GoldBracket(at=18, keys=["quake"]),
    ]
    breaks = clause_breaks(sent)
    assert breaks == [11]
    # on the lead-in, before the colon: not where they cite SPFresh
    assert not at_their_bracket(11, brackets, {"spfresh"}, breaks)
    assert at_their_bracket(11, brackets, {"spfresh"})  # (no colon on record)
    assert at_their_bracket(12, brackets, {"spfresh"}, breaks)
    assert not at_their_bracket(11, brackets, {"quake"}, breaks)
    # one word after their bracket (the slack), but not on another of theirs
    assert at_their_bracket(13, brackets, {"spfresh"}, breaks)
    assert not at_their_bracket(18, brackets, {"spfresh"}, breaks)


def _match_gold():
    def site(line, sentence, keys):
        return GoldSite(
            file="a.tex", line=line, section="", sentence=sentence, keys=keys
        )

    return Gold(
        sites=[
            site(1, "Entropy coders such as Huffman coding are old.", ["huffman"]),
            site(3, "We store tensors in the safetensors format.", ["safetensors"]),
            site(5, "OpenZL compresses structured data.", ["openzl"]),
            site(7, "Primal-dual methods approximate facility location.", ["jain"]),
            site(9, "Objects are kept in Amazon S3.", ["s3"]),
            site(11, "We use LLaMA as the base model.", ["llama"]),
            site(13, "Zstandard is a fast compressor.", ["zstd"]),
        ],
        works={
            "huffman": GoldWork(
                key="huffman",
                title="A method for the construction of minimum-redundancy codes",
                node="x:W2060108852",
            ),
            "safetensors": GoldWork(
                key="safetensors",
                title="Safetensors Documentation",
                url="https://huggingface.co/docs/safetensors/en/index",
            ),
            "openzl": GoldWork(
                key="openzl",
                title="OpenZL: A Graph-Based Model for Compression",
                node="p:3045728",
                arxiv="2510.03203",
                authors=["collet", "terrell", "handte"],
                year=2025,
            ),
            "jain": GoldWork(
                key="jain",
                title="Approximation algorithms for metric facility location and "
                "$k$-Median problems using the primal-dual schema and Lagrangian "
                "relaxation",
                node="p:1854467",
                authors=["jain", "vazirani"],
                year=2001,
            ),
            "s3": GoldWork(
                key="s3", title="Amazon S3", url="https://aws.amazon.com/s3/"
            ),
            "llama": GoldWork(
                key="llama",
                title="LLaMA: Open and Efficient Foundation Language Models",
                node="p:7",
                authors=["touvron", "lavril", "izacard"],
                year=2023,
            ),
            "zstd": GoldWork(
                key="zstd",
                title="Zstandard Compression and the application/zstd Media Type",
                doi="10.17487/rfc8478",
            ),
        },
    )


def test_the_authors_works_are_matched_by_title_doi_arxiv_page_and_version():
    gold = _match_gold()
    bib = r"""@misc{openzl26, title={OpenZL: Using Graphs to Compress Smaller and Faster}, author={Yann Collet and Nick Terrell and W. Felix Handte}, year={2026}}
@inproceedings{jain99, title={Primal-Dual Approximation Algorithms for Metric Facility Location and k-Median Problems}, author={Kamal Jain and Vijay V. Vazirani}, year={1999}}
@misc{llama2, title={Llama 2: Open Foundation and Fine-Tuned Chat Models}, author={Hugo Touvron and Louis Martin and Kevin Stone}, year={2023}}
@techreport{rfc, title={Zstandard Compression and the {application/zstd} Media Type}, author={Collet, Yann}, year={2018}, doi={10.17487/RFC8478}}
"""
    S = {s.line: s.sentence for s in gold.sites}

    def ins(line, key, anchor, **kw):
        return {**_ins(line, S[line], key, anchor, **kw), "file": "a.tex"}

    inserted = [
        # a record without an index id, the same title
        ins(
            1,
            "huffman1952",
            "Huffman coding",
            title="A Method for the Construction of Minimum-Redundancy Codes",
        ),
        # the same page under another address (a language segment)
        ins(
            3,
            "stpage",
            "safetensors",
            reason="tool page",
            url="https://huggingface.co/docs/safetensors/index",
        ),
        # the published version of their arXiv paper: same authors, same name
        ins(
            5,
            "openzl26",
            "OpenZL",
            node="p:1408196",
            title="OpenZL: Using Graphs to Compress Smaller and Faster",
        ),
        # the conference version of their journal paper
        ins(
            7,
            "jain99",
            "Primal-dual methods",
            node="p:1592536",
            title="Primal-Dual Approximation Algorithms for Metric Facility Location "
            "and k-Median Problems",
        ),
        # another page of the same host is not their page
        ins(
            9,
            "awsdata",
            "Amazon S3",
            reason="tool page",
            url="https://aws.amazon.com/publicdatasets/",
        ),
        # the same first author and a similar title, but another work
        ins(
            11,
            "llama2",
            "LLaMA",
            node="p:8",
            title="Llama 2: Open Foundation and Fine-Tuned Chat Models",
        ),
        # the same DOI
        ins(13, "rfc", "Zstandard", title="Zstandard (RFC 8478)"),
    ]
    s = score_written(gold, {"inserted": inserted}, None, {"refs.bib": bib})
    kinds = {c["key"]: (c["kind"], c["match"]) for c in s["citations"]}
    assert kinds == {
        "huffman1952": ("author", "title"),
        "stpage": ("author", "page"),
        "openzl26": ("author", "version"),
        "jain99": ("author", "version"),
        "awsdata": ("other", ""),
        "llama2": ("other", ""),
        "rfc": ("author", "doi"),
    }
    assert s["total"]["unknown"] == 0
    assert s["works_written_at_their_sentence"] == 5
    # web pages: the host alone is not "nearly right"
    assert s["pages"] == {"same_page": 1, "other_page": 1, "no_page_cited_there": 0}


def test_same_page_needs_the_path_not_only_the_host():
    from citescout.evaluation.whole_paper import same_page

    assert same_page(
        "https://huggingface.co/docs/safetensors/en/index",
        "https://huggingface.co/docs/safetensors/index",
    )
    assert not same_page(
        "https://aws.amazon.com/s3/", "https://aws.amazon.com/s3-glacier"
    )
    assert not same_page(
        "https://huggingface.co/docs/safetensors/en/index",
        "https://huggingface.co/docs",
    )
    # the same page moved by a folder; a reference string's tail on the address
    assert same_page(
        "https://www.netapp.com/data-management/ontap-data-management-software/",
        "https://www.netapp.com/ontap-data-management-software/",
    )
    assert same_page(
        "https://www.postgresql.org/", "https://www.postgresql.org/.Accessed"
    )
    assert not same_page(
        "https://github.com/git-lfs/git-lfs", "https://github.com/someone/git-lfs"
    )
    # a project page above a deep link of theirs
    assert same_page(
        "https://github.com/facebook/zstd/blob/dev/README.md",
        "https://github.com/facebook/zstd",
    )


def _refs_db():
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE refs (citing INTEGER, cited_paper INTEGER, cited_openalex TEXT)"
    )
    db.execute(
        "CREATE TABLE papers (id INTEGER PRIMARY KEY, title TEXT, doi TEXT, "
        "arxiv_id TEXT, authors TEXT, year INTEGER, pub_date TEXT)"
    )
    db.execute(
        "CREATE TABLE external_works (openalex_id TEXT, title TEXT, doi TEXT, year INTEGER)"
    )
    db.execute("INSERT INTO refs VALUES (9, 1, NULL)")  # p:9 cites p:1
    db.execute("INSERT INTO refs VALUES (8, 2, NULL)")  # p:8 cites p:2
    return db


def test_extras_are_not_link_tested_against_the_whole_reference_list():
    """An extra used to be "linked" when it cited any of the paper's works; with 80
    works that is almost every paper on the topic (6 wrong ones in a review)."""
    gold = Gold(
        sites=[
            GoldSite(file="a.tex", line=1, section="", sentence="Raft is a consensus protocol.", keys=["raft"]),
            GoldSite(file="a.tex", line=3, section="", sentence="Paxos came first.", keys=["paxos"]),
        ],
        works={
            "raft": GoldWork(key="raft", node="p:1"),
            "paxos": GoldWork(key="paxos", node="p:2"),
        },
    )  # fmt: skip
    inserted = [
        _ins(
            7, "Our system replicates its log with a leader.", "k9", "log", node="p:9"
        ),
        _ins(9, "Our recovery is quick.", "raft", "recovery", node="p:1"),
        # at an authors' sentence the test stays: p:8 cites Paxos, cited there
        _ins(3, "Paxos came first.", "k8", "Paxos", node="p:8"),
    ]
    for i in inserted:
        i["file"] = "a.tex"
    s = score_written(gold, {"inserted": inserted}, _refs_db())
    got = [(c["key"], c["kind"], c["extra_author"]) for c in s["citations"]]
    assert got == [
        ("k9", "extra", False),
        ("raft", "extra", True),
        ("k8", "linked", False),
    ]
    assert not any("linked" in e for e in s["examples"] if e.startswith("extra"))
    assert s["extra_split"]["authors_work"] == 1


def test_own_content_sentences_are_told_by_rules():
    intro, ev, bg = "introduction", "evaluation", "background and related work"
    assert (
        own_content("This section reviews existing storage reduction techniques.", bg)
        == "roadmap"
    )
    assert (
        own_content("The rest of this paper is organized as follows.", intro)
        == "roadmap"
    )
    assert (
        own_content(
            "However, it exposes three limitations of existing approaches:", intro
        )
        == "list_intro"
    )
    assert (
        own_content("This is, to our knowledge, the first work that shows it.", intro)
        == "contribution"
    )
    assert (
        own_content(
            "We design a regression model.",
            intro,
            "This paper makes the following contributions:",
        )
        == "contribution"
    )
    assert (
        own_content(
            "TensorDex achieves the highest reduction ratio (70.5%), 1.5x faster than ZipLLM.",
            ev,
        )
        == "results"
    )
    # sentences the authors do cite stay out
    assert (
        own_content("We evaluate TensorDex on the model trace used in ZipLLM.", ev)
        == ""
    )
    assert own_content("We randomly sample 25.8% of models in the trace.", ev) == ""
    assert (
        own_content(
            "Full fine-tunes dominate storage (99.1%) rather than adapters.", ev
        )
        == ""
    )
    assert (
        own_content("ZipNN improves compressibility by reordering float bytes.", bg)
        == ""
    )
    assert own_content("We design a regression model.", intro) == ""  # fmt: skip


def test_extras_at_the_papers_own_content_are_counted_apart(tmp_path):
    gold = Gold(sites=[], works={"raft": GoldWork(key="raft", node="p:1")})
    tex = (
        "\\documentclass{article}\n\\begin{document}\n\\section{Background}\n"
        "This section reviews consensus protocols~\\cite{raft}.\n"
        "Leaders order the log~\\cite{other}.\n\\end{document}\n"
    )
    inserted = [
        _ins(4, "This section reviews consensus protocols.", "raft", "consensus protocols", node="p:1"),
        _ins(5, "Leaders order the log.", "other", "log", node="p:5"),
    ]  # fmt: skip
    s = score_written(gold, {"inserted": inserted}, None, {"main.tex": tex})
    assert s["total"]["extra"] == 2
    assert s["extra_split"] == {
        "authors_work": 1,
        "own_content": 1,
        "roadmap": 1,
        "list_intro": 0,
        "contribution": 0,
        "results": 0,
    }
    assert [c["own"] for c in s["citations"]] == ["roadmap", ""]


def test_recall_counts_each_sentence_work_pair_and_by_sentence_size(tmp_path):
    gold = _paper(tmp_path)  # S1: zipllm; S2: zstd, brotli; S3: zipllm
    inserted = [
        _ins(4, S1, "zipllm", "prior works", node="p:1"),
        _ins(5, S2, "brotli", "Brotli", node="p:3"),
    ]
    s = score_written(gold, {"inserted": inserted}, None)
    assert s["pairs"] == 4 and s["pairs_written_at_their_sentence"] == 2
    # zipllm counts once as a work, but its second sentence is a pair not written
    assert s["works_written_at_their_sentence"] == 2
    assert s["pairs_by_size"] == {
        "1": {"sentences": 2, "pairs": 2, "written": 1},
        "2-4": {"sentences": 1, "pairs": 2, "written": 1},
        "5+": {"sentences": 0, "pairs": 0, "written": 0},
    }
    assert s["stages"] is None  # no spots given (runs before spots.json)


def _cand(index_id, key, verdict="supports", title="T"):
    return {
        "key": key, "index_id": index_id, "doi": "", "arxiv": "", "title": title,
        "authors": [], "year": None, "verdict": verdict, "origin": None,
        "property_confirmed": None,
    }  # fmt: skip


def _spot(cands, auto=(), reason="claim"):
    return {
        "reason": reason, "attaches_to": "claim", "anchor": "a", "status": "found",
        "route": ["search"], "auto_keys": list(auto), "candidates": cands, "pages": [],
    }  # fmt: skip


def test_the_stage_where_each_pair_was_lost_comes_from_the_runs_spots(tmp_path):
    gold = _paper(tmp_path)
    spots = [
        # S1: zipllm found, supporting and chosen, but not written
        {"file": "main.tex", "line": 4, "sentence": S1,
         "spots": [_spot([_cand(1, "zip")], auto=["zip"])]},
        # S2: brotli found but not rated supporting; zstd found nowhere
        {"file": "main.tex", "line": 5, "sentence": S2,
         "spots": [_spot([_cand(3, "bro", verdict="no"), _cand(9, "x")])]},
        # S3: a spot, zipllm only found for S1
        {"file": "main.tex", "line": 6, "sentence": S3,
         "spots": [_spot([_cand(8, "y")])]},
    ]  # fmt: skip
    s = score_written(gold, {"inserted": []}, None, spots=spots)
    c = s["stages"]["counts"]
    assert (c["chosen_not_written"], c["not_supporting"], c["not_found"]) == (1, 1, 1)
    assert c["found_elsewhere"] == 1 and c["written"] == 0 and sum(c.values()) == 4
    assert {(x["key"], x["stage"]) for x in s["stages"]["lost"]} == {
        ("zipllm", "chosen_not_written"),
        ("brotli", "not_supporting"),
        ("zstd", "not_found"),
        ("zipllm", "found_elsewhere"),
    }
    # supporting but not chosen; written; no spot at the sentence
    spots[0]["spots"][0]["auto_keys"] = []
    del spots[2]
    inserted = [_ins(5, S2, "brotli", "Brotli", node="p:3")]
    c = score_written(gold, {"inserted": inserted}, None, spots=spots)["stages"][
        "counts"
    ]
    assert (c["supporting_not_chosen"], c["written"], c["no_spot"]) == (1, 1, 1)


def test_the_ground_truth_finds_an_index_paper_by_its_arxiv_id(tmp_path):
    # the authors' entry carries another version's title; its arXiv id is indexed
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE papers (id INTEGER, arxiv_id TEXT)")
    db.execute("INSERT INTO papers VALUES (7, '1801.01234')")
    from citescout.evaluation.whole_paper import _arxiv_node

    assert _arxiv_node(db, "1801.01234") == "p:7"
    assert _arxiv_node(db, "2001.00001") is None
    assert _arxiv_node(None, "1801.01234") is None
    assert _arxiv_node(db, "") is None
