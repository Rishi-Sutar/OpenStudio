# OpenStudio — Agentic Core

> **Local-first, open-source AI media production platform.**
> Transform a high-level idea into a fully researched, planned, scripted, and storyboarded video production — ready for rendering.

---

## 📋 Current Status

| Phase | Status | Output |
|---|---|---|
| Phase 1 — Research, Planning, Script | ✅ Complete | `ResearchResult` → `VideoPlan` → `Script` |
| Phase 2 — Storyboard | ✅ Complete | `Storyboard` (visual blueprint per scene) |
| Phase 3 — Asset Agent | 🔜 Planned | Asset discovery & generation |
| Phase 4 — Timeline Agent | 🔜 Planned | Narration + visual sync |
| Phase 5+ — Rendering & Publishing | 🔜 Planned | Remotion, Manim, FFmpeg |

---

## 🎬 What It Does

Given a topic like:

```
"Explain how black holes form"
```

The pipeline runs:

```
Research Agent  → Fetches facts from Wikipedia (real HTTP, no hallucination)
Planning Agent  → Creates a scene-by-scene video structure
Script Agent    → Writes narration grounded in research facts
Storyboard Agent → Creates the visual blueprint for each scene
```

And produces:

- A factually grounded script with narration per scene
- A visual storyboard describing what the viewer should see, frame-by-frame
- All traceable back to source URLs

---

## 📚 Core Concepts

### What is an Agent?

```text
Agent = LLM + System Prompt + Tools + Typed State + Validation + Retries
```

An Agent is **not** a single LLM call. Each agent has:
- A specific domain responsibility
- Typed input/output via Pydantic
- Retry logic (up to 2 retries on failure)
- Structured execution metadata and error tracking

### Agent Responsibilities

| Agent | Answers | Output |
|---|---|---|
| **Supervisor** | "What should happen next?" | Routing decision (deterministic, no LLM) |
| **Research Agent** | "What are the facts?" | `ResearchResult` with traceable sources |
| **Planning Agent** | "What is the scene structure?" | `VideoPlan` with scene purposes & durations |
| **Script Agent** | "What should be narrated?" | `Script` with per-scene narration |
| **Storyboard Agent** | "What should the viewer see?" | `Storyboard` with visual blueprint per scene |

### What is LangGraph?

**LangGraph** manages the stateful agent workflow:
- **Nodes** — Individual agents
- **Edges** — Conditional routing based on state
- **Checkpoints** — Resume from any stage on failure

### Why Pydantic?

Every input/output is validated against a strict typed schema. No unvalidated strings or dicts pass between agents. Validation failures trigger retry, not silent corruption.

### Agent vs Tool

- **Agent** — Decides *what* is needed (uses LLM reasoning)
- **Tool** — Executes the *action* (deterministic HTTP, DB, etc.)

Example: `ResearchAgent` decides to search; `WikipediaTool` performs the HTTP request.

---

## 🚀 Quick Start

### 1. Install

```bash
git clone https://github.com/OpenStudio/openstudio.git
cd openstudio
uv sync
```

### 2. Configure

```bash
cp .env.example .env
```

**Option A — Local Ollama (no API key needed):**
```env
LLM_PROVIDER=ollama
LLM_MODEL=qwen3
OLLAMA_BASE_URL=http://localhost:11434
```
```bash
ollama serve
ollama pull qwen3
```

**Option B — Cloud (Groq, OpenAI, Anthropic, Gemini, OpenRouter):**
```env
LLM_PROVIDER=groq
LLM_MODEL=llama-3.3-70b-versatile
LLM_API_KEY=your_groq_api_key
```

> All cloud providers use the OpenAI-compatible `LangChain` interface — just set `LLM_PROVIDER` and `LLM_API_KEY`.

### 3. Run

```bash
uv run main.py "Explain how black holes form"
```

**Example output:**

```
================================================
OpenStudio Agentic Core
================================================

USER
Explain how black holes form

------------------------------------------------
SUPERVISOR
Routing Stage Completed -> COMPLETED
------------------------------------------------
RESEARCH AGENT
Researching completed.
Topic: Explain how black holes form
Sources found: 3
Facts gathered: 4
------------------------------------------------
PLANNING AGENT
Production plan created.
Scenes planned: 6
Target Duration: 240.0s
------------------------------------------------
SCRIPT AGENT
Script generation completed.
Scenes written: 6
Total Word Count: 181
------------------------------------------------
STORYBOARD AGENT
Storyboard created.
Scenes storyboarded: 6
Total Duration: 190.0s
------------------------------------------------
WORKFLOW COMPLETE
```

---

## 🗂️ Project Structure

