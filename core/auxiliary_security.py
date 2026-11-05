"""Browser-origin guard for the optional loopback-only auxiliary studios.

This is CSRF/DNS-rebinding defense, not authentication: local processes can
forge these headers. Never expose these services to an untrusted network.
"""
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware


def protect_auxiliary_app(app, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://{host}" for host in hosts}
    app.add_middleware(CORSMiddleware, allow_origins=sorted(origins),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.middleware("http")
    async def require_local_origin(request, call_next):
        if request.headers.get("host", "").lower() not in hosts:
            return JSONResponse({"ok": False, "error": "invalid_host"}, status_code=403)
        origin = request.headers.get("origin")
        if origin and origin.lower() not in origins:
            return JSONResponse({"ok": False, "error": "invalid_origin"}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS") and not origin:
            return JSONResponse({"ok": False, "error": "origin_required"}, status_code=403)
        return await call_next(request)
