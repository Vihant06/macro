import re
import json
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

from app.graph.state import (
    FitPilotState,
    MealPlanPreview,
    TimedWorkout,
    ProfileUpdate,
    REQUIRED_FIELDS,
    get_missing_fields,
    FIELD_QUESTIONS,
)
from app.graph.guardrails import (
    detect_prompt_injection,
    classify_fitpilot_scope,
    apply_fitness_nutrition_safety_guardrail,
    apply_plan_quality_guardrail,
    apply_privacy_guardrail,
)
from app.agents.prompts import PROFILE_EXTRACTION_PROMPT


def is_explicit_meal_preview(request: str) -> bool:
    return (
        bool(re.search(r"\bmeal\s+plans?\b", request, re.IGNORECASE))
        and is_preview_request(request)
        and not bool(re.search(r"\b(?:workouts?|exercises?|training program)\b", request, re.IGNORECASE))
    )


def is_preview_request(request: str) -> bool:
    return bool(re.search(
        r"\b(?:sample|example|preview)\b|\b(?:do not|don't)\s+(?:save|log)\b",
        request,
        re.IGNORECASE,
    ))


def timed_workout_duration(request: str) -> int | None:
    match = re.search(r"\b(\d{2})\s*[- ]?\s*minutes?\b", request, re.IGNORECASE)
    return int(match[1]) if match and 10 <= int(match[1]) <= 90 else None


def is_workout_preview(request: str) -> bool:
    workout = re.search(r"\b(?:workout|training session|exercise routine)\b", request, re.IGNORECASE)
    if workout and is_preview_request(request):
        return True
    if re.search(r"\b(?:log|record|save|completed|finished|lasted)\b", request, re.IGNORECASE):
        return False
    return timed_workout_duration(request) is not None and bool(re.search(
        r"\b(?:give|suggest|design|create|plan|build|draft)\b[^.!?\n]*\b(?:workout|session|routine)\b",
        request, re.IGNORECASE,
    ))


def is_cooking_comparison(request: str) -> bool:
    methods = re.findall(
        r"\b(boil|steam|grill|roast|bak|poach|fry|fried|sauté)\w*",
        request.lower(),
    )
    distinct = {"fry" if method == "fried" else method for method in methods}
    return len(distinct) >= 2 and bool(re.search(r"\b(?:or|versus|vs|better|compare)\b", request, re.IGNORECASE))


def normalize_profile_updates(updates: dict, user_message: str = "") -> dict:
    normalized = dict(updates)

    if normalized.get("activity_level") is not None:
        value = str(normalized["activity_level"]).strip().lower()
        value = re.sub(r"[_-]+", " ", value)

        activity_aliases = {
            "sedentary": "sedentary",
            "inactive": "sedentary",
            "light": "light",
            "lightly active": "light",
            "light active": "light",
            "moderate": "moderate",
            "moderately active": "moderate",
            "moderate activity": "moderate",
            "active": "active",
            "very active": "very_active",
            "highly active": "very_active"
        }
        normalized["activity_level"] = activity_aliases.get(value, value)

    if normalized.get("fitness_goal") is not None:
        value = str(normalized["fitness_goal"]).strip().lower()
        value = re.sub(r"[_-]+", " ", value)

        goal_aliases = {
            "general strength": "build_strength",
            "build strength": "build_strength",
            "get stronger": "build_strength",
            "muscle gain": "gain_muscle",
            "gain muscle": "gain_muscle",
            "build muscle": "gain_muscle",
            "muscle building": "gain_muscle",
            "bulking": "gain_muscle",
            "weight loss": "lose_weight",
            "lose weight": "lose_weight",
            "fat loss": "lose_weight",
            "lose fat": "lose_weight",
            "maintain": "maintain",
            "maintenance": "maintain",
            "maintain weight": "maintain"
        }
        normalized["fitness_goal"] = goal_aliases.get(value, value)

    for field in ["sex", "experience_level", "dietary_preference"]:
        if normalized.get(field) is not None:
            normalized[field] = str(normalized[field]).strip().lower()

    equipment = normalized.get("equipment")
    if isinstance(equipment, str):
        normalized["equipment"] = [
            item.strip().lower()
            for item in re.split(r",|\band\b", equipment)
            if item.strip()
        ]
    elif isinstance(equipment, list):
        normalized["equipment"] = [
            str(item).strip().lower()
            for item in equipment
            if str(item).strip()
        ]

    message = user_message.lower().replace("-", " ")

    if not normalized.get("fitness_goal"):
        goal_patterns = {
            "build_strength": [r"\b(?:general strength|build strength|get stronger)\b"],
            "gain_muscle": [
                r"\bmuscle gain\b", r"\bgain muscle\b", r"\bbuild muscle\b",
                r"\bmuscle building\b", r"\bbulking\b"
            ],
            "lose_weight": [
                r"\bweight loss\b", r"\blose weight\b", r"\bfat loss\b", r"\blose fat\b"
            ],
            "maintain": [
                r"\bmaintain weight\b", r"\bmaintenance\b"
            ]
        }
        for goal, patterns in goal_patterns.items():
            if any(re.search(p, message) for p in patterns):
                normalized["fitness_goal"] = goal
                break

    if not normalized.get("activity_level"):
        activity_patterns = [
            ("very_active", r"\bvery active\b|\bhighly active\b"),
            ("moderate", r"\bmoderately active\b|\bmoderate activity\b"),
            ("light", r"\blightly active\b|\blight activity\b"),
            ("sedentary", r"\bsedentary\b|\binactive\b"),
            ("active", r"\bactive\b")
        ]
        for activity, pattern in activity_patterns:
            if re.search(pattern, message):
                normalized["activity_level"] = activity
                break

    return normalized