```
Open_Studio/
├── app/
│   ├── agents/
│   │   ├── base.py            # BaseAgent: retries, metadata, error handling
│   │   ├── supervisor.py      # Deterministic workflow router (no LLM)
│   │   ├── researcher.py      # Research Agent
│   │   ├── planner.py         # Planning Agent
│   │   ├── script_writer.py   # Script Agent
│   │   └── storyboard.py      # Storyboard Agent (Phase 2)
│   ├── graph/
│   │   ├── state.py           # LangGraph GraphState
│   │   ├── routing.py         # Supervisor routing logic
│   │   └── workflow.py        # StateGraph assembly
│   ├── llm/
│   │   └── factory.py         # LLM provider abstraction + MockLLM
│   ├── models/
│   │   ├── project.py         # VideoProjectState, ProjectStage, ProjectConfig
│   │   ├── research.py        # ResearchResult, ResearchFact, ResearchSource
│   │   ├── planning.py        # VideoPlan, ScenePlan
│   │   ├── script.py          # Script, ScriptScene
│   │   └── storyboard.py      # Storyboard, StoryboardScene, enums (Phase 2)
│   ├── persistence/
│   │   ├── repository.py      # Abstract ProjectRepository
│   │   └── sqlite.py          # SQLite implementation
│   ├── prompts/
│   │   ├── researcher.md
│   │   ├── planner.md
│   │   ├── script_writer.md
│   │   └── storyboard.md      # Phase 2
│   └── tools/
│       ├── base.py            # BaseTool contract
│       ├── registry.py        # ToolRegistry
│       └── research/
│           └── wikipedia.py   # WikipediaTool (pure requests, no SDK)
├── tests/
│   ├── agents/
│   │   ├── test_agents.py
│   │   └── test_storyboard.py
│   ├── graph/
│   │   ├── test_workflow.py
│   │   └── test_storyboard_workflow.py
│   ├── models/
│   │   └── test_storyboard.py
│   ├── integration/
│   │   └── test_pipeline.py
│   ├── persistence/
│   │   └── test_repository.py
│   └── tools/
│       ├── test_registry.py
│       └── test_wikipedia.py
├── projects/               # SQLite DB (auto-created)
├── main.py                 # CLI entrypoint
├── pyproject.toml          # Project configuration & dependencies
├── uv.lock                 # Deterministic dependency lockfile
├── .env.example
├── ARCHITECTURE.md         # Full architecture spec
└── README.md
```

---

## 🛠️ Developer Guide

### Adding a Tool

1. Create `app/tools/research/my_tool.py`:
   ```python
   from app.tools.base import BaseTool
   from typing import Dict, Any, List

   class MyTool(BaseTool):
       name: str = "my_tool"
       description: str = "Fetches custom data."
       capabilities: List[str] = ["research"]

       def execute(self, query: str, **kwargs: Any) -> Dict[str, Any]:
           return {"snippets": [...], "sources": [...]}
   ```

2. Register in `app/tools/__init__.py`:
   ```python
   from app.tools.registry import tool_registry
   from app.tools.research.my_tool import MyTool
   tool_registry.register(MyTool())
   ```

### Adding an Agent

1. Create `app/prompts/my_agent.md` — system prompt
2. Create `app/models/my_model.py` — Pydantic input/output schemas
3. Create `app/agents/my_agent.py`:
   ```python
   from app.agents.base import BaseAgent
   from app.models.project import ProjectStage

   class MyAgent(BaseAgent):
       def __init__(self):
           super().__init__(name="MyAgent", stage=ProjectStage.MY_STAGE)

       def _run_stage(self, state, is_testing=False, **kwargs):
           # Domain logic only — BaseAgent handles retries, logging, metadata
           return {"my_output": result}
   ```
4. Add the stage to `ProjectStage` enum in `app/models/project.py`
5. Add node + edge to `app/graph/workflow.py`
6. Add routing logic to `app/agents/supervisor.py` and `app/graph/routing.py`

### Changing the LLM Provider

Edit `.env`:

```env
# Groq (fast, free tier)
LLM_PROVIDER=groq
LLM_MODEL=llama-3.3-70b-versatile
LLM_API_KEY=gsk_...

# OpenAI
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-...

# Anthropic
LLM_PROVIDER=anthropic
LLM_MODEL=claude-3-5-sonnet-20241022
LLM_API_KEY=sk-ant-...

# Google Gemini
LLM_PROVIDER=google
LLM_MODEL=gemini-1.5-flash
LLM_API_KEY=AIza...

# Local Ollama
LLM_PROVIDER=ollama
LLM_MODEL=qwen3
OLLAMA_BASE_URL=http://localhost:11434
```

---

## 🧪 Testing

All tests run fully offline using `MockLLM` — no API key, no Ollama required.

```bash
uv run pytest -v
```

**40 tests, ~18s:**

```
tests/agents/test_agents.py                    4 passed
tests/agents/test_storyboard.py               15 passed
tests/graph/test_workflow.py                   1 passed
tests/graph/test_storyboard_workflow.py        3 passed
tests/integration/test_pipeline.py             1 passed
tests/models/test_storyboard.py               12 passed
tests/persistence/test_repository.py           1 passed
tests/tools/test_registry.py                   2 passed
tests/tools/test_wikipedia.py                  1 passed
```

> `MockLLM` is strictly limited to `pytest` runs. A real CLI run with an unreachable provider fails loudly with a clear error — no silent fallback.

---

## 📄 Documentation

- [`ARCHITECTURE.md`](./ARCHITECTURE.md) — Full architecture spec: agent responsibilities, state schema, validation contracts, duration architecture, future phases

---

## ⚠️ What Phase 2 Does NOT Do

The Storyboard Agent creates the **visual blueprint only**. It does NOT:

- Generate images or video
- Download stock footage
- Call Remotion, Manim, HyperFrames, or FFmpeg
- Generate audio or music
- Rewrite narration

`renderer_hint` in each storyboard scene is a **suggestion for future rendering stages** — not an execution.

Rendering, asset generation, and timeline synchronization are Phase 3+.
