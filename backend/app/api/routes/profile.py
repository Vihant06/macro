from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.core.auth import verify_jwt
from app.tools.nutrition_tools import get_supabase_client
from app.tools.nutrition_math import estimate_daily_targets

router = APIRouter()

COACH_PROFILE_FIELDS = (
    "age", "sex", "height_cm", "weight_kg", "body_fat", "activity_level",
    "fitness_goal", "dietary_preference", "experience_level", "training_days", "equipment",
)


def load_profile(supabase, user_id: str) -> dict:
    rows = supabase.table("profiles").select("*").eq("id", user_id).limit(1).execute().data
    return rows[0] if rows else {}


class ProfileSettings(BaseModel):
    age: int | None = Field(default=None, ge=18, le=120)
    sex: Literal["male", "female"] | None = None
    height_cm: float | None = Field(default=None, gt=0, le=300)
    weight_kg: float | None = Field(default=None, gt=0, le=700)
    body_fat: float | None = Field(default=None, gt=0, lt=100)
    activity_level: Literal["sedentary", "light", "moderate", "active", "very_active"] | None = None
    fitness_goal: Literal["lose_weight", "maintain", "gain_muscle"] | None = None
    dietary_preference: str | None = Field(default=None, max_length=250)
    recalculate: bool = False


@router.put("/settings")
def save_profile_settings(payload: ProfileSettings, user_id: str = Depends(verify_jwt)):
    data = payload.model_dump(exclude={"recalculate"})
    targets = None
    if payload.recalculate:
        required = ("age", "sex", "height_cm", "weight_kg", "activity_level", "fitness_goal")
        if any(data[field] is None for field in required):
            raise HTTPException(422, "Enter your age, sex for the calculator, height, weight, activity level, and goal.")
        try:
            targets = estimate_daily_targets(
                payload.age, payload.sex, payload.weight_kg, payload.height_cm,
                payload.activity_level, payload.fitness_goal,
            )
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
    try:
        supabase = get_supabase_client()
        supabase.rpc("macros_save_profile", {
            "p_user_id": user_id, "p_profile": data, "p_targets": targets,
        }).execute()
    except Exception:
        raise HTTPException(503, "Could not save your profile. Please try again.") from None
    return {"profile": data, "targets": targets}

class ProfilePayload(BaseModel):
    age: int | None = None
    sex: str | None = None
    weight_kg: float | None = None
    height_cm: float | None = None
    activity_level: str | None = None
    fitness_goal: str | None = None
    experience_level: str | None = None
    training_days: int | None = None
    equipment: list[str] | None = None
    dietary_preference: str | None = None

@router.get("")
def get_user_profile(user_id: str = Depends(verify_jwt)):
    try:
        supabase = get_supabase_client()
        profile = load_profile(supabase, user_id)
        return {"status": "success", "profile": profile}
    except Exception:
        raise HTTPException(503, "Could not load your profile. Please try again.") from None

@router.post("")
def update_user_profile(
    payload: ProfilePayload,
    user_id: str = Depends(verify_jwt)
):
    try:
        supabase = get_supabase_client()
        data = payload.model_dump(exclude_none=True)
        data["id"] = user_id
        res = (
            supabase.table("profiles")
            .upsert(data)
            .execute()
        )
        return {"status": "success", "profile": res.data[0] if res.data else data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