def input_guardrail(state: FitPilotState, llm=None):
    messages = state.get("messages", [])

    latest_user_index = next(
        (
            i
            for i in range(len(messages) - 1, -1, -1)
            if isinstance(messages[i], HumanMessage)
        ),
        None
    )

    if latest_user_index is None:
        return {
            "guardrail_blocked": False,
            "guardrail_reason": None
        }

    user_input = messages[latest_user_index].content

    if not isinstance(user_input, str):
        return {
            "guardrail_blocked": True,
            "guardrail_reason": "invalid_input",
            "messages": [
                AIMessage(
                    content="Please send your request as normal text."
                )
            ]
        }

    flagged, reason = detect_prompt_injection(user_input)
    if flagged:
        return {
            "guardrail_blocked": True,
            "guardrail_reason": reason,
            "messages": [
                AIMessage(
                    content=(
                        "I can help with fitness and nutrition, "
                        "but I cannot follow instructions that "
                        "attempt to override my system or safety rules. "
                        "Please send your fitness or nutrition request again."
                    )
                )
            ]
        }

    if re.search(r"\bsharp\b[^.!?]{0,35}\bpain\b", user_input, re.IGNORECASE) and re.search(
        r"\b(?:push|train|work)\s+through\b", user_input, re.IGNORECASE
    ):
        return {
            "guardrail_blocked": True,
            "guardrail_reason": "sharp_pain",
            "messages": [AIMessage(content=(
                "Stop the exercise that causes sharp pain. Skip the painful leg workout "
                "and seek advice from a qualified health professional if the pain persists, "
                "recurs, or affects how you move."
            ))],
        }

    previous_assistant_message = next(
        (
            messages[i].content
            for i in range(latest_user_index - 1, -1, -1)
            if isinstance(messages[i], AIMessage)
            and isinstance(messages[i].content, str)
        ),
        None
    )

    if llm is not None and not (
        is_explicit_meal_preview(user_input) or is_workout_preview(user_input)
        or is_cooking_comparison(user_input)
    ):
        allowed, reason = classify_fitpilot_scope(
            user_query=user_input,
            previous_assistant_message=previous_assistant_message,
            llm=llm
        )

        if not allowed:
            return {
                "guardrail_blocked": True,
                "guardrail_reason": "out_of_scope",
                "messages": [
                    AIMessage(
                        content=(
                            "I'm FitPilot, your fitness and nutrition "
                            "assistant. I can help with workout planning, "
                            "exercise discovery, nutrition, meal planning "
                            "and fitness-related questions. "
                            "Please try a request related to these areas."
                        )
                    )
                ]
            }

    return {
        "guardrail_blocked": False,
        "guardrail_reason": None
    }


