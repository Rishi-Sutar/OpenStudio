# OpenStudio — Architecture Specification

OpenStudio is an open-source, local-first AI media production platform. This document defines the technical architecture of the **Agentic Core** (Phase 2).

---

## 1. System Overview

The Agentic Core orchestrates specialized AI agents to transform a user request into a fully written, factually grounded production script with a visual storyboard blueprint.

```text
                 USER
                   │
                   ▼
             SUPERVISOR
                   │
                   ▼
             RESEARCH AGENT
                   │
             ┌─────┴─────┐
             │           │
             ▼           ▼
       Research Tool   State
       (Wikipedia)
             │
             ▼
          RESEARCH
             │
             ▼
        PLANNING AGENT
             │
             ▼
            PLAN
             │
             ▼
         SCRIPT AGENT
             │
             ▼
           SCRIPT
             │
             ▼
       STORYBOARD AGENT
             │
             ▼
         STORYBOARD
             │
             ▼
             END
```

---

## 2. Agent Architecture & Responsibilities

In OpenStudio, an Agent is defined as:

```text
Agent = LLM + System Instructions + Tools + Structured State + Rules
```

### 2.1 Supervisor Agent
- **Responsibility**: Deterministic workflow state controller.
- **Inputs**: `VideoProjectState`
- **Outputs**: Next stage routing (`RESEARCH` → `PLANNING` → `SCRIPT` → `STORYBOARD` → `END`).
- **Constraint**: Does not perform content generation, research, or script writing.

### 2.2 Research Agent
- **Responsibility**: Gathers factual claims and sources related to the topic.
- **Inputs**: `user_request`
- **Outputs**: `ResearchResult` (containing summary, key points, visual ideas, audience questions, and traceable facts connected to sources).
- **Constraint**: Accesses external providers strictly through `ToolRegistry` (provider-agnostic). Does not write scene plans or scripts.

### 2.3 Planning Agent
- **Responsibility**: Transforms research findings into a visual and narrative scene production plan.
- **Inputs**: `ResearchResult`
- **Outputs**: `VideoPlan` (containing narrative structure, scene breakdowns, duration targets, visual and audio goals).
- **Constraint**: Does not write final narration text or search external sources.

### 2.4 Script Agent
- **Responsibility**: Generates final narration grounded in research facts and structured by the production plan.
- **Inputs**: `ResearchResult`, `VideoPlan`
- **Outputs**: `Script` (containing scene narrations, emphasis points, transitions, total duration).
- **Constraint**: Must strictly adhere to facts present in `ResearchResult`.

### 2.5 Storyboard Agent *(Phase 2)*
- **Responsibility**: Creates a structured visual production blueprint from the completed research, plan, and script.
- **Inputs**: `ResearchResult`, `VideoPlan`, `Script`
- **Outputs**: `Storyboard` (containing per-scene visual type, description, motion, camera, on-screen text, assets required, renderer hint).
- **Answers the question**: *"What should the viewer see while the narration is happening?"*
- **Constraint**: Does NOT generate images, video, audio, or call any rendering tool. Does NOT rewrite narration. Does NOT invent factual claims. The Storyboard is a blueprint — not a rendered artifact.

---

## 3. Responsibility Boundary Table

| Agent | Output | Answers |
|---|---|---|
| Research Agent | `ResearchResult` | *"What are the facts and sources?"* |
| Planning Agent | `VideoPlan` | *"What is the purpose and structure of each scene?"* |
| Script Agent | `Script` | *"What should be narrated?"* |
| Storyboard Agent | `Storyboard` | *"What should the viewer see while that narration happens?"* |

> **Future Timeline Agent** → *"How do narration, visuals, subtitles, music, and transitions synchronize?"*

The Storyboard is the final output of Phase 2. It is consumed as input by the future Asset Agent (Phase 3) and Timeline Agent (Phase 4).

---

## 4. Shared Pydantic State Schema

All agents communicate exclusively through a central, strongly typed `VideoProjectState`.

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                             VideoProjectState                               │
├─────────────────────────────────────────────────────────────────────────────┤
│ project_id         : str                                                    │
│ user_request       : str                                                    │
│ project_config     : ProjectConfig                                          │
│ current_stage      : ProjectStage                                           │
│ research           : Optional[ResearchResult]                               │
│ plan               : Optional[VideoPlan]                                    │
│ script             : Optional[Script]                                       │
│ storyboard         : Optional[Storyboard]            ← Phase 2             │
│ execution_metadata : List[AgentExecutionMetadata]                           │
│ errors             : List[AgentError]                                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 4.1 State Evolution Flow

```text
Initial State
{
    "user_request": "Explain how black holes form"
}
       ↓
Research Agent
{
    "research": ResearchResult(
        topic="Black Holes",
        sources=[ResearchSource(title="Black Hole - Wikipedia", url="...")],
        facts=[ResearchFact(claim="Singularity forms when star collapses", sources=["..."])]
    )
}
       ↓
Planning Agent
{
    "plan": VideoPlan(
        objective="Explain black hole formation",
        scenes=[ScenePlan(scene_id=1, purpose="Hook", visual_goal="Collapse animation")]
    )
}
       ↓
Script Agent
{
    "script": Script(
        scenes=[ScriptScene(scene_id=1, narration="At the end of a massive star's life...")]
    )
}
       ↓
Storyboard Agent
{
    "storyboard": Storyboard(
        project_id="proj-abc123",
        total_duration=190.0,          ← Python-derived: sum(scene.duration)
        scenes=[StoryboardScene(
            scene_id=1,                ← Matches ScriptScene.scene_id exactly
            narration_reference="At the end of a massive star's life...",
            visual_goal="Show a collapsing star",
            visual_type="scientific_animation",
            motion="Star contracts toward a central point",
            camera="Zoom in from galaxy scale to star scale",
            on_screen_text=["STELLAR COLLAPSE"],
            duration=32.0,             ← LLM-generated; ScriptScene.estimated_duration used as reference
            transition="crossfade",
            required_assets=[AssetRequirement(
                asset_type="animation",
                description="Scientific animation of a star collapsing into a black hole",
                keywords=["star", "collapse", "black hole", "animation"]
            )],
            renderer_hint="manim"      ← Hint only; not executed in Phase 2
        )]
    )
}
       ↓
END
```

