"""Tiny FastAPI listener for the Firefox bookmarklet."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from jarvis.capture import write_capture

app = FastAPI(title="jarvis-capture-url")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["*"],
    allow_private_network=True,
)


class CaptureBody(BaseModel):
    url: str
    title: str | None = None
    selection: str | None = None


@app.post("/capture")
def capture(body: CaptureBody) -> dict[str, str]:
    label = body.title or body.url
    path = write_capture(
        text=label,
        source="bookmarklet",
        url=body.url,
        selected_text=body.selection,
    )
    return {"status": "ok", "file": path.name}