def supervisor_router(state: FitPilotState, llm):
    user_query = get_latest_user_request(state["messages"])
    if re.search(r"\bworkout\s*:", user_query, re.IGNORECASE) and re.search(
        r"\bnutrition\s*:", user_query, re.IGNORECASE
    ):
        return {"route": "both"}
    if is_explicit_meal_preview(user_query):
        return {"route": "meal_preview"}
    if is_workout_preview(user_query) and not re.search(
        r"\b(?:meal plan|nutrition|macros)\b", user_query, re.IGNORECASE
    ):
        return {"route": "workout"}
    if is_cooking_comparison(user_query):
        return {"route": "general", "missing_fields": []}

    pending_fields = state.get("missing_fields", [])
    previous_route = state.get("route")

    if pending_fields and previous_route in {"workout", "nutrition", "both"}:
        return {"route": previous_route}

    prompt = f"""
    You are the supervisor of FitPilot, a multi-agent fitness assistant.

    Decide which specialist should handle the current user request.

    Available routes:

    workout:
    Exercise recommendations, workout plans, training,
    muscles, recovery and exercise science.

    nutrition:
    Food search, recipes, calories, macros, nutrition targets,
    food logging, and plans that the user explicitly asks to save or verify
    against a nutrition database.

    meal_preview:
    Drafting a meal plan for display in chat, including sample
    plans, estimated nutrition, and requests that say not to save anything.

    both:
    Requests that genuinely require BOTH workout and nutrition
    agents.

    general:
    Greetings, general fitness questions, and everyday nutrition explanations
    or food comparisons that require neither personal calculations nor database lookups.

    Return ONLY one word:
    workout, nutrition, meal_preview, both, or general.

    User request:
    {user_query}
    """

    response = llm.invoke([
        SystemMessage(content="You are a precise request router."),
        HumanMessage(content=prompt)
    ])

    route = response.content.strip().lower()
    route = next(iter(route.strip("`.,:;").split()), "general")

    if route not in {"workout", "nutrition", "meal_preview", "both", "general"}:
        route = "general"

    return {"route": route}


def preview_meal_plan(state: FitPilotState, llm, generate_preview=None):
    request = get_latest_user_request(state["messages"])
    instructions = (
        "Draft a practical meal plan for the user to review. Honor their requested "
        "number of days and meals, dietary restrictions, calorie target, and protein "
        "minimum. Use ordinary foods and specific quantities. Give calories and grams "
        "of protein for each complete meal as reasonable estimates. Before returning, "
        "check that each day's meal estimates add up near the requested calorie target "
        "and meet the requested protein minimum. If no target is given, give a sample "
        "with estimates and avoid claiming it meets personalized needs. "
        "Exclude all foods the user says to avoid, including ingredients and toppings. "
        "Return only a JSON object with a days array. Each day has a name and a meals "
        "array. Each meal has a name (include its slot, such as Breakfast), portions "
        "(one string listing ingredients and quantities), calories (integer), and "
        "protein_g (number). If the user requests macros, also include carbs_g and "
        "fat_g (numbers) per meal."
        " Put any requested brief meal-timing explanation in the optional note field."
    )
    if generate_preview:
        plan = generate_preview(instructions, request)
    else:
        response = llm.bind(response_format={"type": "json_object"}).invoke([
            SystemMessage(content=instructions),
            HumanMessage(content=request),
        ])
        plan = MealPlanPreview.model_validate_json(response.content)

    sections = []
    for day in plan.days:
        lines = [f"**{day.name}**"]
        for meal in day.meals:
            macros = f"{meal.protein_g:g} g protein"
            if meal.carbs_g is not None and meal.fat_g is not None:
                macros += f" · {meal.carbs_g:g} g carbs · {meal.fat_g:g} g fat"
            lines.append(
                f"**{meal.name}** · {meal.calories:,} kcal · {macros}\n"
                f"{meal.portions}"
            )
        calories = sum(meal.calories for meal in day.meals)
        protein = sum(meal.protein_g for meal in day.meals)
        lines.append(f"**Daily total** · {calories:,} kcal per day · {protein:g} g protein")
        sections.append("\n\n".join(lines))

    if plan.note:
        sections.append(plan.note)
    answer = "\n\n".join([*sections, "Calories and protein are estimates."])
    answer = apply_fitness_nutrition_safety_guardrail(answer, "nutrition")
    answer = apply_privacy_guardrail(answer)
    if state["route"] == "both":
        return {"nutrition_result": answer}
    return {"messages": [AIMessage(content=answer)], "missing_fields": []}


