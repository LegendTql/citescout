import json
from pathlib import Path

from citescout.api.schema import json_schema


def test_committed_schema_is_current():
    path = Path(__file__).resolve().parents[2] / "extensions/shared/schema.json"
    assert json.loads(path.read_text()) == json_schema()
