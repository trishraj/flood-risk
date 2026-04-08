from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import os

from server.db import pool


app = FastAPI(title="Flood Risk Advisor")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

from server.routes.layers import router as layers_router

app.include_router(layers_router, prefix="/api")


@app.get("/api/health")
def health():
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return {"status": "ok", "db": "connected"}
    except Exception as e:
        return {"status": "ok", "db": f"error: {e}"}


# Serve frontend
frontend_file = os.path.join(os.path.dirname(__file__), "frontend", "index.html")


@app.get("/")
async def serve_index():
    return FileResponse(frontend_file)