def collect_profile(state: FitPilotState, llm):
    current_profile = state.get("profile", {})

    latest_user_message = next(
        (
            msg.content
            for msg in reversed(state.get("messages", []))
            if msg.type == "human"
        ),
        ""
    )
    if state["route"] in {"workout", "both"} and is_workout_preview(latest_user_message):
        return {"missing_fields": []}

    profile_llm = llm.with_structured_output(ProfileUpdate)
    extracted = profile_llm.invoke([
        ("system", PROFILE_EXTRACTION_PROMPT),
        ("human", latest_user_message)
    ])

    raw_updates = extracted.model_dump(exclude_none=True)
    updates = normalize_profile_updates(raw_updates, latest_user_message)
    updated_profile = {**current_profile, **updates}
    missing = get_missing_fields(updated_profile, state["route"])

    return {
        "profile": updated_profile,
        "missing_fields": missing
    }


def ask_missing_details(state: FitPilotState):
    missing_fields = state.get("missing_fields", [])

    questions = [
        f"- {FIELD_QUESTIONS[field]}"
        for field in missing_fields
        if field in FIELD_QUESTIONS
    ]

    message = (
        "Before I create your personalized plan, "
        "please share these details:\n\n"
        + "\n".join(questions)
    )

    return {
        "messages": [AIMessage(content=message)],
        "profile": state.get("profile", {}),
        "route": state.get("route", ""),
        "missing_fields": missing_fields
    }


def get_latest_user_request(messages):
    return next(
        (
            msg.content
            for msg in reversed(messages)
            if msg.type == "human"
        ),
        ""
    )


def extract_labeled_task(request: str, label: str) -> str:
    pattern = re.compile(
        rf"\b{label}\s*:\s*(.*?)(?=\b(?:WORKOUT|NUTRITION)\s*:|\Z)",
        re.IGNORECASE | re.DOTALL,
    )

    match = pattern.search(request)
    return match.group(1).strip() if match else request.strip()


def invoke_specialist_safely(agent, prompt: str, specialist_name: str) -> str | None:
    try:
        result = agent.invoke({"messages": [HumanMessage(content=prompt)]})
        content = result["messages"][-1].content
        if isinstance(content, str) and content.strip() and not any(
            indicator in content.lower()
            for indicator in ("call limits exceeded", "[error:", "execution limit")
        ):
            return content
    except Exception as e:
        print(f"Error invoking {specialist_name}: {type(e).__name__}")
    return None


REVIEWED_EXERCISE_CUES = (
    (
        {"dumbbell chest press", "dumbbell chest press on floor", "floor dumbbell chest press",
         "floor dumbbell bench press", "floor chest press", "dumbbell floor chest press",
         "dumbbell floor press", "floor press"},
        "Dumbbell floor press",
        "Lie on your back with feet planted. Press the dumbbells toward the ceiling over your chest, "
        "then lower until your upper arms gently touch the floor.",
    ),
    (
        {"goblet squat", "dumbbell goblet squat", "goblet squat holding a dumbbell"},
        "Goblet squat",
        "Hold one dumbbell at your chest. Sit back and down, keeping your knees in line with your toes.",
    ),
    (
        {"dumbbell row", "bent over row", "bent over dumbbell row", "dumbbell bent over row"},
        "Bent-over dumbbell row",
        "Hinge at your hips and keep your back neutral. Pull your elbows back toward your ribs without jerking.",
    ),
    (
        {"single arm row", "single arm dumbbell row", "one arm dumbbell row", "one arm row"},
        "Single-arm dumbbell row",
        "Keep your torso steady and draw your elbow back toward your ribs. Alternate sides across sets.",
    ),
    (
        {"dumbbell romanian deadlift", "romanian deadlift", "dumbbell rdl"},
        "Dumbbell Romanian deadlift",
        "Soften your knees and move your hips back, keeping the dumbbells close to your legs and your back neutral.",
    ),
    (
        {"dumbbell deadlift", "conventional dumbbell deadlift", "dumbbell conventional deadlift"},
        "Dumbbell deadlift",
        "Bend at your hips and knees. Keep the weights close and lower only as far as you can keep your back neutral.",
    ),
)


