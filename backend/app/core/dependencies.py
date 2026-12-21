from functools import lru_cache
import requests
from fastapi import HTTPException
from langchain_nvidia_ai_endpoints import ChatNVIDIA
from app.core.config import settings
from app.agents.factories import build_workout_agent, build_nutrition_agent
from app.graph.workflow import build_graph
from app.graph.state import MealPlanPreview

def get_llm():
    if settings.model_provider == "openrouter":
        return ChatNVIDIA(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            model=settings.model_name,
            temperature=settings.model_temperature,
            max_tokens=2048,
            model_kwargs={"reasoning": {"enabled": False}},
        )

    return ChatNVIDIA(
        model=settings.model_name,
        temperature=settings.model_temperature,
    )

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
    llm = get_llm()
    workout_agent = build_workout_agent(llm)
    nutrition_agent = build_nutrition_agent(llm, user_id=user_id)
    generate_preview = generate_gemini_meal_preview if settings.gemini_api_key else None
    return build_graph(llm, workout_agent, nutrition_agent, generate_preview=generate_preview)
