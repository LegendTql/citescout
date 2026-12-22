from citescout.models import Paper


def test_paper_key_prefers_doi():
    assert Paper(title="X", doi="10.1/abc", arxiv_id="2301.00001").key == "doi:10.1/abc"


def test_paper_key_falls_back_to_title():
    assert Paper(title="  The FAST  File-System ").key == "title:the fast file system"


def test_doi_is_normalized():
    assert Paper(title="x", doi="https://doi.org/10.1145/ABC").doi == "10.1145/abc"


def test_found_by_serialized_sorted():
    import json

    p = Paper(title="t", found_by={"semantic_scholar", "arxiv", "openalex"})
    assert p.model_dump(mode="json")["found_by"] == [
        "arxiv",
        "openalex",
        "semantic_scholar",
    ]
    assert json.loads(p.model_dump_json())["found_by"][0] == "arxiv"
    assert isinstance(p.model_dump()["found_by"], set)


def test_claim_analysis_confidence_bounds():
    import pytest
    from pydantic import ValidationError

    from citescout.models import ClaimAnalysis

    with pytest.raises(ValidationError):
        ClaimAnalysis(
            kind="topic",
            confidence=1.5,
            aspects=["a"],
            queries=["q"],
            hypothetical_abstract="",
        )