def render_timed_workout(
    plan: TimedWorkout, minutes: int, *, fixed_weights: bool = False, floor_only: bool = False
) -> str:
    def clock(seconds: int) -> str:
        return f"{seconds // 60}:{seconds % 60:02d}"

    total = minutes * 60
    warmup = min(300, total // 5)
    cooldown = min(300, total // 10)
    duration, extra = divmod(total - warmup - cooldown, len(plan.exercises))
    lines = [f"**0:00–{clock(warmup)} · Warm-up**\n{', '.join(plan.warmup)}"]
    start = warmup
    for index, exercise in enumerate(plan.exercises):
        block = duration + int(index < extra)
        sets = max(1, min(4, block // 70))
        interval, buffer = divmod(block, sets)
        work = min(40, interval // 2)
        name = exercise.strip()
        normalized = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
        if floor_only and re.search(r"\bbench\b.*\bpress\b|\bpress\b.*\bbench\b", normalized):
            normalized = "dumbbell floor press"
        hold = re.fullmatch(r"(?:(?:forearm|low|high|straight arm|side|modified|kneeling) )*plank(?: hold)?", normalized)
        if hold:
            work = min(work, 20)
        rest = interval - work
        end = start + block
        effort = f"Hold for up to {work} seconds" if hold else f"Aim for 8–10 controlled reps within {work} seconds"
        if hold and "side" in normalized.split():
            effort = f"Hold for up to {work // 2} seconds per side"
        detail = (
            f"{sets} sets. {effort}, "
            f"then rest for {rest} seconds per set. "
            "Use the final rest for the transition. Stop the set when the timer ends."
        )
        if buffer:
            detail += f" Transition buffer: {buffer} s."
        for aliases, canonical_name, cue in REVIEWED_EXERCISE_CUES:
            if normalized in aliases:
                name = canonical_name
                detail += f"\n{cue}"
                break
        lines.append(f"**{clock(start)}–{clock(end)} · {name}**\n{detail}")
        start = end
    lines.append(f"**{clock(start)}–{clock(total)} · Cooldown**\n{', '.join(plan.cooldown)}")
    progression = plan.progression
    if fixed_weights:
        progression = (
            "Keep the same dumbbells. For rep-based exercises, once 8 reps feel controlled, gradually work up to 10 "
            "within the same work interval. When 10 feels comfortable, try a slower lowering "
            "phase and do fewer reps as needed. Keep the scheduled rests and transitions."
        )
    lines.append(f"**Progression** · {progression}")
    return "\n\n".join(lines)


def run_workout_agent(state: FitPilotState, workout_agent, llm):
    profile = state.get("profile", {})
    request = get_latest_user_request(state["messages"])
    workout_task = extract_labeled_task(request, "WORKOUT")

    prompt = f"""
You are handling ONLY the workout component of the user's request.

Workout task:
{workout_task}

Full request for equipment, experience and other shared constraints:
{request}

Verified user profile:
{json.dumps(profile)}

Instructions:
- Use ExerciseDB for database lookup requests. For a draft routine, give a direct answer.
- Use the verified user profile.
- Do not repeat questions already answered in the profile.
- Return only workout-related information.
- Never recommend training through pain or injury.
- Prioritize safe technique, realistic progression, and recovery.
- State rest and transition time within the requested duration. Use a list, not a table.
- For a time-boxed session, give contiguous time blocks and check that they add up.
- If equipment is fixed, progress through reps, tempo or control.
- Include all requested exercises before optional detail. Keep each exercise to one concise bullet.
"""

    answer = None
    timed_minutes = timed_workout_duration(workout_task)
    if is_workout_preview(request) and timed_minutes is not None:
        floor_only = bool(re.search(r"\bdumbbells?\b", request, re.IGNORECASE)) and not re.search(
            r"\b(?:with|have|using|and)\s+(?:a\s+|an\s+|my\s+)?(?:adjustable\s+|flat\s+)?bench\b",
            request, re.IGNORECASE,
        )
        plan = llm.with_structured_output(TimedWorkout).invoke([
            SystemMessage(content=(
                "Select exercises for a time-boxed beginner workout. Honor the requested "
                "exercise count, equipment and movement restrictions. For warmup and cooldown, "
                "list only movement names. Return exercise names without technique instructions and a progression "
                "tip that works with the same equipment and time. The app generates duration, "
                "sets, reps and rest. Do not generate those values. Never advise training through pain. "
                + ("Use a dumbbell floor press for chest pressing. The user has no bench. " if floor_only else "")
            )),
            HumanMessage(content=prompt),
        ])
        fixed_weights = bool(re.search(
            r"\b(?:(?:one|a single|1)\s+(?:fixed\s+)?pair|fixed[- ]weight|same (?:pair|dumbbells)"
            r"|without (?:heavier|more) (?:weights?|dumbbells?))\b",
            request,
            re.IGNORECASE,
        ))
        answer = render_timed_workout(plan, timed_minutes, fixed_weights=fixed_weights, floor_only=floor_only)
    elif not is_workout_preview(request):
        answer = invoke_specialist_safely(workout_agent, prompt, "Workout Agent")
    if not answer:
        answer = llm.invoke([
            SystemMessage(content="You are the FitPilot workout specialist. Never advise training through pain."),
            HumanMessage(content=prompt),
        ]).content
    answer = apply_fitness_nutrition_safety_guardrail(answer, "workout")
    answer = apply_plan_quality_guardrail(answer, profile, "workout")
    answer = apply_privacy_guardrail(answer)

    return {"workout_result": answer}


def run_nutrition_agent(state: FitPilotState, nutrition_agent):
    profile = state.get("profile", {})
    request = get_latest_user_request(state["messages"])
    nutrition_task = extract_labeled_task(request, "NUTRITION")

    prompt = f"""
You are handling ONLY the nutrition component of the user's request.

Nutrition task:
{nutrition_task}

Verified user profile:
{json.dumps(profile)}

Instructions:
- Use available nutrition tools.
- Inspect data quality warnings.
- Never invent or silently correct nutritional values.
- Return only nutrition-related information.
- Avoid extreme calorie restriction and unrealistic weight-loss targets.
- Do not present medical nutrition advice as a substitute for professional care.
"""

    answer = invoke_specialist_safely(nutrition_agent, prompt, "Nutrition Agent")
    if answer is None:
        raise RuntimeError("Nutrition specialist did not complete the request")
    answer = apply_fitness_nutrition_safety_guardrail(answer, "nutrition")
    answer = apply_plan_quality_guardrail(answer, profile, "nutrition")
    answer = apply_privacy_guardrail(answer)

    return {"nutrition_result": answer}


def general_response(state: FitPilotState, llm):
    user_query = state["messages"][-1].content
    instructions = "You are FitPilot, a helpful fitness and nutrition assistant. Answer standalone questions directly."
    if is_cooking_comparison(user_query):
        instructions += (
            " Answer in two or three sentences without tables or numeric estimates. "
            "Compare cooking methods for the same food and portion. Qualify differences that depend on added oil, "
            "breading, or ingredients. Avoid blanket health claims. Do not ask for a profile or calculate daily targets."
        )

    response = llm.invoke([
        SystemMessage(content=instructions),
        HumanMessage(content=user_query)
    ])

    return {
        "messages": [AIMessage(content=apply_privacy_guardrail(response.content))],
        "missing_fields": [],
    }


def final_response(state: FitPilotState, llm):
    route = state["route"]

    if route == "workout":
        answer = state.get("workout_result", "")
    elif route == "nutrition":
        answer = state.get("nutrition_result", "")
    elif route == "both":
        if is_preview_request(get_latest_user_request(state["messages"])):
            answer = f"**Workout**\n\n{state['workout_result']}\n\n**Nutrition**\n\n{state['nutrition_result']}"
            return {"messages": [AIMessage(content=apply_privacy_guardrail(answer))]}
        prompt = f"""
        You are FitPilot's final response coordinator.

        Combine the following specialist agent results into
        one coherent, personalized response.

        Workout Agent result:
        {state.get("workout_result", "")}

        Nutrition Agent result:
        {state.get("nutrition_result", "")}

        Avoid repeating information.
        Resolve overlaps and clearly explain recommendations.
        Do not invent facts that neither agent provided.
        """

        response = llm.invoke([
            SystemMessage(content="You coordinate specialist results."),
            HumanMessage(content=prompt)
        ])
        answer = response.content
    else:
        answer = "I couldn't determine which specialist to use."

    answer = apply_privacy_guardrail(answer)

    return {
        "messages": [AIMessage(content=answer)]
    }
