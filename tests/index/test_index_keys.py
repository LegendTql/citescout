def test_openalex_key_comes_from_the_config_keys_table(tmp_path, monkeypatch):
    from citescout.index.cli import _require_key

    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    cfg = tmp_path / "config.toml"
    cfg.write_text('[keys]\nOPENALEX_API_KEY = "from-file"\n')
    assert _require_key("OPENALEX_API_KEY", cfg) == "from-file"
    monkeypatch.delenv("OPENALEX_API_KEY")
