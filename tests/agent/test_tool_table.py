"""The agent's tools are defined once (`slot_agent.TOOLS`); what the model is told is
derived from that and must not change by accident: evaluation results and the
provider's cached prompt prefix depend on the exact text."""

import json
from pathlib import Path

from citescout.agent import slot_agent as sa

GOLD = json.loads(
    (Path(__file__).parent / "golden" / "slot_agent_tools.json").read_text()
)


def test_what_the_model_is_told_about_the_tools_is_unchanged():
    assert sa.tool_definitions() == GOLD["tool_definitions"]
    assert [d["function"]["name"] for d in sa.tool_definitions()] == GOLD["tool_order"]
    assert sa.SYSTEM == GOLD["SYSTEM"]
    assert sa.SYSTEM_TOOLS == GOLD["SYSTEM_TOOLS"]


def test_every_tool_is_one_value_and_everything_else_is_derived():
    names = [t.name for t in sa.TOOLS]
    assert len(names) == len(set(names)) == 12
    assert list(sa._ARGS) == names and set(sa._JSON_ORDER) == set(names)
    for t in sa.TOOLS:
        assert t.doc.strip() and t.json_doc.startswith(f"- {t.name} {{")
        assert t.json_doc.endswith("\n") and t.json_doc in sa.SYSTEM
        # only the two tools that end the loop have nothing to run
        assert (t.run is None) == (t.name in ("answer", "give_up")), t.name
    src = Path(sa.__file__).read_text()
    # no second table to keep in step, and no untyped argument access
    assert "_TOOL_DOCS" not in src and "_INDEX_TOOLS" not in src
    assert "type: ignore[attr-defined]" not in src
