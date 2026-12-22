"""`/v1/scan` in slots mode without a local index."""

from starlette.testclient import TestClient
from test_scan_slots import NAMED, deps_for, project
from test_server import AUTH, BASE, TOKEN, upload

from citescout.api.server import create_app
from citescout.config import Settings


def test_server_scan_slots_without_index_is_503():
    app = create_app(deps_for(None, None), Settings(), TOKEN)
    with TestClient(app, base_url=BASE) as c:
        info = upload(c, project(NAMED))
        r = c.post(
            "/v1/scan",
            json={"project_id": info.project_id, "mode": "slots"},
            headers=AUTH,
        )
    assert r.status_code == 503 and r.json()["error"]["code"] == "no_index"
