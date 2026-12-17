"""Backend Mainsage : mêmes routes et messages que le faux serveur (BCK-01 à BCK-04)."""
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Callable

from fastapi import FastAPI, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import sessionmaker

from .config import Config
from .db import init_db, make_engine
from .errors import NotFoundError, UploadError
from .hub import Hub
from .journal import configurer_journal
from .repository import Repository
from .schemas import (GestureIn, GestureState, Heartbeat, RecognitionIn, Session, Settings, Source, Status,
                      Translation)
from .service import Service, as_utc, utc_now
from .uploads import save_upload

log = logging.getLogger("mainsage")
UPLOAD_PATH = "/api/source/file"
MULTIPART_OVERHEAD = 64 * 1024


def create_app(config: Config | None = None, clock: Callable[[], datetime] = utc_now,
               camera_probe: Callable[[], bool] | None = None) -> FastAPI:
    """Crée l'application FastAPI : REST, WebSocket, base de données et service."""
    configurer_journal("backend")
    config = config or Config.from_env()
    engine = make_engine(config.db_url)
    hub = Hub()
    service: Service  # créé au démarrage, une fois la base prête

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal service
        init_db(engine, config.db_url)
        service = Service(config, Repository(sessionmaker(engine, expire_on_commit=False)), clock, camera_probe)
        app.state.service = service
        yield
        engine.dispose()

    app = FastAPI(title="Mainsage - backend", version="0.4.0", lifespan=lifespan,
                  description="API JSON et WebSocket de Mainsage. Même contrat que le faux serveur.")
    app.add_middleware(CORSMiddleware, allow_origins=list(config.cors_origins), allow_methods=["*"],
                       allow_headers=["*"])

    @app.middleware("http")
    async def refuse_upload_trop_gros(request: Request, call_next):
        """Refuse avant lecture du corps quand la taille annoncée dépasse la limite."""
        if request.method == "POST" and request.url.path == UPLOAD_PATH:
            declared = request.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > config.max_upload_mb * 1024 * 1024 + MULTIPART_OVERHEAD:
                return JSONResponse({"detail": "Fichier trop volumineux"}, status_code=413)
        return await call_next(request)

    @app.exception_handler(NotFoundError)
    async def not_found(_, exc: NotFoundError):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(UploadError)
    async def upload_refused(_, exc: UploadError):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    async def push_status() -> Status:
        status = await run_in_threadpool(service.status)
        await hub.broadcast("status", status)
        return status

    # --- état et réglages ---------------------------------------------------------------------
    @app.get("/api/status", response_model=Status)
    def get_status():
        return service.status()

    @app.get("/api/settings", response_model=Settings)
    def get_settings():
        return service.settings

    @app.put("/api/settings", response_model=Settings)
    def put_settings(settings: Settings):
        return service.update_settings(settings)

    # --- source -------------------------------------------------------------------------------
    @app.get("/api/source", response_model=Source)
    def get_source():
        return service.source

    @app.put("/api/source", response_model=Source)
    async def put_source(source: Source):
        service.source, service.upload_path = source, None
        await push_status()
        return source

    @app.post(UPLOAD_PATH, response_model=Source)
    async def upload_source_file(file: UploadFile):
        name, path = await save_upload(file, config.upload_dir, config.max_upload_mb * 1024 * 1024)
        service.source, service.upload_path = Source(kind="file", name=name), path
        await push_status()
        return service.source

    # --- historique ---------------------------------------------------------------------------
    @app.get("/api/sessions", response_model=list[Session])
    def list_sessions():
        return service.repo.list_sessions()

    @app.get("/api/sessions/current", response_model=Session)
    def current_session():
        return service.repo.current_session()

    @app.get("/api/sessions/{session_id}/recognitions", response_model=list[Translation])
    def session_recognitions(session_id: str):
        return service.repo.recognitions(session_id)

    # --- entrées du moteur --------------------------------------------------------------------
    @app.post("/api/recognitions", response_model=Translation, status_code=201)
    async def post_recognition(data: RecognitionIn):
        """Point d'entrée du moteur (format du cahier §5) ; diffusé en WebSocket."""
        tr = await run_in_threadpool(service.record, data)
        await hub.broadcast("translation", tr)
        return tr

    @app.post("/api/engine/heartbeat", status_code=204)
    def heartbeat(beat: Heartbeat = Heartbeat()):
        service.heartbeat(beat)
        return Response(status_code=204)

    @app.post("/api/engine/gesture", status_code=204)
    async def gesture(data: GestureIn):
        await hub.broadcast("gesture_state", GestureState(
            state=data.state, frame_timestamp=as_utc(data.frame_timestamp) if data.frame_timestamp
            else service.clock()))
        return Response(status_code=204)

    # --- temps réel ---------------------------------------------------------------------------
    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        await ws.accept()
        hub.add(ws)
        try:
            await ws.send_json({"type": "status",
                                "data": (await run_in_threadpool(service.status)).model_dump(mode="json")})
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            hub.discard(ws)

    return app


def __getattr__(name: str):
    """`uvicorn app.main:app` : l'application (et sa base) n'est créée qu'à la demande, pas à l'import."""
    if name == "app":
        global app
        app = create_app()
        return app
    raise AttributeError(name)
