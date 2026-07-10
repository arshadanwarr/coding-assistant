"""
The LangGraph coding assistant agent — same as before, refactored into a
module so FastAPI can import and stream from it.
"""

import os
import subprocess
from pathlib import Path
from typing import Annotated, AsyncGenerator

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langchain_core.messages import BaseMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver
from typing_extensions import TypedDict

load_dotenv()


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------
llm = ChatOpenAI(
    model="gpt-oss:20b-cloud",
    api_key=os.getenv("OLLAMA_API_KEY"),
    base_url="http://localhost:11434/v1",
)

# ---------------------------------------------------------------------------
# TOOLS (sandboxed to a workspace folder)
# ---------------------------------------------------------------------------
WORKSPACE = (Path(__file__).parent / "agent_workspace").resolve()
WORKSPACE.mkdir(exist_ok=True)


def _safe_path(path: str) -> Path:
    target = (WORKSPACE / path).resolve()
    if not str(target).startswith(str(WORKSPACE)):
        raise ValueError(f"Path '{path}' escapes the workspace directory — blocked.")
    return target


@tool
def read_file(path: str) -> str:
    """Read and return the contents of a file, relative to the workspace."""
    target = _safe_path(path)
    if not target.exists():
        return f"Error: file '{path}' does not exist."
    return target.read_text(encoding="utf-8")


@tool
def write_file(path: str, content: str) -> str:
    """Create or overwrite a file with the given content, relative to the workspace."""
    target = _safe_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to '{path}'."


@tool
def list_files(directory: str = ".") -> str:
    """List files and folders inside a directory, relative to the workspace."""
    target = _safe_path(directory)
    if not target.exists():
        return f"Error: directory '{directory}' does not exist."
    entries = sorted(p.name + ("/" if p.is_dir() else "") for p in target.iterdir())
    return "\n".join(entries) if entries else "(empty directory)"


@tool
def run_python(code: str) -> str:
    """Execute a Python code snippet and return stdout/stderr. 10s timeout."""
    try:
        result = subprocess.run(
            ["python", "-c", code],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=WORKSPACE,
        )
        output = result.stdout
        if result.stderr:
            output += f"\n[stderr]\n{result.stderr}"
        return output.strip() or "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: code execution timed out after 10 seconds."


TOOLS = [read_file, write_file, list_files, run_python]
llm_with_tools = llm.bind_tools(TOOLS)

SYSTEM_PROMPT = """You are a careful coding assistant with access to a sandboxed
workspace folder. You can read/write files, list directory contents, and run
Python code. Always explain what you're about to do before calling a tool that
modifies files. Keep code simple and correct."""


# ---------------------------------------------------------------------------
# GRAPH
# ---------------------------------------------------------------------------
class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def call_model(state: AgentState):
    messages = state["messages"]
    if not messages or messages[0].type != "system":
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages
    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}


def should_continue(state: AgentState):
    last_message = state["messages"][-1]
    if getattr(last_message, "tool_calls", None):
        return "tools"
    return END


graph_builder = StateGraph(AgentState)
graph_builder.add_node("agent", call_model)
graph_builder.add_node("tools", ToolNode(TOOLS))
graph_builder.set_entry_point("agent")
graph_builder.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
graph_builder.add_edge("tools", "agent")

memory = MemorySaver()
graph = graph_builder.compile(checkpointer=memory)


# ---------------------------------------------------------------------------
# STREAMING INTERFACE — this is what main.py (FastAPI) will call
# ---------------------------------------------------------------------------
async def stream_agent_response(user_message: str, thread_id: str) -> AsyncGenerator[str, None]:
    """
    Yields text chunks as the agent produces them — token-level streaming
    from the LLM, plus small status markers when tools are called, so the
    frontend can show "calling tool..." feedback.
    """
    config = {"configurable": {"thread_id": thread_id}}
    input_state = {"messages": [{"role": "user", "content": user_message}]}

    async for event in graph.astream_events(input_state, config=config, version="v1"):
        kind = event["event"]

        # Token-by-token streaming from the LLM itself
        if kind == "on_chat_model_stream":
            chunk = event["data"]["chunk"]
            if chunk.content:
                yield chunk.content

        # Let the frontend know a tool is being called (nice UX signal)
        elif kind == "on_tool_start":
            tool_name = event["name"]
            yield f"\n\n[Calling tool: {tool_name}...]\n\n"