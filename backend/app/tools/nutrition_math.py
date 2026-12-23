from datetime import date
from typing import Any

def calculate_nutrition_data(
    ingredients: list[dict[str, Any]],
    servings: int
) -> dict:
    if servings <= 0:
        raise ValueError("Servings must be greater than zero.")

    totals = {
        "calories": 0.0,
        "protein_g": 0.0,
        "carbs_g": 0.0,
        "fat_g": 0.0
    }

    required_fields = [
        "name",
        "quantity_g",
        "calories_per_100g",
        "protein_g_per_100g",
        "carbs_g_per_100g",
        "fat_g_per_100g"
    ]

    for ingredient in ingredients:
        missing = [
            field for field in required_fields
            if field not in ingredient
        ]

        if missing:
            raise ValueError(
                f"Missing fields for ingredient: {missing}"
            )

        quantity = float(ingredient["quantity_g"])

        if quantity < 0:
            raise ValueError("Ingredient quantity cannot be negative.")

        for nutrient in totals:
            source_value = float(
                ingredient[f"{nutrient if nutrient == 'calories' else nutrient}_per_100g"]
            )
            if source_value < 0:
                raise ValueError("Nutrient values cannot be negative.")

            totals[nutrient] += quantity / 100 * source_value

    per_serving = {
        key: round(value / servings, 2)
        for key, value in totals.items()
    }

    macro_calories = (
        totals["protein_g"] * 4
        + totals["carbs_g"] * 4
        + totals["fat_g"] * 9
    )

    discrepancy = (
        abs(totals["calories"] - macro_calories)
        / totals["calories"] * 100
        if totals["calories"] > 0 else 0
    )

    return {
        "total_recipe_nutrition": {
            key: round(value, 2)
            for key, value in totals.items()
        },
        "per_serving": per_serving,
        "macro_calories_estimate": round(
            macro_calories / servings, 2
        ),
        "calorie_discrepancy_percent": round(discrepancy, 2),
        "nutrition_warning": (
            "Calories and macros differ by more than 10%. "
            "Verify ingredient data and measurement basis."
            if discrepancy > 10 else None
        )
    }


def estimate_daily_targets(age, sex, weight_kg, height_cm, activity_level, goal, target_date=""):
    if age < 18:
        raise ValueError("This calculator is intended for adults.")

    if weight_kg <= 0 or height_cm <= 0:
        raise ValueError("Weight and height must be positive.")

    sex = str(sex).strip().lower()

    activity_text = (
        str(activity_level)
        .strip()
        .lower()
        .replace("-", "_")
        .replace(" ", "_")
    )

    activity_aliases = {
        "sedentary": "sedentary",
        "inactive": "sedentary",
        "light": "light",
        "lightly_active": "light",
        "mildly_active": "light",
        "moderate": "moderate",
        "moderately_active": "moderate",
        "moderate_activity": "moderate",
        "active": "active",
        "very_active": "very_active",
        "highly_active": "very_active",
        "extra_active": "very_active",
        "extremely_active": "very_active",
    }

    activity_level = activity_aliases.get(
        activity_text,
        activity_text
    )

    goal_text = (
        str(goal)
        .strip()
        .lower()
        .replace("-", "_")
        .replace(" ", "_")
    )

    goal_aliases = {
        "gain_muscle": "gain_muscle",
        "muscle_gain": "gain_muscle",
        "muscle_building": "gain_muscle",
        "build_muscle": "gain_muscle",
        "bulking": "gain_muscle",
        "lose_weight": "lose_weight",
        "weight_loss": "lose_weight",
        "fat_loss": "lose_weight",
        "cutting": "lose_weight",
        "maintain": "maintain",
        "maintenance": "maintain",
        "maintain_weight": "maintain",
    }

    goal = goal_aliases.get(goal_text, goal_text)

    if sex not in ["male", "female"]:
        raise ValueError("Sex must be male or female.")

    activity_factors = {
        "sedentary": 1.2,
        "light": 1.375,
        "moderate": 1.55,
        "active": 1.725,
        "very_active": 1.9
    }

    if activity_level not in activity_factors:
        raise ValueError("Invalid activity level.")

    if sex == "male":
        bmr = (
            10 * weight_kg
            + 6.25 * height_cm
            - 5 * age
            + 5
        )
    else:
        bmr = (
            10 * weight_kg
            + 6.25 * height_cm
            - 5 * age
            - 161
        )

    maintenance = bmr * activity_factors[activity_level]

    goal_adjustments = {
        "lose_weight": 0.85,
        "maintain": 1.0,
        "gain_muscle": 1.08
    }

    if goal not in goal_adjustments:
        raise ValueError(
            f"Invalid goal received: {goal!r}. Accepted values: {list(goal_adjustments.keys())}"
        )

    calories = maintenance * goal_adjustments[goal]
    protein = weight_kg * 1.6
    fat = weight_kg * 0.8
    carbs = (calories - protein * 4 - fat * 9) / 4

    if carbs < 0:
        raise ValueError(
            "The estimated calorie target is incompatible with these starting macro estimates."
        )

    if not target_date:
        target_date = date.today().isoformat()

    date.fromisoformat(target_date)

    targets = {
        "calories": round(calories),
        "protein_g": round(protein, 2),
        "carbs_g": round(carbs, 2),
        "fat_g": round(fat, 2)
    }

    return {"target_date": target_date, **targets, "bmr_calories": round(bmr),
            "maintenance_calories": round(maintenance), "goal": goal}
