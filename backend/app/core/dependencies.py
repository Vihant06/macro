from functools import lru_cache
import logging
import re
import requests
from fastapi import HTTPException
from langchain_nvidia_ai_endpoints import ChatNVIDIA
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableLambda
from app.core.config import settings
from app.agents.factories import build_workout_agent, build_nutrition_agent
from app.graph.workflow import build_graph
from app.graph.state import MealPlanPreview

logger = logging.getLogger(__name__)

def get_llm():
    if settings.model_provider == "openrouter":
        return ChatNVIDIA(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            model=settings.model_name,
            temperature=settings.model_temperature,
            max_tokens=2048,
            timeout=12,
            model_kwargs={"reasoning": {"enabled": False}},
        )

    return ChatNVIDIA(
        model=settings.model_name,
        temperature=settings.model_temperature,
        timeout=12,
    )


@lru_cache(maxsize=1)
def get_coach_models() -> tuple[BaseChatModel, ...]:
    models = []
    if settings.groq_api_key:
        models.append(ChatNVIDIA(
            base_url="https://api.groq.com/openai/v1",
            api_key=settings.groq_api_key,
            model="openai/gpt-oss-20b",
            temperature=settings.model_temperature,
            max_completion_tokens=4096,
            model_kwargs={"reasoning_effort": "low"},
            timeout=12,
        ))
    if settings.gemini_api_key:
        models.append(ChatNVIDIA(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key=settings.gemini_api_key,
            model="gemini-flash-lite-latest",
            temperature=settings.model_temperature,
            max_completion_tokens=2048,
            timeout=12,
        ))
    if settings.groq_api_key:
        models.append(ChatNVIDIA(
            base_url="https://api.groq.com/openai/v1",
            api_key=settings.groq_api_key,
            model="openai/gpt-oss-120b",
            temperature=settings.model_temperature,
            max_completion_tokens=4096,
            model_kwargs={"reasoning_effort": "low"},
            timeout=12,
        ))
    models.append(get_llm())
    return tuple(models)


def require_model_output(output):
    if output is None or (
        hasattr(output, "content") and (not output.content or not str(output.content).strip())
    ):
        raise ValueError("The provider returned an empty reply")
    if getattr(output, "response_metadata", {}).get("finish_reason") == "length":
        raise ValueError("The provider truncated its reply")
    return output


class CoachModel:
    def __init__(self, models: tuple[BaseChatModel, ...]):
        self.models = models
        self.text = self._with_fallbacks(models)

    def _with_fallbacks(self, chains):
        checked = [
            RunnableLambda(self._call_model(chain, model.model))
            for chain, model in zip(chains, self.models)
        ]
        return checked[0].with_fallbacks(checked[1:])

    @staticmethod
    def _call_model(chain, model_name):
        def call(messages, config):
            try:
                return require_model_output(chain.invoke(messages, config=config))
            except Exception as error:
                status = re.match(r"\[(\d{3})\]", str(error))
                logger.warning(
                    "Coach model %s failed: %s",
                    model_name, status[1] if status else type(error).__name__,
                )
                raise
        return call

    def invoke(self, messages):
        return self.text.invoke(messages)

    def with_structured_output(self, schema):
        chains = [BaseChatModel.with_structured_output(model, schema) for model in self.models]
        return self._with_fallbacks(chains)

def generate_gemini_meal_preview(instructions: str, request: str) -> MealPlanPreview:
    payload = {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"parts": [{"text": request}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": MealPlanPreview.model_json_schema(),
            "maxOutputTokens": 2048,
            "temperature": 0,
        },
    }
    for model in ("gemini-3.5-flash-lite", "gemini-flash-lite-latest"):
        try:
            response = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": settings.gemini_api_key},
                json=payload,
                timeout=(5, 20),
            )
        except (requests.Timeout, requests.ConnectionError):
            continue
        if response.status_code in {429, 500, 502, 503, 504}:
            continue
        if not response.ok:
            break
        try:
            parts = response.json()["candidates"][0]["content"]["parts"]
            return MealPlanPreview.model_validate_json("".join(part["text"] for part in parts))
        except (IndexError, KeyError, TypeError, ValueError):
            continue

    raise HTTPException(status_code=503, detail="The meal planner is temporarily busy. Please try again.")


@lru_cache(maxsize=128)
def get_graph_for_user(user_id: str):
    models = get_coach_models()
    primary, *fallbacks = models
    llm = CoachModel(models)
    workout_agent = build_workout_agent(primary, fallbacks=fallbacks)
    nutrition_agent = build_nutrition_agent(primary, user_id=user_id, fallbacks=fallbacks)

    def generate_preview(instructions: str, request: str) -> MealPlanPreview:
        if settings.gemini_api_key:
            try:
                return generate_gemini_meal_preview(instructions, request)
            except HTTPException:
                pass
        return llm.with_structured_output(MealPlanPreview).invoke([
            SystemMessage(content=instructions), HumanMessage(content=request),
        ])

    return build_graph(llm, workout_agent, nutrition_agent, generate_preview=generate_preview)
