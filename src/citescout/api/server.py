"""`citescout serve`: the local HTTP API the editor extensions call.

Loopback only, bearer token on every endpoint but `GET /v1/health`, no CORS headers,
`Origin` limited to browser/editor extensions and `Host` to 127.0.0.1/localhost on
our port (DNS rebinding). Find and scan run as jobs (`JobStore`); verify, search,
projects and feedback answer directly. Needs the `serve` extra (starlette, uvicorn).
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import errno
import hashlib
import hmac
import logging
import re
import socket
import sys
from collections.abc import Awaitable, Callable
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from citescout import scan as scan_mod
from citescout.api import projects as projects_mod
from citescout.api.auth import token_ok
from citescout.api.feedback import record
from citescout.api.jobs import JobQueueFull, JobStore, Reporter
from citescout.api.projects import ProjectError, ProjectStore, guess_main
from citescout.api.schema import (
    CancelResult,
    Feedback,
    FindRequest,
    Health,
    JobRef,
    ProjectFiles,
    ScanRequest,
    SearchRequest,
    VerifyRequest,
)
from citescout.api.service import (
    NoIndexError,
    require_index,
    resolve_mode,
    run_find,
    run_scan,
    run_search,
    run_verify,
)
from citescout.api.sessions import apply_feedback
from citescout.config import Settings
from citescout.pipeline.run import Deps

log = logging.getLogger(__name__)
M = TypeVar("M", bound=BaseModel)

DEFAULT_PORT = 47321
HOST = "127.0.0.1"
MAX_BODY_BYTES = projects_mod.MAX_ZIP_BYTES
ALLOWED_ORIGINS = (
    "chrome-extension://",
    "moz-extension://",
    "vscode-file://",
    "vscode-webview://",
)
OPEN_PATHS = frozenset({"/v1/health"})
ZIP_TYPES = frozenset({"application/zip", "application/x-zip-compressed"})
NONCE_RE = re.compile(r"[0-9a-f]{32,128}")


def health_proof(token: str, port: int, nonce: str) -> str:
    """HMAC-SHA256(token, "citescout-health-v1:<port>:<nonce>"), hex. Clients check it
    before sending the token: only the user's own server can compute it. The port is
    in the message so a squatter cannot relay the nonce to the real server on
    another port and replay its answer."""
    msg = f"citescout-health-v1:{port}:{nonce}".encode()
    return hmac.new(token.encode(), msg, hashlib.sha256).hexdigest()


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class PortInUseError(RuntimeError):
    pass


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}}, status_code=status
    )


def _json(model: BaseModel, status: int = 200) -> JSONResponse:
    return JSONResponse(model.model_dump(mode="json"), status_code=status)


class _Guard:
    """Host, Origin and token checks in front of every route (pure ASGI)."""

    def __init__(self, app: ASGIApp, *, token: str, port: int) -> None:
        self.app = app
        self.token = token
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope["headers"]
        }
        denied = self._check(scope["path"], headers)
        if denied is not None:
            await denied(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _check(self, path: str, headers: dict[str, str]) -> Response | None:
        if headers.get("host", "").lower() not in self.hosts:
            return error_response(403, "forbidden_host", "unexpected Host header")
        origin = headers.get("origin")
        if origin is not None and not origin.startswith(ALLOWED_ORIGINS):
            return error_response(
                403, "forbidden_origin", "web origins may not call this server"
            )
        if path not in OPEN_PATHS and not token_ok(
            headers.get("authorization"), self.token
        ):
            return error_response(401, "unauthorized", "missing or wrong bearer token")
        return None


async def _read_body(request: Request, limit: int) -> bytes:
    """The body, read only until it is longer than `limit` (then: too large)."""
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        chunks.append(chunk)
        size += len(chunk)
        if size > limit:
            break
    return b"".join(chunks)


def _validation_message(e: ValidationError) -> str:
    parts = []
    for err in e.errors(include_input=False, include_url=False)[:3]:
        loc = ".".join(str(p) for p in err["loc"])
        parts.append(f"{loc}: {err['msg']}" if loc else err["msg"])
    return "; ".join(parts) or "invalid request"


async def _parse(request: Request, model: type[M]) -> M:
    body = await _read_body(request, MAX_BODY_BYTES)
    if len(body) > MAX_BODY_BYTES:
        raise ApiError(400, "bad_request", "request body is too large")
    try:
        return model.model_validate_json(body)
    except ValidationError as e:
        raise ApiError(400, "bad_request", _validation_message(e)) from None


def _first_line(e: BaseException) -> str:
    return ((str(e).splitlines() or [""])[0])[:500] or type(e).__name__


Handler = Callable[[Request], Awaitable[Response]]


def _endpoint(fn: Handler) -> Handler:
    """Turns failures into `{"error": {code, message}}`; unknown exceptions report
    their class name only (their text may carry URLs with keys)."""

    async def wrapped(request: Request) -> Response:
        try:
            return await fn(request)
        except ApiError as e:
            return error_response(e.status, e.code, e.message)
        except JobQueueFull as e:
            return error_response(429, "busy", _first_line(e))
        except ProjectError as e:
            return error_response(400, e.code, _first_line(e))
        except ValueError as e:
            return error_response(400, "bad_request", _first_line(e))
        except Exception as e:  # noqa: BLE001 - the server keeps running
            log.warning(
                "%s %s failed: %s", request.method, request.url.path, type(e).__name__
            )
            return error_response(500, "internal", type(e).__name__)

    return wrapped


def _call_deps(deps: Deps) -> Deps:
    """The shared deps with a paid-claims budget of their own for one job
    (as `mcp_server._call_deps`): `max_paid_claims` caps each job."""
    return dataclasses.replace(deps, paid_claims=0)


def _project_entries(files: dict[str, str], main: str | None) -> dict[str, dict]:
    """The project's bibliography for `existing_bib_key` (ruling R1)."""
    tex = sorted(n for n in files if n.lower().endswith(".tex"))
    main = main or guess_main(files) or (tex[0] if tex else None)
    return scan_mod.bib_entries(files, main) if main else {}


