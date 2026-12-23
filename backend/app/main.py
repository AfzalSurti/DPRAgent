"""DPR Studio API. Serves /api/* and the built React app for every other path.

    uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIST
from .routers import admin, data, people, projects, reports, sources
from .seed import seed



@asynccontextmanager
async def lifespan(_app):
    seed()   # tables, specs, first admin, staff (idempotent)
    yield


app = FastAPI(title="DPR Studio", version="1.1", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)


for r in (people.router, projects.router, data.router, reports.router, sources.router, admin.router):
    app.include_router(r)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    # keep the message short for the screen; the full trace goes to the container log
    import traceback
    traceback.print_exc()
    return JSONResponse({"detail": f"Server error: {type(exc).__name__}: {exc}"}, status_code=500)


if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    f = FRONTEND_DIST / path
    if path and f.is_file():
        return FileResponse(f)
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"detail": "Front end not built. Run npm run build in frontend/."}, status_code=404)
