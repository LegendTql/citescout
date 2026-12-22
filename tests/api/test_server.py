import io
import json
import time
import zipfile

import pytest
from starlette.testclient import TestClient
from test_mcp_server import make_deps
from test_scan import BIB, TEX

from citescout.api import server as server_mod
from citescout.api.jobs import JobStore
from citescout.api.schema import (
    FindResult,
    Health,
    JobStatus,
    ProjectInfo,
    ScanResult,
    SearchResult,
    VerifyResult,
)
from citescout.api.server import create_app
from citescout.config import Settings

BASE = "http://127.0.0.1:47321"
TOKEN = "test-token-123"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
SENTENCE = "Page replacement caching policies matter."

PROJECT_TEX = r"""\documentclass{article}
\begin{document}
Garbage collection latency matters a lot for interactive services.
\bibliography{refs}
\end{document}
"""
PROJECT_BIB = """@inproceedings{gcl, title = {garbage collection latency}, year = {2020}}
@inproceedings{prc, title = {page replacement caching}, year = {2020}}
"""
BIB_KEYS = {"garbage collection latency": "gcl", "page replacement caching": "prc"}


@pytest.fixture
def deps(tiny_index):
    return make_deps(tiny_index)


def make_client(deps, settings=None, **kw):
    app = create_app(deps, settings or Settings(), TOKEN, **kw)
    return TestClient(app, base_url=BASE)


@pytest.fixture
def client(deps):
    with make_client(deps) as c:
        yield c


def wait_job(client, job_id, timeout=5.0) -> JobStatus:
    end = time.monotonic() + timeout
    while True:
        r = client.get(f"/v1/jobs/{job_id}", headers=AUTH)
        assert r.status_code == 200
        st = JobStatus.model_validate(r.json())
        if st.status not in ("queued", "running"):
            return st
        assert time.monotonic() < end, f"job still {st.status}"
        time.sleep(0.01)


def upload(client, files, main=None) -> ProjectInfo:
    r = client.post("/v1/projects", json={"files": files, "main": main}, headers=AUTH)
    assert r.status_code == 200, r.text
    return ProjectInfo.model_validate(r.json())


# --- hardening ---------------------------------------------------------------


def test_health_no_token_needed(client):
    r = client.get("/v1/health")
    assert r.status_code == 200 and r.json()["schema_version"] == "1"
    h = Health.model_validate(r.json())
    assert h.ok and h.index_ready and h.version
    assert h.per_claim_usd > 0 and h.per_audit_usd > 0
    assert h.per_claim_usd > h.per_audit_usd


def test_health_prices_follow_settings(deps):
    s = Settings()
    s.eval.price_per_mtok_in = 1.0
    s.eval.price_per_mtok_out = 1.0
    with make_client(deps, s) as c:
        h = c.get("/v1/health").json()
    # first route plus the expected agent share (escalation is on by default)
    assert h["per_claim_usd"] == pytest.approx((25_000 + 3_200) / 1e6)
    assert h["per_audit_usd"] == pytest.approx(1_500 / 1e6)
    off = Settings(slots=s.slots.model_copy(update={"escalate": False}))
    off.eval.price_per_mtok_in = off.eval.price_per_mtok_out = 1.0
    with make_client(deps, off) as c:
        assert c.get("/v1/health").json()["per_claim_usd"] == pytest.approx(
            25_000 / 1e6
        )


def test_health_index_not_ready():
    with make_client(make_deps(None)) as c:
        assert c.get("/v1/health").json()["index_ready"] is False


def test_requires_token(client):
    assert client.post("/v1/search", json={"query": "x"}).status_code == 401
    r = client.post(
        "/v1/search", json={"query": "x"}, headers={"Authorization": "Bearer nope"}
    )
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
    assert client.get("/v1/jobs/x").status_code == 401


