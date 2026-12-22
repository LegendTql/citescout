from citescout.api.schema import Cost, FindResult, json_schema


def test_json_schema_has_all_models():
    s = json_schema()
    for name in [
        "FindResult",
        "Slot",
        "Candidate",
        "PaperRef",
        "Evidence",
        "FindRequest",
    ]:
        assert name in s["$defs"]


def test_find_result_round_trips():
    r = FindResult(
        sentence="x",
        slots=[],
        cite_command="",
        cost=Cost(tokens=0, seconds=0.0),
        degraded=[],
    )
    assert r.schema_version == "1" and len(r.request_id) == 32
    assert FindResult.model_validate_json(r.model_dump_json()) == r


def test_result_models_require_defaulted_fields():
    d = json_schema()["$defs"]
    assert {"schema_version", "request_id", "degraded"} <= set(
        d["FindResult"]["required"]
    )
    assert "candidates" in d["Slot"]["required"]
    assert "authors" in d["PaperRef"]["required"]


def test_request_models_keep_defaults_optional():
    req = json_schema()["$defs"]["FindRequest"]["required"]
    assert req == ["sentence"]
