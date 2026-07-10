# Coding Assistant Agent

A local, self-hosted AI coding assistant built with **LangGraph**, served through a **FastAPI** backend, and used via a lightweight **HTML/CSS/JS** chat frontend. Runs entirely against a local Ollama model — no external API keys to a proprietary LLM provider required.

## Features

- 🛠️ **Tool-using agent** — reads files, writes files, lists directories, and executes Python code
- 🔒 **Sandboxed workspace** — all file/code operations are restricted to `backend/agent_workspace/`, the agent cannot touch anything outside it
- 💬 **Persistent memory** — conversations are remembered across turns within a session (`thread_id`-based)
- ⚡ **Real-time streaming** — responses stream token-by-token to the frontend via Server-Sent Events (SSE), plus live status updates when tools are being called
- 🧩 **Built with LangGraph** — the agent's reasoning loop (observe → think → act → observe) is expressed as an explicit state graph

## Project Structure

```
coding-assistant-app/
├── backend/
│   ├── agent.py            # LangGraph agent: tools, state graph, streaming logic
│   ├── main.py              # FastAPI app exposing the /chat endpoint
│   ├── requirements.txt
│   ├── .env.example
│   └── agent_workspace/     # sandboxed folder the agent reads/writes (auto-created)
└── frontend/
    ├── index.html
    ├── style.css
    └── script.js            # consumes the SSE stream from the backend
```

## Prerequisites

- Python 3.10+
- [Ollama](https://ollama.com) installed and running locally
- An Ollama API key (only needed if using a `:cloud`-tagged model) — get one at [ollama.com/settings/keys](https://ollama.com/settings/keys)

## Setup

### 1. Clone and set up the backend

```bash
git clone <your-repo-url>
cd coding-assistant-app/backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file (copy from `.env.example`):

```bash
cp .env.example .env
```

Fill in your Ollama API key if you're using a `:cloud` model:

```
OLLAMA_API_KEY=your_key_here
```

> If you're using a fully local model (no `:cloud` tag), you don't need a real key — update `MODEL` in `agent.py` accordingly.

### 2. Run the backend

```bash
uvicorn main:app --reload --port 8000
```

The API will be live at `http://localhost:8000`. Check `http://localhost:8000/health` to confirm it's running.

### 3. Run the frontend

In a separate terminal:

```bash
cd coding-assistant-app/frontend
python -m http.server 5500
```

Open `http://localhost:5500` in your browser.

## Usage

Type a request into the chat, for example:

```
Create a file called hello.py that prints "Hello, world!" and then run it
```

Watch the agent:
1. Explain what it's about to do
2. Call `write_file` to create the file
3. Call `run_python` to execute it
4. Report the output — all streamed live

## How It Works

- **`agent.py`** defines the agent as a LangGraph `StateGraph` with two nodes: `agent` (calls the LLM) and `tools` (executes whichever tool the LLM requested). A conditional edge routes back and forth between them until the LLM responds without requesting a tool.
- **`main.py`** wraps this graph in a FastAPI endpoint that streams `astream_events` output to the client as Server-Sent Events.
- **`script.js`** reads the SSE stream via the Fetch API's `ReadableStream` and renders tokens as they arrive.

## Safety Notes

This agent can execute arbitrary Python code and write files. It is sandboxed to a single workspace directory and executions have a 10-second timeout, but it is **not** hardened for untrusted input or production/multi-user deployment. Treat it as a local personal tool.

## Roadmap / Ideas

- [ ] Multi-file project awareness (not just single-file read/write)
- [ ] Add a `git` tool (commit, diff, branch)
- [ ] Structured output validation for tool results
- [ ] Multi-agent setup (e.g. a planner agent + an executor agent)
- [ ] Deploy backend with Docker

## License

MIT