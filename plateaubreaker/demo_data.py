"""Realistic 12-week demo history in exact Hevy API shape.

Clearly labelled demo data: it exists so judges (and anyone without a
connected account) can see the full analysis. It is generated with a
fixed seed, never presented as a real user's training.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

END = datetime(2026, 12, 16, 18, 0, tzinfo=timezone.utc)

# exercise -> (start kg, weekly kg change, reps, plateau_from_week or None)
PLAN = {
    "Bench Press": (80.0, 1.25, 6, 5),        # progresses, then stuck
    "Squat": (100.0, 2.5, 5, None),           # progressing
    "Deadlift": (150.0, 0.0, 4, None),        # sliding lately (handled below)
    "Overhead Press": (47.5, 0.6, 7, 4),      # stuck early
    "Barbell Row": (70.0, 1.25, 8, None),     # progressing
    "Incline Dumbbell Press": (30.0, 0.5, 10, None),
    "Lat Pulldown": (65.0, 1.0, 10, None),
    "Romanian Deadlift": (90.0, 1.5, 8, None),
    "Lateral Raise": (12.0, 0.25, 14, None),
    "Barbell Curl": (35.0, 0.4, 10, None),
    "Triceps Pushdown": (32.5, 0.4, 12, None),
    "Calf Raise": (60.0, 1.0, 12, None),
}

DAYS = {  # weekday offsets inside a week for each exercise
    "Bench Press": (0, 3), "Overhead Press": (0,), "Triceps Pushdown": (0,),
    "Lateral Raise": (0, 3), "Incline Dumbbell Press": (3,),
    "Squat": (1,), "Romanian Deadlift": (1,), "Calf Raise": (1, 4),
    "Barbell Row": (2,), "Lat Pulldown": (2,), "Barbell Curl": (2, 4),
    "Deadlift": (4,),
}
TITLES = {0: "Push A", 1: "Legs", 2: "Pull", 3: "Push B", 4: "Posterior"}


def _weight(name, week, rng):
    start, step, reps, plateau = PLAN[name]
    effective = min(week, plateau) if plateau is not None else week
    w = start + step * effective
    if name == "Deadlift" and week >= 8:      # fatigue slide
        w -= (week - 7) * 2.5
    w += rng.choice([0, 0, 0, 2.5, -2.5]) if plateau is not None and week > plateau else 0
    return max(round(w / 2.5) * 2.5, 2.5)


def demo_workouts() -> list:
    rng = random.Random(66)
    workouts = []
    for week in range(12):
        monday = END - timedelta(weeks=11 - week, days=END.weekday())
        for offset, title in TITLES.items():
            day = monday + timedelta(days=offset)
            if day > END:
                continue
            exercises = []
            for name, days in DAYS.items():
                if offset not in days:
                    continue
                reps = PLAN[name][2]
                top_w = _weight(name, week, rng)
                sets = [{"type": "warmup", "weight_kg": round(top_w * 0.6 / 2.5) * 2.5,
                         "reps": 8, "rpe": None}]
                for i in range(3):
                    drop = 0 if i == 0 else rng.choice([0, 1, 1, 2])
                    sets.append({"type": "normal", "weight_kg": top_w,
                                 "reps": max(reps - drop, 1),
                                 "rpe": round(8 + i * 0.5, 1)})
                exercises.append({"title": name,
                                  "exercise_template_id": name.upper().replace(" ", "_"),
                                  "sets": sets})
            workouts.append({
                "id": f"demo-{week}-{offset}", "title": title,
                "start_time": day.replace(hour=18).isoformat().replace("+00:00", "Z"),
                "end_time": day.replace(hour=19, minute=15).isoformat().replace("+00:00", "Z"),
                "exercises": exercises})
    return sorted(workouts, key=lambda w: w["start_time"], reverse=True)
