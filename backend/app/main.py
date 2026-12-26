import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app import push, self_test
from app.config import settings
from app.database import check_database_connection, initialize_database
from app.keep_awake import keep_awake_loop
from app.push import PUBLIC_KEY
from app.reminders import reminder_loop
from app.routes.follow_up import router as follow_up_router
from app.routes.tattoo_sessions import router as tattoo_sessions_router
from app.security import panel_url

logger = logging.getLogger("uvicorn.error")

FRONTEND_DIR = (
    Path(__file__).resolve().parents[2] / "frontend" / "dist" / "frontend" / "browser"
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(initialize_database)
    await asyncio.to_thread(self_test.run_self_test)

    if settings.environment == "development":
        logger.info("Enlace privado de Mari: %s", panel_url())

    tasks = [
        asyncio.create_task(reminder_loop()),
        asyncio.create_task(keep_awake_loop()),
    ]
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(
    title=settings.app_name,
    description="Seguimiento fotográfico de la cicatrización de los tatuajes de Mari.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip().rstrip("/")
        for origin in f"{settings.frontend_origins},{settings.frontend_base_url}".split(",")
        if origin.strip()
    ],
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Panel-Key", "X-Follow-Up-Token"],
)

app.include_router(tattoo_sessions_router)
app.include_router(follow_up_router)


@app.exception_handler(psycopg.Error)
def database_error(request: Request, error: psycopg.Error) -> JSONResponse:
    logger.error("Error de base de datos en %s", request.url.path, exc_info=error)
    return JSONResponse(
        status_code=503,
        content={"detail": "La base de datos no respondió. Inténtalo nuevamente."},
    )


@app.get("/health", tags=["General"])
def health():
    """Para el monitor que despierta al servidor. No consulta la base de datos:
    así Neon puede dormir y no gasta su cuota."""
    return {"status": "ok"}


@app.get("/health/database", tags=["General"])
def database_health():
    try:
        connected = check_database_connection()
    except psycopg.Error:
        connected = False

    if not connected:
        raise HTTPException(503, {"status": "degraded", "database": "disconnected"})

    return {
        "status": "ok",
        "database": "connected",
        "photo_storage": self_test.result,
        "mari_devices": push.count_mari_devices(),
        "last_push": push.last_push,
    }


@app.get("/api/push/public-key", tags=["General"])
def push_public_key():
    return {"public_key": PUBLIC_KEY}


@app.get("/api/manifest", tags=["General"])
def manifest(token: str = "", clave: str = ""):
    """Datos de instalación de la app.

    La app instalada debe abrir directamente el enlace privado de cada persona:
    en iPhone no comparte memoria con Safari, así que el enlace va aquí.
    """
    base_url = settings.frontend_base_url.rstrip("/")
    name, path = "Mari Tattoo Care", "/"
    if clave:
        name, path = "Panel de Mari", f"/mari?clave={quote(clave, safe='')}"
    elif token:
        path = f"/seguimiento?token={quote(token, safe='')}"

    return JSONResponse(
        {
            "id": f"{base_url}{'/mari' if clave else '/'}",
            "name": name,
            "short_name": "Panel Mari" if clave else "Tattoo Care",
            "lang": "es",
            "display": "standalone",
            "orientation": "portrait",
            "start_url": f"{base_url}{path}",
            "scope": f"{base_url}/",
            "background_color": "#faf8f5",
            "theme_color": "#faf8f5",
            "icons": [
                {
                    "src": f"{base_url}/icons/icon-{size}x{size}.png",
                    "sizes": f"{size}x{size}",
                    "type": "image/png",
                    "purpose": purpose,
                }
                for size in (192, 512)
                for purpose in ("any", "maskable")
            ],
        },
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    """Sirve la app web compilada, para publicar todo en un solo servicio."""
    if path.startswith("api/") or not FRONTEND_DIR.is_dir():
        raise HTTPException(404, "No encontrado.")

    file = (FRONTEND_DIR / path).resolve()
    if file.is_relative_to(FRONTEND_DIR) and file.is_file():
        # Los nombres con hash cambian en cada versión; el resto se revalida.
        hashed = file.name.startswith(("chunk-", "main-", "styles-"))
        cache = "public, max-age=31536000, immutable" if hashed else "no-cache"
        return FileResponse(file, headers={"Cache-Control": cache})

    if "." in path.rsplit("/", 1)[-1]:
        raise HTTPException(404, "No encontrado.")
    return FileResponse(FRONTEND_DIR / "index.html", headers={"Cache-Control": "no-cache"})
