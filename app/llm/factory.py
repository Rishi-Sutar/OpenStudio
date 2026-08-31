"""
OpenStudio LLM Factory Module
Provides unified LLM instantiation, structured output handling, and MockLLM for testing.
"""
import os
import json
import logging
from typing import Any, Type, TypeVar
from pydantic import BaseModel

from app.config import config as global_config

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class MockLLM:
    """Mock LLM runner strictly restricted to pytest test runs."""
    def __init__(self, model_name: str = "mock-model"):
        self.model_name = model_name
        self._provider = "mock"

    def with_structured_output(self, schema: Type[T], **kwargs: Any) -> "MockLLMStructured":
        return MockLLMStructured(schema)

    def invoke(self, prompt: str) -> str:
        return '{"status": "mocked"}'


class MockLLMStructured:
    def __init__(self, schema: Type[T]):
        self.schema = schema

    def invoke(self, prompt: str) -> Any:
        import re
        schema_name = self.schema.__name__
        if schema_name == "ResearchResult":
            from app.models.research import ResearchResult, ResearchFact, ResearchSource
            return ResearchResult(
                topic="Mock Topic",
                summary="Mock Summary",
                facts=[ResearchFact(claim="Mock claim", sources=["Mock Source"])],
                sources=[ResearchSource(title="Mock Source", url="http://example.com", retrieved_at="2026-08-12T00:00:00Z")]
            )
        elif schema_name == "VideoPlan":
            from app.models.planning import VideoPlan, ScenePlan
            return VideoPlan(
                objective="Mock Objective",
                target_audience="General",
                estimated_duration=60.0,
                narrative_structure="Intro-Body-Outro",
                scene_count=1,
                scenes=[ScenePlan(scene_id=1, purpose="Hook", estimated_duration=60.0, visual_goal="Mock Visual", narration_goal="Mock Narration")]
            )
        elif schema_name in ("ScriptSceneLLMOutput", "SingleSceneRevisionLLMOutput"):
            from app.models.script import ScriptSceneLLMOutput
            match_id = re.search(r"SCENE\s*ID:\s*(\d+)", prompt, re.IGNORECASE)
            scene_id = int(match_id.group(1)) if match_id else 1
            match_target = re.search(r"Target\s*(?:word\s*count)?:\s*(\d+)", prompt, re.IGNORECASE)
            target_wc = int(match_target.group(1)) if match_target else 150
            narration = " ".join(["mock"] * target_wc)
            return self.schema(
                scene_id=scene_id,
                narration=narration,
                key_message="Mock Key Message",
                emphasis="Clear",
                transition_hint=""
            )
        elif schema_name == "Script":
            from app.models.script import Script, ScriptScene
            match_wc = re.search(r"approximately (\d+) words", prompt, re.IGNORECASE)
            target_wc = int(match_wc.group(1)) if match_wc else 150
            narration = " ".join(["mock"] * target_wc)
            return Script(
                scenes=[ScriptScene(
                    scene_id=1,
                    narration=narration,
                    key_message="Mock Key Message",
                    emphasis="Clear",
                    transition_hint=""
                )]
            )
        elif schema_name == "Storyboard":
            from app.models.storyboard import (
                Storyboard, StoryboardScene,
                VisualType, TransitionType, RendererHint
            )
            return Storyboard(
                scenes=[StoryboardScene(
                    scene_id=1,
                    narration_reference="Mock narration text",
                    visual_goal="Show a visual representation of the topic",
                    visual_type=VisualType.DIAGRAM,
                    visual_description="A simplified diagram illustrating the core concept",
                    motion="Fade in diagram elements sequentially",
                    camera="Static wide shot",
                    on_screen_text=["KEY CONCEPT"],
                    duration=60.0,
                    transition=TransitionType.CROSSFADE,
                    renderer_hint=RendererHint.REMOTION
                )]
            )
        else:
            return self.schema.model_construct()


