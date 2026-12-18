from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config
from .agent import chat
from .fabric import list_semantic_models

STATIC = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Fabric Semantic Model Chatbot")


class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[Message]
    workspace_id: str | None = None


def _workspace(requested: str | None) -> str:
    ws = (requested or config.FABRIC_WORKSPACE_ID).strip()
    if not ws:
        raise HTTPException(400, "No workspace configured (set FABRIC_WORKSPACE_ID).")
    return ws


@app.get("/api/config")
async def get_config():
    return {"workspace_id": config.FABRIC_WORKSPACE_ID, "mcp_url": config.FABRIC_MCP_URL}


@app.get("/api/models")
async def models(workspace_id: str | None = None):
    try:
        return {"models": await list_semantic_models(_workspace(workspace_id))}
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    except Exception as exc:
        raise HTTPException(502, f"{type(exc).__name__}: {exc}")


@app.post("/api/chat")
async def chat_endpoint(req: ChatRequest):
    history = [m.model_dump() for m in req.messages if m.role in ("user", "assistant")]
    if not history or history[-1]["role"] != "user":
        raise HTTPException(400, "Last message must be from the user.")
    try:
        return await chat(history, _workspace(req.workspace_id))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, f"{type(exc).__name__}: {exc}")


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
