import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response

from .config import get_settings
from .db import get_engine
from .deps import SAFE_METHODS, client_ip
from .ratelimit import limiter
from .routers import (
    admin,
    auth,
    checks,
    colleges,
    invitations,
    issuer,
    merchants,
    public,
    verifier,
    wallet,
)
from .zk import ZKError, get_zk

log = logging.getLogger("proofpass")

MAX_JSON_BYTES = 1024 * 1024
# Per-route request ceilings for multipart uploads (declared Content-Length check).
UPLOAD_LIMITS = {
    "/api/colleges/register": 30 * 1024 * 1024,  # 5 documents x 5 MB plus form fields
    "/api/issuer/credentials/bulk": 512 * 1024,  # CSV, capped again while being read
}

CSP = (
    "default-src 'self'; "
    # snarkjs compiles WebAssembly and runs it in blob: workers
    "script-src 'self' 'wasm-unsafe-eval' blob:; "
    "worker-src 'self' blob:; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self' data: blob:; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)


def check_schema_is_current() -> str | None:
    """Returns a human-readable problem if the database is behind the migrations."""
    migrations = get_settings().migrations_dir
    if not migrations.is_dir():
        return None
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        from sqlalchemy import text

        config = Config()
        config.set_main_option("script_location", str(migrations))
        head = ScriptDirectory.from_config(config).get_current_head()
        with get_engine().connect() as conn:
            current = conn.execute(text("select version_num from alembic_version")).scalar()
    except Exception as exc:  # database down, no alembic_version table, ...
        return f"could not read the database schema version ({type(exc).__name__}: {exc})"
    if current != head:
        return (
            f"database schema is at revision {current}, code expects {head} - run: "
            "cd backend && python -m alembic -c ../database/alembic.ini upgrade head"
        )
    return None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    problem = check_schema_is_current()
    if problem:
        log.error("DATABASE NOT READY: %s", problem)
    try:
        get_zk().ping()
    except ZKError as exc:
        log.error("ZK worker is not available: %s", exc)
    yield
    get_zk().close()


def create_app() -> FastAPI:
    settings = get_settings()
    limiter.enabled = settings.rate_limit_enabled
    docs = None if settings.is_production else "/api/docs"
    app = FastAPI(
        title="ProofPass API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=docs,
        redoc_url=None,
        openapi_url=None if settings.is_production else "/api/openapi.json",
    )

    @app.middleware("http")
    async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        path = request.url.path
        retry_after = limiter.check(client_ip(request), request.method, path)
        if retry_after is not None:
            response: Response = JSONResponse(
                {"detail": "Too many requests - please slow down"},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
        elif _too_large(request):
            response = JSONResponse({"detail": "Request body too large"}, status_code=413)
        elif not _origin_allowed(request):
            response = JSONResponse({"detail": "Cross-origin request blocked"}, status_code=403)
        else:
            response = await call_next(request)

        headers = response.headers
        headers["X-Content-Type-Options"] = "nosniff"
        headers["X-Frame-Options"] = "DENY"
        headers["Referrer-Policy"] = "no-referrer"
        headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        headers["Cross-Origin-Opener-Policy"] = "same-origin"
        if not path.startswith("/api/docs") and "content-security-policy" not in headers:
            headers["Content-Security-Policy"] = CSP
        if path.startswith("/api/"):
            headers["Cache-Control"] = "no-store"
        if settings.is_production:
            headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    def _too_large(request: Request) -> bool:
        """Cheap early rejection; uploads are also size-checked while being read."""
        declared = request.headers.get("content-length", "")
        limit = UPLOAD_LIMITS.get(request.url.path, MAX_JSON_BYTES)
        return declared.isdigit() and int(declared) > limit

    def _origin_allowed(request: Request) -> bool:
        """State-changing API calls from a browser must come from our own origin."""
        if request.method in SAFE_METHODS or not request.url.path.startswith("/api/"):
            return True
        origin = request.headers.get("origin")
        if origin is None:
            # Not a cross-site browser request (browsers always send Origin on
            # cross-origin POST/PUT/PATCH/DELETE). Session CSRF tokens still apply.
            return True
        own = f"{request.url.scheme}://{request.headers.get('host', '')}"
        return origin in {settings.public_origin, own}

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        location = [str(p) for p in first.get("loc", []) if p not in ("body", "query", "path")]
        message = str(first.get("msg", "Invalid request")).removeprefix("Value error, ")
        if location:
            message = f"{'.'.join(location)}: {message}"
        return JSONResponse({"detail": message}, status_code=422)

    @app.exception_handler(ZKError)
    async def zk_error(request: Request, exc: ZKError) -> JSONResponse:
        log.error("ZK worker error: %s", exc)
        return JSONResponse(
            {"detail": "The proof service is temporarily unavailable"}, status_code=503
        )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    routers = (
        auth,
        colleges,
        merchants,
        admin,
        wallet,
        invitations,
        issuer,
        verifier,
        checks,
        public,
    )
    for module in routers:
        app.include_router(module.router)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def api_not_found(rest: str) -> None:
        raise HTTPException(404, "Not found")

    dist = settings.frontend_dist.resolve()
    if (dist / "index.html").is_file():

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            candidate = (dist / path).resolve()
            if path and candidate.is_file() and candidate.is_relative_to(dist):
                immutable = urlsplit(path).path.startswith("assets/")
                return FileResponse(
                    candidate,
                    headers={
                        "Cache-Control": "public, max-age=31536000, immutable"
                        if immutable
                        else "public, max-age=3600"
                    },
                )
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
