"""FastAPI backend for NeuroRoute control plane and observability UI."""

from __future__ import annotations

import base64
import binascii
import json
import queue
import sys
import threading
from pathlib import Path
from typing import Literal

# Guard optional native JSON accelerators if blocked by OS DLL policy
for _opt_json in ("ujson", "orjson"):
    try:
        __import__(_opt_json)
    except (ImportError, OSError):
        sys.modules.setdefault(_opt_json, None)  # type: ignore[arg-type]

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from benchmarks.evaluate import run_benchmark
from neuroroute.config import Settings, get_settings
from neuroroute.engine import NeuroRouteEngine


class InferRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    mode: Literal["adaptive", "baseline"] = "adaptive"
    max_model_calls: int | None = Field(default=None, ge=1, le=20)
    max_tokens: int | None = Field(default=None, ge=128, le=32768)
    confidence_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    persist: bool = True
    image_base64: str | None = Field(default=None, max_length=6_000_000)
    image_mime_type: Literal["image/png", "image/jpeg", "image/webp"] | None = None
    image_filename: str | None = Field(default=None, max_length=128)


class SettingsUpdateRequest(BaseModel):
    provider: Literal["mock", "groq", "gemini"] | None = None
    fallback_provider: Literal["groq", "gemini"] | None = None
    lightweight_model: str | None = Field(default=None, min_length=1, max_length=128)
    advanced_model: str | None = Field(default=None, min_length=1, max_length=128)
    vision_model: str | None = Field(default=None, min_length=1, max_length=128)
    default_max_model_calls: int | None = Field(default=None, ge=1, le=20)
    default_token_budget: int | None = Field(default=None, ge=256, le=32768)
    confidence_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    request_timeout_s: float | None = Field(default=None, gt=0.0, le=120.0)
    max_retries: int | None = Field(default=None, ge=0, le=5)