def _usd(tokens: int, settings: Settings) -> float:
    """Priced like `scan.estimate_text`: an 85/15 input/output split."""
    e = settings.eval
    share = scan_mod.INPUT_SHARE
    rate = share * e.price_per_mtok_in + (1 - share) * e.price_per_mtok_out
    return round(tokens * rate / 1_000_000, 6)


def _version() -> str:
    try:
        return _pkg_version("citescout")
    except PackageNotFoundError:
        return "0.0.0"


def create_app(
    deps: Deps,
    settings: Settings,
    token: str,
    *,
    port: int = DEFAULT_PORT,
    jobs: JobStore | None = None,
    projects: ProjectStore | None = None,
) -> Starlette:
    jobs = jobs if jobs is not None else JobStore()
    projects = projects if projects is not None else ProjectStore()
    version = _version()

    def project(project_id: str) -> tuple[dict[str, str], str | None]:
        found = projects.get(project_id)
        if found is None:
            raise ApiError(404, "unknown_project", "no such project (expired?)")
        return found

    async def health(request: Request) -> Response:
        nonce = request.query_params.get("nonce")
        if nonce is not None and not NONCE_RE.fullmatch(nonce):
            raise ApiError(
                400, "bad_request", "nonce must be 32-128 lowercase hex digits"
            )
        return _json(
            Health(
                ok=True,
                version=version,
                index_ready=deps.index is not None,
                per_claim_usd=_usd(
                    scan_mod.TOKENS_PER_CLAIM["pipeline"]
                    + (
                        scan_mod.AGENT_TOKENS_PER_CLAIM
                        if settings.slots.escalate
                        else 0
                    ),
                    settings,
                ),
                per_audit_usd=_usd(scan_mod.TOKENS_PER_AUDIT, settings),
                proof=health_proof(token, port, nonce) if nonce is not None else None,
            )
        )

    async def create_project(request: Request) -> Response:
        ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype in ZIP_TYPES:
            data = await _read_body(request, MAX_BODY_BYTES)
            if len(data) > MAX_BODY_BYTES:
                raise ProjectError("zip_too_large", "project zip is larger than 50 MB")
            files = await asyncio.to_thread(projects_mod.files_from_zip, data)
            main = request.query_params.get("main") or None
        else:
            body = await _parse(request, ProjectFiles)
            files, main = body.files, body.main
        return _json(projects.add(files, main))

    async def find(request: Request) -> Response:
        req = await _parse(request, FindRequest)
        proj = project(req.project_id) if req.project_id is not None else None
        mode = resolve_mode(req.mode, deps.index is not None)
        if mode == "slots" and deps.index is None:
            try:
                require_index(deps, settings)
            except NoIndexError as e:
                raise ApiError(503, "no_index", str(e)) from None

        async def work(progress: Reporter):
            entries = None
            if proj is not None and mode != "slots":
                entries = await asyncio.to_thread(_project_entries, *proj)
            progress("find", 0, 1)
            res = await run_find(
                req,
                _call_deps(deps),
                settings,
                entries=entries,
                project_files=proj,
                memory=projects.memory(req.project_id) if proj is not None else None,
                on_partial=progress.partial,
            )
            progress("find", 1, 1)
            return res

        return _json(JobRef(job_id=jobs.submit("find", work)), 202)

    async def scan(request: Request) -> Response:
        req = await _parse(request, ScanRequest)
        files, main = project(req.project_id)
        if req.only is not None:
            try:
                scan_mod.resolve_only(files, req.only)
            except ValueError as e:
                raise ApiError(400, "bad_request", str(e)) from None
        if req.mode == "slots" and deps.index is None:
            try:
                require_index(deps, settings)
            except NoIndexError as e:
                raise ApiError(503, "no_index", str(e)) from None

        async def work(progress: Reporter):
            return await run_scan(
                files,
                main,
                req,
                _call_deps(deps),
                settings,
                on_progress=progress,
                memory=projects.memory(req.project_id),
            )

        return _json(JobRef(job_id=jobs.submit("scan", work)), 202)

    async def get_job(request: Request) -> Response:
        status = jobs.get(request.path_params["job_id"])
        if status is None:
            raise ApiError(404, "unknown_job", "no such job (expired?)")
        return _json(status)

    async def cancel_job(request: Request) -> Response:
        return _json(CancelResult(cancelled=jobs.cancel(request.path_params["job_id"])))

    async def verify(request: Request) -> Response:
        req = await _parse(request, VerifyRequest)
        return _json(await run_verify(req, deps, settings))

    async def search(request: Request) -> Response:
        req = await _parse(request, SearchRequest)
        if deps.index is None:
            raise ApiError(
                503, "no_index", "no local index configured (see `citescout index`)"
            )
        return _json(await run_search(req, deps, settings))

    async def feedback(request: Request) -> Response:
        fb = await _parse(request, Feedback)
        await asyncio.to_thread(record, fb)
        # Insert / Reject become decisions of the paper's session (on the event loop:
        # the live session object is shared with running requests)
        apply_feedback(fb)
        return Response(status_code=204)

    async def http_error(request: Request, exc: Exception) -> Response:
        assert isinstance(exc, HTTPException)
        code = {404: "not_found", 405: "method_not_allowed"}.get(
            exc.status_code, "http_error"
        )
        return error_response(exc.status_code, code, str(exc.detail))

    routes = [
        Route("/v1/health", _endpoint(health), methods=["GET"]),
        Route("/v1/projects", _endpoint(create_project), methods=["POST"]),
        Route("/v1/find", _endpoint(find), methods=["POST"]),
        Route("/v1/scan", _endpoint(scan), methods=["POST"]),
        Route("/v1/jobs/{job_id}", _endpoint(get_job), methods=["GET"]),
        Route("/v1/jobs/{job_id}", _endpoint(cancel_job), methods=["DELETE"]),
        Route("/v1/verify", _endpoint(verify), methods=["POST"]),
        Route("/v1/search", _endpoint(search), methods=["POST"]),
        Route("/v1/feedback", _endpoint(feedback), methods=["POST"]),
    ]
    return Starlette(
        routes=routes,
        middleware=[Middleware(_Guard, token=token, port=port)],
        exception_handlers={HTTPException: http_error},
    )


