"""
FastAPI backend for the coding assistant agent.

Exposes:
  POST /chat  -> streams the agent's response as Server-Sent Events (SSE)

Run with:
  uvicorn main:app --reload --port 8001
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agent import stream_agent_response

app = FastAPI(title="Coding Assistant Agent API")

# Allow the plain-HTML frontend (served from a different origin/port) to
# call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this in real production use
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    thread_id: str = "default-session"


@app.post("/chat")
async def chat(request: ChatRequest):
    async def event_stream():
        async for chunk in stream_agent_response(request.message, request.thread_id):
            # SSE format: each message is prefixed with "data: " and ends
            # with a blank line. We escape newlines so multi-line chunks
            # don't break the SSE framing.
            safe_chunk = chunk.replace("\n", "\\n")
            yield f"data: {safe_chunk}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/health")
async def health():
    return {"status": "ok"}