---

## 5. Storyboard Design Contracts

### 5.1 Scene ID Invariant

Scene IDs are stable identifiers that link `VideoPlan → Script → Storyboard`:

```
ScenePlan.scene_id  ==  ScriptScene.scene_id  ==  StoryboardScene.scene_id
```

The StoryboardAgent performs **strict deterministic validation** (pure Python, no LLM) before accepting any storyboard output:

| Rule | Failure Behavior |
|---|---|
| All scene IDs must be unique | `ValueError` → retry |
| Storyboard `scene_id` set must **exactly equal** Script `scene_id` set | `ValueError` → retry |
| All `scene.duration > 0` | `ValueError` → retry |
| All `scene.visual_goal` non-empty | `ValueError` → retry |
| All `scene.visual_type` valid enum | `ValueError` → retry |
| All `asset.description` non-empty | `ValueError` → retry |

### 5.2 Duration Architecture

```text
ScriptScene.estimated_duration  →  narration timing reference (provided to LLM as target)
StoryboardScene.duration        →  visual pacing target (LLM-generated, must be > 0)
Storyboard.total_duration       →  ALWAYS derived by Python: sum(scene.duration for scene in scenes)
Future Timeline Agent           →  final sync (narration + visuals + subtitles + music)
```

`total_duration` is **never requested from the LLM**. It is always computed by application code after validation.

### 5.3 RendererHint Is a Suggestion Only

`StoryboardScene.renderer_hint` (`remotion | hyperframes | manim | ffmpeg | none`) is a creative suggestion placed in the blueprint. It is **not an execution decision**. No rendering tool is called in Phase 2.

---

## 6. Tool Architecture & Registry

Tools execute deterministic operations (e.g. HTTP fetches, API calls). Agents decide *what* to do; Tools perform the *action*.

```text
Research Agent
      │
      ▼ (capability="research")
ToolRegistry
      │
      ├── WikipediaTool (Phase 1)
      ├── DuckDuckGoTool (Future)
      ├── ArxivTool (Future)
      └── NASATool (Future)
```

- **BaseTool Contract**: Exposes `name`, `description`, `capabilities`, `input_schema`, `output_schema`, and `execute()`.
- **WikipediaTool**: Uses `requests.Session` to hit Wikipedia REST API endpoints (`/page/summary/` and search API). Returns structured `ResearchSource` data without dedicated SDKs.

---

## 7. LLM Abstraction (`get_llm`)

```text
Agent / Code
     │
     ▼
 get_llm()
     │
     ├── Ollama (Local Default, model e.g. Qwen3)
     ├── Cloud APIs (OpenAI, Anthropic, Gemini, Groq, OpenRouter)
     └── MockLLM (pytest ONLY)
```

- **Configuration Driven**: Configured via `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `OLLAMA_BASE_URL`.
- **Real Run Protection**: If Ollama or the cloud endpoint is unreachable during CLI runs, execution fails clearly with a diagnostic error. `MockLLM` is restricted exclusively to pytest runs.

---

## 8. BaseAgent & Error Handling

`BaseAgent` encapsulates all cross-cutting infrastructure concerns:
- **Max Retries**: Up to 2 retries per agent stage on failure.
- **Execution Metadata**: Records `agent_name`, `stage`, `start_time`, `end_time`, `status`, `error`.
- **Structured Error Model**: Wraps errors into `AgentError`.

Concrete agents override only `_run_stage()` to execute domain prompts and parse structured outputs.

---

## 9. Persistence & Checkpointing

- **Repository Abstraction**: `ProjectRepository` defines `save_project`, `get_project`, `list_projects`, and `save_checkpoint`.
- **SQLite Implementation**: `SQLiteProjectRepository` serializes state JSON into SQLite database `projects/openstudio.db`.
- **Resuspendability**: LangGraph checkpointer allows restarting/resuming workflows from the last successful stage.

---

## 10. Future Architecture (Beyond Phase 2)

In future phases, the pipeline will expand to:

```text
Supervisor
  │
  ├── Research Agent      (Phase 1) ✅
  ├── Planning Agent      (Phase 1) ✅
  ├── Script Agent        (Phase 1) ✅
  ├── Storyboard Agent    (Phase 2) ✅
  ├── Asset Agent         (Phase 3 — future)
  ├── Timeline Agent      (Phase 4 — future)
  ├── Reviewer Agent      (Phase 5 — future)
  └── Publisher Agent     (Phase 6 — future)
          │
          ▼
    Render Engines
    (Remotion, HyperFrames, Manim, FFmpeg)
```

The future **Timeline Agent** will own final synchronization between narration timing, visual scene durations, subtitle tracks, music, and transitions — consuming the Storyboard as its primary input.