def test_rejects_web_origin(client):
    r = client.get("/v1/health", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden_origin"
    r = client.post(
        "/v1/search",
        json={"query": "x"},
        headers={**AUTH, "Origin": "http://127.0.0.1:47321"},
    )
    assert r.status_code == 403


@pytest.mark.parametrize(
    "origin",
    ["chrome-extension://abc", "moz-extension://abc", "vscode-webview://x", "vscode-file://vscode-app"],
)  # fmt: skip
def test_allows_extension_origin(client, origin):
    assert client.get("/v1/health", headers={"Origin": origin}).status_code == 200


def test_rejects_bad_host(deps):
    app = create_app(deps, Settings(), TOKEN)
    r = TestClient(app, base_url="http://evil.example:47321").get("/v1/health")
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden_host"
    wrong_port = TestClient(app, base_url="http://127.0.0.1:9999")
    assert wrong_port.get("/v1/health").status_code == 403
    ok = TestClient(app, base_url="http://localhost:47321")
    assert ok.get("/v1/health").status_code == 200


def test_no_cors_headers(client):
    r = client.get("/v1/health", headers={"Origin": "chrome-extension://abc"})
    assert not any(h.startswith("access-control-") for h in r.headers)
    r = client.options("/v1/find", headers={"Origin": "chrome-extension://abc"})
    assert "access-control-allow-origin" not in r.headers


def test_unknown_route_is_json_error(client):
    r = client.get("/v1/nope", headers=AUTH)
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_bad_json_is_400(client):
    r = client.post("/v1/find", content=b"{not json", headers=AUTH)
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"
    r = client.post("/v1/find", json={"sentence": ""}, headers=AUTH)
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"
    r = client.post("/v1/find", json={"sentence": "x", "k": 99}, headers=AUTH)
    assert r.status_code == 400


# --- find / scan jobs --------------------------------------------------------


def test_find_job_lifecycle(client, deps):
    r = client.post("/v1/find", json={"sentence": SENTENCE, "k": 2}, headers=AUTH)
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    st = wait_job(client, job_id)
    assert st.status == "done" and st.kind == "find" and st.error is None
    res = FindResult.model_validate(st.result.model_dump())
    assert res.sentence == SENTENCE and res.slots
    assert res.slots[0].candidates
    assert all(c.existing_bib_key is None for c in res.slots[0].candidates)
    assert deps.paid_claims == 0  # every job gets a budget of its own


def test_find_with_project_sets_existing_bib_key(client):
    info = upload(client, {"main.tex": PROJECT_TEX, "refs.bib": PROJECT_BIB})
    r = client.post(
        "/v1/find",
        json={"sentence": SENTENCE, "project_id": info.project_id},
        headers=AUTH,
    )
    assert r.status_code == 202
    st = wait_job(client, r.json()["job_id"])
    assert st.status == "done", st.error
    cands = [c for s in st.result.slots for c in s.candidates]
    known = [c for c in cands if c.title in BIB_KEYS]
    assert known
    for c in known:
        assert c.existing_bib_key == BIB_KEYS[c.title]


def test_find_with_project_without_main_uses_first_tex(client):
    tex = PROJECT_TEX.replace(r"\documentclass{article}", "")
    info = upload(client, {"b.tex": tex, "a.tex": tex, "refs.bib": PROJECT_BIB})
    assert info.main is None
    r = client.post(
        "/v1/find",
        json={
            "sentence": SENTENCE,
            "project_id": info.project_id,
            "mode": "pipeline",
        },
        headers=AUTH,
    )
    st = wait_job(client, r.json()["job_id"])
    cands = [c for s in st.result.slots for c in s.candidates if c.title in BIB_KEYS]
    assert cands and all(c.existing_bib_key for c in cands)


def test_unknown_project_404(client):
    r = client.post(
        "/v1/find", json={"sentence": SENTENCE, "project_id": "nope"}, headers=AUTH
    )
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_project"
    r = client.post("/v1/scan", json={"project_id": "nope"}, headers=AUTH)
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_project"


def test_scan_job_done(client, deps):
    info = upload(client, {"main.tex": TEX, "refs.bib": BIB})
    r = client.post(
        "/v1/scan", json={"project_id": info.project_id, "max_claims": 3}, headers=AUTH
    )
    assert r.status_code == 202
    st = wait_job(client, r.json()["job_id"])
    assert st.status == "done" and st.kind == "scan", st.error
    assert isinstance(st.result, ScanResult)
    assert any(i.kind == "cite_not_found" for i in st.result.issues)
    assert st.progress is not None and st.progress.stage == "scan"
    assert deps.paid_claims == 0


def test_scan_only_unknown_file_is_400_listing_tex(client):
    info = upload(client, {"main.tex": TEX, "refs.bib": BIB})
    r = client.post(
        "/v1/scan", json={"project_id": info.project_id, "only": "x.tex"}, headers=AUTH
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"
    assert "main.tex" in r.json()["error"]["message"]


def test_scan_only_job_done(client):
    info = upload(client, {"main.tex": TEX, "refs.bib": BIB})
    r = client.post(
        "/v1/scan",
        json={"project_id": info.project_id, "only": "main.tex", "max_claims": 0},
        headers=AUTH,
    )
    assert r.status_code == 202
    st = wait_job(client, r.json()["job_id"])
    assert st.status == "done", st.error


def test_scan_job_over_cap_fails_with_code(deps, monkeypatch):
    with make_client(deps, Settings(max_paid_claims=1)) as c:
        info = upload(c, {"main.tex": TEX, "refs.bib": BIB})
        r = c.post(
            "/v1/scan",
            json={"project_id": info.project_id, "max_claims": 5},
            headers=AUTH,
        )
        st = wait_job(c, r.json()["job_id"])
    assert st.status == "failed" and st.error.code == "over_cap"
    assert "max_paid_claims" in st.error.message


def test_unknown_job_404(client):
    r = client.get("/v1/jobs/nope", headers=AUTH)
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_job"
    r = client.delete("/v1/jobs/nope", headers=AUTH)
    assert r.status_code == 200 and r.json() == {"cancelled": False}


def test_cancel_over_http(deps):
    jobs = JobStore(limits={"find": 1, "scan": 1})
    gate = {}

    async def blocked(progress):
        import asyncio

        gate["ev"] = asyncio.Event()
        await gate["ev"].wait()

    with make_client(deps, jobs=jobs) as c:
        jobs_first = c.portal.call(lambda: _submit(jobs, blocked))
        r = c.post("/v1/find", json={"sentence": SENTENCE}, headers=AUTH)
        second = r.json()["job_id"]
        assert c.get(f"/v1/jobs/{second}", headers=AUTH).json()["status"] == "queued"
        r = c.delete(f"/v1/jobs/{second}", headers=AUTH)
        assert r.json() == {"cancelled": True}
        assert c.get(f"/v1/jobs/{second}", headers=AUTH).json()["status"] == "cancelled"
        assert c.delete(f"/v1/jobs/{jobs_first}", headers=AUTH).json() == {
            "cancelled": True
        }


async def _submit(jobs, work):
    return jobs.submit("find", work)


# --- projects ----------------------------------------------------------------


def make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_zip_upload(client):
    body = make_zip(
        {"proj/main.tex": TEX, "proj/refs.bib": BIB, "proj/fig.png": b"\x89PNG"}
    )
    r = client.post(
        "/v1/projects",
        content=body,
        headers={**AUTH, "Content-Type": "application/zip"},
    )
    assert r.status_code == 200, r.text
    info = ProjectInfo.model_validate(r.json())
    assert info.main == "main.tex" and info.bib_files == ["refs.bib"]


def test_zip_upload_main_query(client):
    body = make_zip({"a.tex": TEX, "b.tex": TEX})
    r = client.post(
        "/v1/projects?main=b.tex",
        content=body,
        headers={**AUTH, "Content-Type": "application/zip"},
    )
    assert r.json()["main"] == "b.tex"


def test_project_errors_are_400_with_code(client):
    r = client.post(
        "/v1/projects",
        content=b"not a zip",
        headers={**AUTH, "Content-Type": "application/zip"},
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_zip"
    r = client.post("/v1/projects", json={"files": {"refs.bib": BIB}}, headers=AUTH)
    assert r.status_code == 400 and r.json()["error"]["code"] == "no_tex"
    r = client.post("/v1/projects", json={"files": "nope"}, headers=AUTH)
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"


def test_zip_too_large(client, monkeypatch):
    from citescout.api import projects

    monkeypatch.setattr(projects, "MAX_ZIP_BYTES", 100)
    monkeypatch.setattr(server_mod, "MAX_BODY_BYTES", 100)
    r = client.post(
        "/v1/projects",
        content=b"x" * 500,
        headers={**AUTH, "Content-Type": "application/zip"},
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "zip_too_large"


# --- sync endpoints ----------------------------------------------------------


def test_verify(client):
    r = client.post(
        "/v1/verify", json={"title": "page replacement caching"}, headers=AUTH
    )
    assert r.status_code == 200
    v = VerifyResult.model_validate(r.json())
    assert v.status == "exists" and v.bibtex.startswith("@")
    r = client.post("/v1/verify", json={}, headers=AUTH)
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"


def test_search(client):
    r = client.post(
        "/v1/search", json={"query": "page replacement caching", "k": 3}, headers=AUTH
    )
    assert r.status_code == 200
    s = SearchResult.model_validate(r.json())
    assert s.hits and s.query == "page replacement caching"


def test_search_without_index():
    with make_client(make_deps(None)) as c:
        r = c.post("/v1/search", json={"query": "x"}, headers=AUTH)
    assert r.status_code == 503 and r.json()["error"]["code"] == "no_index"


def test_sync_unknown_error_hides_message(client, monkeypatch):
    async def boom(*a, **kw):
        raise RuntimeError("https://x?api_key=SECRET")

    monkeypatch.setattr(server_mod, "run_search", boom)
    r = client.post("/v1/search", json={"query": "x"}, headers=AUTH)
    assert r.status_code == 500
    assert r.json() == {"error": {"code": "internal", "message": "RuntimeError"}}


def test_feedback_204_and_written(client, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    fb = {
        "request_id": "r1",
        "slot_id": "s1",
        "candidate_key": "k1",
        "action": "accept",
        "client": "vscode",
    }
    r = client.post("/v1/feedback", json=fb, headers=AUTH)
    assert r.status_code == 204 and r.content == b""
    path = tmp_path / "citescout" / "feedback.jsonl"
    (line,) = path.read_text().splitlines()
    assert json.loads(line)["candidate_key"] == "k1"
    assert path.stat().st_mode & 0o777 == 0o600
    r = client.post("/v1/feedback", json={**fb, "action": "nope"}, headers=AUTH)
    assert r.status_code == 400


# --- CLI ---------------------------------------------------------------------


def test_serve_show_token(monkeypatch, tmp_path):
    from typer.testing import CliRunner

    from citescout import cli

    monkeypatch.setenv("HOME", str(tmp_path))
    r = CliRunner().invoke(cli.app, ["serve", "--show-token"])
    assert r.exit_code == 0, r.output
    path = tmp_path / ".config" / "citescout" / "serve_token"
    assert r.output.strip() == path.read_text().strip()
    assert path.stat().st_mode & 0o777 == 0o600
    again = CliRunner().invoke(cli.app, ["serve", "--show-token"])
    assert again.output == r.output


def test_serve_busy_port(monkeypatch, tmp_path):
    import socket

    from typer.testing import CliRunner

    from citescout import cli

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    built = []
    monkeypatch.setattr(
        "citescout.pipeline.run.build_deps", lambda s: built.append(s) or None
    )
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        r = CliRunner().invoke(cli.app, ["serve", "--port", str(port)])
    assert r.exit_code == 1
    assert f"port {port} is in use (is another 'citescout serve' running?)" in r.output
    assert not built  # fails before building any client
    token = (tmp_path / ".config" / "citescout" / "serve_token").read_text().strip()
    assert token not in r.output


def test_schema_has_server_models():
    from citescout.api.schema import json_schema

    d = json_schema()["$defs"]
    for name in ["JobStatus", "Progress", "ErrorInfo", "ErrorResponse", "JobRef", "CancelResult", "Health"]:  # fmt: skip
        assert name in d
    assert {"progress", "result", "error"} <= set(d["JobStatus"]["required"])
    assert "schema_version" in d["Health"]["required"]


# --- final-review fixes ------------------------------------------------------


def _proof(nonce: str, port: int = 47321, token: str = TOKEN) -> str:
    import hashlib
    import hmac

    msg = f"citescout-health-v1:{port}:{nonce}".encode()
    return hmac.new(token.encode(), msg, hashlib.sha256).hexdigest()


def test_health_nonce_proves_token_knowledge(client):
    nonce = "ab" * 32
    r = client.get(f"/v1/health?nonce={nonce}")
    assert r.status_code == 200
    h = Health.model_validate(r.json())
    assert h.proof == _proof(nonce)
    assert TOKEN not in r.text
    # without a nonce health still works, with no proof
    assert client.get("/v1/health").json()["proof"] is None


def test_health_proof_is_bound_to_the_port(deps):
    nonce = "0f" * 16
    with make_client(deps, port=47400) as c:
        r = c.get(f"/v1/health?nonce={nonce}", headers={"host": "127.0.0.1:47400"})
    assert r.json()["proof"] == _proof(nonce, port=47400)
    assert r.json()["proof"] != _proof(nonce, port=47321)


@pytest.mark.parametrize("nonce", ["", "xyz" * 8, "ab" * 7, "ab" * 65, "AB" * 16])
def test_health_bad_nonce_400(client, nonce):
    r = client.get("/v1/health", params={"nonce": nonce})
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"


def test_queue_full_is_429_busy(deps):
    jobs = JobStore(limits={"find": 1, "scan": 1}, max_queued={"find": 1, "scan": 1})

    async def blocked(progress):
        import asyncio

        await asyncio.Event().wait()

    with make_client(deps, jobs=jobs) as c:
        first = c.portal.call(lambda: _submit(jobs, blocked))
        r = c.post("/v1/find", json={"sentence": SENTENCE}, headers=AUTH)
        assert r.status_code == 202
        queued = r.json()["job_id"]
        r = c.post("/v1/find", json={"sentence": SENTENCE}, headers=AUTH)
        assert r.status_code == 429
        assert r.json()["error"]["code"] == "busy"
        assert "find" in r.json()["error"]["message"]
        # cancelling the queued one frees its place
        c.delete(f"/v1/jobs/{queued}", headers=AUTH)
        r = c.post("/v1/find", json={"sentence": SENTENCE}, headers=AUTH)
        assert r.status_code == 202
        c.delete(f"/v1/jobs/{r.json()['job_id']}", headers=AUTH)
        c.delete(f"/v1/jobs/{first}", headers=AUTH)


@pytest.mark.parametrize(
    "over",
    [
        {"reason": "x" * 2001},
        {"request_id": "r" * 201},
        {"slot_id": "s" * 201},
        {"candidate_key": "k" * 201},
        {"ts": "t" * 65},
    ],
)
def test_feedback_field_limits(client, tmp_path, monkeypatch, over):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    fb = {
        "request_id": "r1",
        "slot_id": "s1",
        "candidate_key": "k1",
        "action": "reject",
        "client": "vscode",
        "reason": "y" * 2000,
    }
    assert client.post("/v1/feedback", json=fb, headers=AUTH).status_code == 204
    r = client.post("/v1/feedback", json={**fb, **over}, headers=AUTH)
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"


def test_exclusive_bind_option_per_platform():
    import socket

    assert server_mod._bind_option("linux") == socket.SO_REUSEADDR
    assert server_mod._bind_option("darwin") == socket.SO_REUSEADDR
    assert server_mod._bind_option("win32") == getattr(
        socket, "SO_EXCLUSIVEADDRUSE", -5
    )


def test_scan_only_file_of_second_paper_returns_its_issues(client):
    def paper(inc):
        return (
            "\\documentclass{article}\n\\begin{document}\n"
            f"{inc}\n\\bibliography{{refs}}\n\\end{{document}}\n"
        )

    info = upload(
        client,
        {
            "A/main.tex": paper("\\input{sections/intro}"),
            "A/sections/intro.tex": "Nothing to see in this first paper at all.\n",
            "A/refs.bib": BIB,
            "B/main.tex": paper("\\input{sections/intro}"),
            "B/sections/intro.tex": "We also cite a missing entry in this long sentence \\cite{ghost}.\n",
            "B/refs.bib": BIB,
        },
        main="A/main.tex",
    )
    r = client.post(
        "/v1/scan",
        json={
            "project_id": info.project_id,
            "only": "B/sections/intro.tex",
            "max_claims": 0,
        },
        headers=AUTH,
    )
    assert r.status_code == 202
    st = wait_job(client, r.json()["job_id"])
    assert st.status == "done", st.error
    kinds = [(i.kind, i.file) for i in st.result.issues]
    assert ("cite_not_found", "B/sections/intro.tex") in kinds
