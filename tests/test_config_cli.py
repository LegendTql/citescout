import os
import stat
from pathlib import Path

import pytest

from citescout.config import Settings, export_keys, load_settings
from citescout.config_cli import install, report

EXAMPLE = Path(__file__).parent.parent / "env" / "config.example.toml"


def test_init_copies_the_example_and_keeps_an_existing_file(tmp_path):
    dest = tmp_path / "env" / "config.toml"
    assert install(dest, example=EXAMPLE)[0].startswith("wrote")
    assert stat.S_IMODE(os.stat(dest).st_mode) == 0o600
    assert "[keys]" in dest.read_text()
    dest.write_text("k = 7\n")
    assert install(dest, example=EXAMPLE)[0].startswith("kept")
    assert dest.read_text() == "k = 7\n"
    install(dest, force=True, example=EXAMPLE)
    assert "[reranker]" in dest.read_text()
    with pytest.raises(FileNotFoundError):
        install(dest, example=tmp_path / "missing.toml")


def test_keys_table_goes_to_the_environment_not_the_settings(tmp_path, monkeypatch):
    for k in ("CS_T_A", "CS_T_B", "CS_T_C"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CS_T_B", "from-shell")
    cfg = tmp_path / "config.toml"
    cfg.write_text(
        '[keys]\nCS_T_A = "alpha"\nCS_T_B = "from-file"\nCS_T_C = ""\n'
        '[index]\npath = "../data/papers.sqlite"\n'
    )
    s = load_settings(cfg)
    assert os.environ["CS_T_A"] == "alpha"
    assert os.environ["CS_T_B"] == "from-shell"  # the environment wins
    assert "CS_T_C" not in os.environ  # empty values are skipped
    assert "alpha" not in s.model_dump_json()
    assert s.index.path == (tmp_path / ".." / "data/papers.sqlite").resolve()
    monkeypatch.delenv("CS_T_A")


def test_bad_keys_table_is_rejected():
    with pytest.raises(ValueError):
        export_keys(["not", "a", "table"])
    with pytest.raises(ValueError):
        export_keys({"bad name": "x"})
    with pytest.raises(ValueError):
        export_keys({"N": 3})


def test_the_example_with_its_keys_table_is_a_valid_configuration():
    s = load_settings(EXAMPLE)
    assert s.fast_llm.api_key_env == "DEEPSEEK_API_KEY"


def test_check_reports_key_variables_but_never_their_values(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-secret-value")
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    text = "\n".join(report(Settings(), online=False))
    assert "DEEPSEEK_API_KEY set" in text and "sk-secret-value" not in text
    assert "OPENALEX_API_KEY MISSING" in text
    assert "reranker" in text and "CPU fallback" in text