def _decode_image_attachment(req: InferRequest) -> tuple[bytes | None, str | None, str | None]:
    if not req.image_base64:
        return None, None, None
    if req.mode == "baseline":
        raise HTTPException(status_code=400, detail="Fixed text baseline does not support image attachments.")
    if not req.image_mime_type:
        raise HTTPException(status_code=400, detail="image_mime_type is required when image_base64 is provided.")
    raw_b64 = req.image_base64.split(",", 1)[-1].strip()
    try:
        decoded = base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 image payload: {exc}") from exc
    if len(decoded) == 0 or len(decoded) > 4 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image size must be between 1 byte and 4 MB.")
    return decoded, req.image_mime_type, req.image_filename


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or get_settings().model_copy()
    engine = NeuroRouteEngine(settings=active_settings)

    app = FastAPI(
        title="NeuroRoute Control Plane API",
        version="0.2.0",
        description="Self-Optimizing AI Inference Architecture (SNH-AI-02)",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    app.state.settings = active_settings
    app.state.engine = engine

    @app.get("/api/health")
    def health() -> dict:
        s: Settings = app.state.settings
        return {
            "status": "ok",
            "provider": s.provider,
            "data_mode": "simulated" if s.provider == "mock" else "live",
            "retrieval_backend": app.state.engine.knowledge_base._backend,
        }

    @app.post("/api/infer")
    def infer(req: InferRequest) -> dict:
        eng: NeuroRouteEngine = app.state.engine
        img_bytes, img_mime, img_name = _decode_image_attachment(req)
        if req.mode == "baseline":
            res = eng.run_baseline(req.query, persist=req.persist)
        else:
            res = eng.run(
                req.query,
                persist=req.persist,
                max_model_calls=req.max_model_calls,
                max_tokens=req.max_tokens,
                confidence_threshold=req.confidence_threshold,
                image_bytes=img_bytes,
                image_mime_type=img_mime,
                image_filename=img_name,
            )
        return res.model_dump()

    @app.post("/api/infer/stream")
    def infer_stream(req: InferRequest) -> StreamingResponse:
        eng: NeuroRouteEngine = app.state.engine
        img_bytes, img_mime, img_name = _decode_image_attachment(req)
        event_q: queue.Queue[dict | None] = queue.Queue()

        def on_event(ev: dict) -> None:
            event_q.put(ev)

        def worker() -> None:
            try:
                if req.mode == "baseline":
                    res = eng.run_baseline(req.query, persist=req.persist, on_event=on_event)
                else:
                    res = eng.run(
                        req.query,
                        persist=req.persist,
                        on_event=on_event,
                        max_model_calls=req.max_model_calls,
                        max_tokens=req.max_tokens,
                        confidence_threshold=req.confidence_threshold,
                        image_bytes=img_bytes,
                        image_mime_type=img_mime,
                        image_filename=img_name,
                    )
                event_q.put({"type": "completed", "result": res.model_dump()})
            except Exception as exc:  # noqa: BLE001
                event_q.put({"type": "error", "error": str(exc)})
            finally:
                event_q.put(None)

        threading.Thread(target=worker, daemon=True).start()

        def gen():
            while True:
                item = event_q.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/api/runs")
    def list_runs(
        limit: int = Query(default=50, ge=1, le=200),
        mode: Literal["adaptive", "baseline"] | None = None,
    ) -> dict:
        eng: NeuroRouteEngine = app.state.engine
        return {"runs": eng.telemetry.list_runs(limit=limit, mode=mode)}

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str) -> dict:
        eng: NeuroRouteEngine = app.state.engine
        res = eng.telemetry.get_run(run_id)
        if res is None:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
        return res.model_dump()

    @app.get("/api/stats")
    def stats() -> dict:
        eng: NeuroRouteEngine = app.state.engine
        s: Settings = app.state.settings
        return {
            "provider": s.provider,
            "data_mode": "simulated" if s.provider == "mock" else "live",
            "summary": eng.telemetry.get_summary_stats(),
        }

    @app.post("/api/benchmark/run")
    def benchmark_run(
        persist: bool = False,
        max_queries: int = Query(default=25, ge=1, le=50),
    ) -> dict:
        s: Settings = app.state.settings
        report = run_benchmark(settings=s, persist=persist, max_queries=max_queries)
        report["data_mode"] = "simulated" if s.provider == "mock" else "live"
        return report

    @app.get("/api/benchmark/saved")
    def list_saved_benchmarks() -> dict:
        results_dir = Path(__file__).resolve().parent.parent / "benchmarks" / "results"
        if not results_dir.exists():
            return {"canonical": None, "runs": []}
        entries = []
        for p in sorted(results_dir.glob("*.json"), reverse=True):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                summary = data.get("summary", {})
                adaptive = summary.get("adaptive", {})
                entries.append(
                    {
                        "filename": p.name,
                        "is_canonical": p.name == "live_groq_25.json",
                        "timestamp": data.get("timestamp", ""),
                        "provider": data.get("provider", "unknown"),
                        "data_mode": data.get("data_mode", "simulated"),
                        "dataset": data.get("dataset", "eval_queries.json"),
                        "total_queries": adaptive.get("total_queries", len(data.get("items", []))),
                    }
                )
            except Exception:  # noqa: BLE001
                continue
        entries.sort(key=lambda e: (not e["is_canonical"], e["filename"]))
        return {"canonical": "live_groq_25.json", "runs": entries}

    @app.get("/api/benchmark/saved/{filename}")
    def get_saved_benchmark(filename: str) -> dict:
        if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".json"):
            raise HTTPException(status_code=400, detail="Invalid benchmark filename.")
        results_dir = (Path(__file__).resolve().parent.parent / "benchmarks" / "results").resolve()
        target = (results_dir / filename).resolve()
        if target.parent != results_dir or not target.exists():
            raise HTTPException(status_code=404, detail=f"Saved benchmark '{filename}' not found.")
        return json.loads(target.read_text(encoding="utf-8"))

    @app.get("/api/demo/vision-sample")
    def get_demo_vision_sample():
        sample_path = Path(__file__).resolve().parent.parent / "data" / "demo_vision_sample.png"
        if not sample_path.exists():
            raise HTTPException(status_code=404, detail="Demo vision sample image not found.")
        return FileResponse(str(sample_path), media_type="image/png", filename="demo_vision_sample.png")

    @app.get("/api/settings")
    def get_runtime_settings() -> dict:
        s: Settings = app.state.settings
        return {
            "provider": s.provider,
            "fallback_provider": s.fallback_provider,
            "data_mode": "simulated" if s.provider == "mock" else "live",
            "lightweight_model": s.lightweight_model,
            "advanced_model": s.advanced_model,
            "vision_model": s.vision_model,
            "resolved_lightweight_model": s.resolve_model_id("lightweight"),
            "resolved_advanced_model": s.resolve_model_id("advanced"),
            "resolved_vision_model": s.resolve_model_id("vision"),
            "default_max_model_calls": s.default_max_model_calls,
            "default_token_budget": s.default_token_budget,
            "default_max_latency_ms": s.default_max_latency_ms,
            "default_max_escalations": s.default_max_escalations,
            "confidence_threshold": s.confidence_threshold,
            "request_timeout_s": s.request_timeout_s,
            "max_retries": s.max_retries,
            "provider_status": {
                "mock": {"available": True, "detail": "Deterministic offline provider ready"},
                "groq": {
                    "available": bool(s.groq_api_key),
                    "detail": "GROQ_API_KEY configured" if s.groq_api_key else "GROQ_API_KEY not set",
                },
                "gemini": {
                    "available": bool(s.gemini_api_key),
                    "detail": "GEMINI_API_KEY configured" if s.gemini_api_key else "GEMINI_API_KEY not set",
                },
            },
        }

    @app.patch("/api/settings")
    def update_runtime_settings(patch: SettingsUpdateRequest) -> dict:
        s: Settings = app.state.settings
        updates = patch.model_dump(exclude_none=True)
        new_settings = s.model_copy(update=updates)
        app.state.settings = new_settings
        app.state.engine = NeuroRouteEngine(
            settings=new_settings,
            telemetry=app.state.engine.telemetry,
        )
        return get_runtime_settings()

    # Serve built React frontend if available
    dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if dist_dir.exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API route not found")
            index_file = dist_dir / "index.html"
            if index_file.exists():
                return FileResponse(str(index_file))
            raise HTTPException(status_code=404, detail="Frontend not built")

    return app


app = create_app()
