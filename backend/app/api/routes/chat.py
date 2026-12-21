import logging
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from langchain_core.messages import HumanMessage

from app.core.auth import verify_jwt
from app.core.dependencies import get_graph_for_user

router = APIRouter()
logger = logging.getLogger(__name__)

class ChatRequest(BaseModel):
    message: str = Field(..., description="User query or message")
    thread_id: str | None = Field(default=None, description="Optional custom thread ID; defaults to user_id")

class ChatResponse(BaseModel):
    response: str
    route: str | None = None
    guardrail_blocked: bool = False
    profile: dict | None = None
    missing_fields: list[str] | None = None


def run_chat(body: ChatRequest, user_id: str):
    thread_id = f"{user_id}:{body.thread_id}" if body.thread_id else user_id
    try:
        return get_graph_for_user(user_id).invoke(
            {"messages": [HumanMessage(content=body.message)]},
            config={"configurable": {"thread_id": thread_id}},
        )
    except HTTPException:
        raise
    except Exception as error:
        logger.warning("Coach request failed: %s", type(error).__name__)
        raise HTTPException(status_code=503, detail="The Coach is temporarily unavailable. Please try again.") from None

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
