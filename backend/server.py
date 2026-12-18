"""Serves the demo UI and a live endpoint that runs the agents.

    uvicorn backend.server:app --reload      then open http://localhost:8000
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .graph import run

app = FastAPI(title="Credit Ledger")


@app.get("/api/ledger")
def ledger(person: str = "ananya") -> dict:
    """Runs Spotter, Linker, Impact and Storyteller now and returns the trace and the result."""
    return run(person)


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "frontend", html=True))