def get_llm(project_config: Any = None, is_testing: bool = False) -> Any:
    """
    Factory function returning the configured LLM client.
    Fails clearly if provider connection fails during normal CLI execution.
    """
    if is_testing or os.getenv("PYTEST_CURRENT_TEST"):
        return MockLLM()

    cfg = project_config or global_config
    provider = (cfg.llm_provider or "ollama").lower()
    model = cfg.llm_model or "qwen3"
    api_key = getattr(cfg, "llm_api_key", None) or os.getenv("LLM_API_KEY", os.getenv("OPENAI_API_KEY", ""))
    base_url = getattr(cfg, "ollama_base_url", None) or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    if provider == "ollama":
        try:
            import requests
            resp = requests.get(f"{base_url}/api/tags", timeout=3)
            if resp.status_code != 200:
                raise ConnectionError(f"Ollama server returned HTTP {resp.status_code}")
            try:
                from langchain_ollama import ChatOllama
                llm = ChatOllama(
                    model=model,
                    base_url=base_url,
                    temperature=0.7,
                )
                setattr(llm, "_provider", "ollama")
                return llm
            except Exception as e:
                raise RuntimeError(
                    f"Failed to initialize Ollama provider. Ensure 'langchain-ollama' is installed. Error: {e}"
                )
        except Exception as e:
            raise RuntimeError(
                f"Could not connect to Ollama at {base_url} with model '{model}'. "
                f"Ensure Ollama daemon is running locally ('ollama serve') and model is pulled ('ollama pull {model}'), "
                f"or set a cloud LLM provider (LLM_PROVIDER=openai/anthropic/google). Error: {e}"
            )

    elif provider in ("openai", "openrouter", "groq"):
        try:
            from langchain_openai import ChatOpenAI
            if provider == "groq":
                custom_base = base_url if (base_url and base_url != "http://localhost:11434") else "https://api.groq.com/openai/v1"
            elif provider == "openrouter":
                custom_base = base_url if (base_url and base_url != "http://localhost:11434") else "https://openrouter.ai/api/v1"
            else:
                custom_base = base_url if (base_url and base_url != "http://localhost:11434") else None

            if model and ((model.startswith('"') and model.endswith('"')) or (model.startswith("'") and model.endswith("'"))):
                model = model[1:-1].strip()

            llm = ChatOpenAI(
                model_name=model,
                api_key=api_key,
                base_url=custom_base,
                temperature=0.7,
            )
            setattr(llm, "_provider", provider)
            return llm
        except Exception as e:
            raise RuntimeError(f"Failed to initialize {provider.upper()} provider. Error: {e}")

    elif provider == "anthropic":
        try:
            from langchain_anthropic import ChatAnthropic
            llm = ChatAnthropic(
                model_name=model,
                api_key=api_key,
                temperature=0.7,
            )
            setattr(llm, "_provider", "anthropic")
            return llm
        except Exception as e:
            raise RuntimeError(f"Failed to initialize Anthropic provider. Error: {e}")

    elif provider == "google":
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            llm = ChatGoogleGenerativeAI(
                model=model,
                google_api_key=api_key,
                temperature=0.7,
            )
            setattr(llm, "_provider", "google")
            return llm
        except Exception as e:
            raise RuntimeError(f"Failed to initialize Google Gemini provider. Error: {e}")

    else:
        raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")


def invoke_structured(llm: Any, prompt: str, schema: Type[T]) -> T:
    """
    Invoke LLM with structured output schema validation.

    Optimized path for Groq:
      Directly invokes json_mode method when provider is groq, avoiding noisy 400 errors.
    """
    schema_json = json.dumps(schema.model_json_schema(), indent=2)
    field_names = list(schema.model_fields.keys()) if hasattr(schema, "model_fields") else []
    fields_hint = f"The JSON object MUST have these top-level keys: {field_names}." if field_names else ""

    augmented_prompt = (
        f"{prompt}\n\n"
        f"CRITICAL: Return ONLY a valid JSON object (not an array) matching the schema below.\n"
        f"{fields_hint}\n"
        f"Schema:\n```json\n{schema_json}\n```\n"
        f"Do NOT return a bare JSON array. Wrap all data inside a single top-level JSON object."
    )

    provider = getattr(llm, "_provider", "")
    base_url = str(getattr(llm, "base_url", ""))

    # If provider is Groq, jump directly to json_mode to avoid unsupported json_schema 400 errors
    if provider == "groq" or "groq.com" in base_url:
        if hasattr(llm, "with_structured_output"):
            try:
                structured_llm = llm.with_structured_output(schema, method="json_mode")
                res = structured_llm.invoke(augmented_prompt)
                if isinstance(res, schema):
                    return res
                elif isinstance(res, dict):
                    return schema.model_validate(res)
            except Exception as json_mode_err:
                logger.warning(f"Groq json_mode method failed: {json_mode_err}. Falling back to manual JSON parsing...")

    elif hasattr(llm, "with_structured_output"):
        try:
            structured_llm = llm.with_structured_output(schema)
            res = structured_llm.invoke(augmented_prompt)
            if isinstance(res, schema):
                return res
            elif isinstance(res, dict):
                return schema.model_validate(res)
        except Exception as struct_err:
            logger.warning(f"Default structured output method failed: {struct_err}. Falling back to json_mode...")
            try:
                structured_llm = llm.with_structured_output(schema, method="json_mode")
                res = structured_llm.invoke(augmented_prompt)
                if isinstance(res, schema):
                    return res
                elif isinstance(res, dict):
                    return schema.model_validate(res)
            except Exception as json_mode_err:
                logger.warning(f"json_mode method failed: {json_mode_err}. Falling back to manual JSON parsing...")

    # Manual prompt + parsing fallback
    raw_response = llm.invoke(augmented_prompt)
    content = raw_response.content if hasattr(raw_response, "content") else str(raw_response)

    if isinstance(content, list):
        content = " ".join([str(c) for c in content])

    # Strip markdown code fences
    if "```json" in content:
        content = content.split("```json")[1].split("```")[0].strip()
    elif "```" in content:
        content = content.split("```")[1].split("```")[0].strip()

    json_data = json.loads(content)

    # Recovery for bare-array JSON response
    if isinstance(json_data, list):
        list_field = _find_list_field(schema)
        if list_field:
            logger.warning(
                f"LLM returned a bare JSON array for schema '{schema.__name__}'. "
                f"Wrapping into {{\"{list_field}\": [...]}} and retrying validation."
            )
            json_data = {list_field: json_data}
        else:
            raise ValueError(
                f"LLM returned a JSON array but schema '{schema.__name__}' "
                f"has no identifiable list field to wrap it into."
            )

    return schema.model_validate(json_data)


def _find_list_field(schema: Type[BaseModel]) -> str | None:
    for field_name, field_info in schema.model_fields.items():
        annotation = field_info.annotation
        origin = getattr(annotation, "__origin__", None)
        if origin is list:
            return field_name
    return None
