"""API gateway: JWT validation, route proxying, SSE passthrough."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from services.gateway.routes_agent import router as agent_router
from services.gateway.routes_auth import router as auth_router
from services.gateway.routes_memory import router as memory_router
from services.gateway.routes_profile import router as profile_router

app = FastAPI(title="Termai Gateway")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(memory_router)
app.include_router(profile_router)
app.include_router(agent_router)


@app.get("/health")
def health():
    return {"status": "ok"}