# winsock's SO_EXCLUSIVEADDRUSE (not defined by Python on other platforms)
_SO_EXCLUSIVEADDRUSE = getattr(socket, "SO_EXCLUSIVEADDRUSE", -5)


def _bind_option(platform: str) -> int:
    """The socket option for a port nobody else can share. On Windows SO_REUSEADDR
    would let a second process bind the same port (port squatting), so it uses
    SO_EXCLUSIVEADDRUSE; elsewhere SO_REUSEADDR only allows a restart while old
    connections are in TIME_WAIT."""
    return _SO_EXCLUSIVEADDRUSE if platform == "win32" else socket.SO_REUSEADDR


def bind_socket(port: int) -> socket.socket:
    """A socket bound to 127.0.0.1:`port`; `PortInUseError` if another process has it."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, _bind_option(sys.platform), 1)
    try:
        sock.bind((HOST, port))
    except OSError as e:
        sock.close()
        if e.errno == errno.EADDRINUSE:
            raise PortInUseError(
                f"port {port} is in use (is another 'citescout serve' running?)"
            ) from None
        raise
    return sock


def serve(settings: Settings, token: str, port: int = DEFAULT_PORT) -> None:
    """Run the server until interrupted; the deps are built once and closed on
    shutdown (as `mcp_server.serve`)."""
    import uvicorn

    from citescout.pipeline.run import build_deps

    sock = bind_socket(port)
    try:
        deps = build_deps(settings)
    except BaseException:
        sock.close()
        raise
    app = create_app(deps, settings, token, port=port)
    config = uvicorn.Config(
        app,
        host=HOST,
        port=port,
        lifespan="off",
        access_log=False,
        server_header=False,
        proxy_headers=False,
    )
    server = uvicorn.Server(config)

    async def main() -> None:
        try:
            await server.serve(sockets=[sock])
        finally:
            with contextlib.suppress(Exception):  # shutting down anyway
                await deps.aclose()

    print(f"citescout serve: listening on http://{HOST}:{port}", file=sys.stderr)
    try:
        asyncio.run(main())
    finally:
        sock.close()
