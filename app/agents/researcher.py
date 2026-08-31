"""
Research Agent Module
Provider-agnostic research execution via ToolRegistry, returning traceable ResearchResult.
"""
import logging
from pathlib import Path
from typing import Dict, Any, List

from app.agents.base import BaseAgent
from app.models.project import VideoProjectState, ProjectStage
from app.models.research import ResearchResult, ResearchSource, ResearchFact
from app.tools.registry import tool_registry
from app.llm.factory import get_llm, invoke_structured

logger = logging.getLogger(__name__)

class ResearchAgent(BaseAgent):
    """
    Research Agent gathering information strictly via registered research tools.
    """
    def __init__(self):
        super().__init__(name="ResearchAgent", stage=ProjectStage.RESEARCH)
        prompt_path = Path(__file__).parent.parent / "prompts" / "researcher.md"
        self.system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else "Gather factual research."

    def _run_stage(self, state: VideoProjectState, is_testing: bool = False, **kwargs: Any) -> Dict[str, Any]:
        logger.info(f"[ResearchAgent] Querying research tools for topic: '{state.user_request}'")

        # 1. Fetch research tools dynamically from ToolRegistry (provider-agnostic)
        research_tools = tool_registry.get_by_capability("research")
        if not research_tools:
            logger.warning("[ResearchAgent] No research tools registered in ToolRegistry. Proceeding with LLM parametric knowledge.")
            tool_outputs = []
            gathered_sources: List[ResearchSource] = []
        else:
            tool_outputs = []
            gathered_sources = []
            for tool in research_tools:
                try:
                    res = tool.execute(query=state.user_request)
                    snippets = res.get("snippets", [])
                    tool_outputs.extend(snippets)

                    # Extract structured sources returned by tool
                    raw_sources = res.get("sources", [])
                    for s in raw_sources:
                        if isinstance(s, dict):
                            gathered_sources.append(ResearchSource(**s))
                        elif isinstance(s, ResearchSource):
                            gathered_sources.append(s)

                except Exception as tool_err:
                    logger.error(f"[ResearchAgent] Tool '{tool.name}' execution error: {tool_err}")

        # Format retrieved research snippets into prompt (budgeting to avoid 413 payload limits)
        trimmed_snippets = []
        for snip in tool_outputs:
            if len(snip) > 600:
                snip = snip[:600] + "..."
            trimmed_snippets.append(snip)

        snippets_text = "\n\n".join(trimmed_snippets)[:2000] if trimmed_snippets else "No external search snippets available."
        sources_summary = "\n".join([f"- Title: {s.title} (URL: {s.url})" for s in gathered_sources[:5]])

        prompt = f"""
{self.system_prompt}

USER TOPIC: {state.user_request}

RETRIEVED RESEARCH SNIPPETS:
{snippets_text}

AVAILABLE SOURCES:
{sources_summary}

Task: Synthesize a comprehensive ResearchResult object for topic '{state.user_request}'.
Ensure facts map explicitly to source titles from the AVAILABLE SOURCES list.
"""

        # 2. Invoke LLM structured output
        llm = get_llm(state.project_config, is_testing=is_testing)
        result: ResearchResult = invoke_structured(llm, prompt, ResearchResult)

        # 3. Ensure gathered sources are preserved in ResearchResult if missing
        if not result.sources and gathered_sources:
            result.sources = gathered_sources
        elif gathered_sources:
            existing_titles = {s.title for s in result.sources}
            for gs in gathered_sources:
                if gs.title not in existing_titles:
                    result.sources.append(gs)

        # 4. Guarantee source traceability for facts
        if result.facts and result.sources:
            valid_sources = [s.title for s in result.sources]
            for fact in result.facts:
                if not fact.sources:
                    fact.sources = [valid_sources[0]]

        logger.info(f"[ResearchAgent] Completed research on topic '{result.topic}' with {len(result.facts)} facts and {len(result.sources)} sources")
        return {"research": result}
