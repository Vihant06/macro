import logging
from datetime import datetime, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from langchain_core.messages import AIMessage, HumanMessage

from app.core.auth import verify_jwt
from app.core.dependencies import get_graph_for_user
from app.api.routes.profile import COACH_PROFILE_FIELDS, load_profile
from app.tools.nutrition_tools import get_supabase_client
from app.graph.state import FIELD_QUESTIONS
from app.tools.nutrition_math import estimate_daily_targets

router = APIRouter()
logger = logging.getLogger(__name__)

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=12000, description="User query or message")
    thread_id: str | None = Field(default=None, description="Optional custom thread ID; defaults to user_id")
    conversation_id: UUID | None = None

class ChatResponse(BaseModel):
    response: str
    route: str | None = None
    guardrail_blocked: bool = False
    profile: dict | None = None
    missing_fields: list[str] | None = None


def run_chat(body: ChatRequest, user_id: str):
    thread_id = f"{user_id}:{body.thread_id}" if body.thread_id else user_id
    try:
        if body.conversation_id:
            return run_saved_chat(body, user_id)
        return get_graph_for_user(user_id).invoke(
            {"messages": [HumanMessage(content=body.message)]},
            config={"configurable": {"thread_id": thread_id}},
        )
    except HTTPException:
        raise
    except Exception as error:
        logger.warning("Coach request failed: %s", type(error).__name__)
        raise HTTPException(status_code=503, detail="The Coach is temporarily unavailable. Please try again.") from None


def run_saved_chat(body: ChatRequest, user_id: str):
    supabase = get_supabase_client()
    conversation_id = str(body.conversation_id)
    conversations = supabase.table("macros_coach_conversations")
    turns = supabase.table("macros_coach_turns")
    owner = {"id": conversation_id, "user_id": user_id}
    if not conversations.select("id").match(owner).execute().data:
        raise HTTPException(404, "Conversation not found.")

    history = (
        turns.select("prompt,reply,context").match({"conversation_id": conversation_id, "user_id": user_id})
        .not_.is_("reply", "null").order("created_at", desc=True).order("id", desc=True).limit(12).execute().data
    )
    profile = load_profile(supabase, user_id)
    context = (history[0].get("context") or {}) if history else {}
    saved_profile = {field: profile[field] for field in COACH_PROFILE_FIELDS if profile.get(field) is not None}
    state = {
        "profile": {**(context.get("profile") or {}), **saved_profile},
        "route": context.get("route"),
        "missing_fields": [field for field in context.get("missing_fields", []) if field not in saved_profile],
        "messages": [
            message for turn in reversed(history)
            for message in (HumanMessage(content=turn["prompt"]), AIMessage(content=turn["reply"]))
        ] + [HumanMessage(content=body.message)],
    }
    row = turns.insert({
        "conversation_id": conversation_id, "user_id": user_id, "prompt": body.message,
    }).execute().data[0]
    turn_owner = {"id": row["id"], "conversation_id": conversation_id, "user_id": user_id}
    try:
        conversations.update({"updated_at": datetime.now(timezone.utc).isoformat()}).match(owner).execute()
        quick_reply = saved_target_reply(body.message, supabase, user_id, state["profile"])
        result = (
            {**state, "route": "nutrition", "missing_fields": [], "messages": [AIMessage(content=quick_reply)]}
            if quick_reply else get_graph_for_user(user_id, stored_history=True).invoke(state)
        )
        last_message = result["messages"][-1]
        if not isinstance(last_message, AIMessage) or not isinstance(last_message.content, str) or not last_message.content.strip():
            raise HTTPException(502, "The Coach did not return a reply. Please try again.")
        turns.update({
            "reply": last_message.content,
            "context": {key: result[key] for key in ("profile", "route", "missing_fields") if key in result},
        }).match(turn_owner).execute()
    except Exception as error:
        detail = error.detail if isinstance(error, HTTPException) else "The Coach could not finish this reply. Please try again."
        try:
            turns.update({"error": detail}).match(turn_owner).execute()
        except Exception:
            logger.warning("Could not save the failed Coach turn")
        raise
    return result


def saved_target_reply(message: str, supabase, user_id: str, profile: dict) -> str | None:
    command = message.strip().lower().rstrip(".?!")
    if command not in {"my macro targets", "adjust my calories"}:
        return None
    if command == "my macro targets":
        today = datetime.now(timezone.utc).date().isoformat()
        rows = (
            supabase.table("nutrition_targets").select("calories,protein_g,carbs_g,fat_g")
            .eq("user_id", user_id).lte("target_date", today).order("target_date", desc=True)
            .limit(1).execute().data
        )
        if not rows:
            return "You don’t have saved macro targets yet. Open Profile and select Recalculate Macros to create them."
        heading, targets = "Your saved daily targets", rows[0]
    else:
        fields = ("age", "sex", "weight_kg", "height_cm", "activity_level", "fitness_goal")
        missing = [FIELD_QUESTIONS[field] for field in fields if profile.get(field) is None]
        if missing:
            return "To estimate your calorie target, add these missing details in Profile: " + ", ".join(missing) + "."
        try:
            targets = estimate_daily_targets(*(profile[field] for field in fields))
        except ValueError:
            return "Please review the values in Profile before recalculating your calorie target."
        heading = "Estimated daily targets from your saved profile"
    return (
        f"**{heading}**\n\n"
        f"{targets['calories']:g} kcal · {targets['protein_g']:g} g protein · "
        f"{targets['carbs_g']:g} g carbs · {targets['fat_g']:g} g fat"
        + ("\n\nSelect Recalculate Macros in Profile to save these estimates." if command == "adjust my calories" else "")
    )

@router.post("/chat", response_model=ChatResponse)
def chat_endpoint(
    body: ChatRequest,
    user_id: str = Depends(verify_jwt)
):
    result = run_chat(body, user_id)

    last_message = result.get("messages", [])[-1]
    content = getattr(last_message, "content", str(last_message))

    return ChatResponse(
        response=content,
        route=result.get("route"),
        guardrail_blocked=result.get("guardrail_blocked", False),
        profile=result.get("profile"),
        missing_fields=result.get("missing_fields")
    )

@router.post("/ai/chat")
def ai_coach_chat(
    body: ChatRequest,
    user_id: str = Depends(verify_jwt)
):
    """
    Adapter endpoint matching the frontend AICoach service interface.
    Returns { success: True, data: { text: ... } } envelope.
    """
    result = run_chat(body, user_id)

    last_message = result.get("messages", [])[-1]
    content = getattr(last_message, "content", str(last_message))
    if not isinstance(content, str) or not content.strip():
        raise HTTPException(status_code=502, detail="The Coach did not return a reply. Please try again.")

    return {
        "success": True,
        "data": {
            "text": content,
            "route": result.get("route"),
            "guardrail_blocked": result.get("guardrail_blocked", False),
            "profile": result.get("profile"),
            "missing_fields": result.get("missing_fields")
        }
    }
