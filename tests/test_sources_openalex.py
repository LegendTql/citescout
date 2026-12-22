def test_openalex_requests_carry_the_api_key_when_one_is_set(monkeypatch):
    from citescout.sources.openalex import OpenAlexSource

    class Http:
        contact_email = "me@example.org"

    src = OpenAlexSource(Http())
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    assert src._params(search="x") == {"search": "x", "mailto": "me@example.org"}
    monkeypatch.setenv("OPENALEX_API_KEY", "k-123")
    assert src._params(search="x")["api_key"] == "k-123"
