"""PlateauBreaker analysis engine.

Reads Hevy-shaped workout data and answers three questions with numbers:
which lifts are progressing, which are stuck, and what to do next session.
Every recommendation carries its evidence so the lifter stays in control.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

# Weekly hard-set landmarks per muscle group (MEV..MAV style ranges,
# conservative starting points, not medical advice).
LANDMARKS = {
    "chest": (8, 16), "back": (10, 20), "quads": (8, 16),
    "hamstrings": (6, 14), "shoulders": (8, 18), "arms": (6, 16),
    "glutes": (6, 14), "calves": (6, 14),
}

MUSCLE = {
    "Bench Press": "chest", "Incline Dumbbell Press": "chest",
    "Barbell Row": "back", "Lat Pulldown": "back", "Deadlift": "hamstrings",
    "Squat": "quads", "Leg Press": "quads", "Romanian Deadlift": "hamstrings",
    "Overhead Press": "shoulders", "Lateral Raise": "shoulders",
    "Barbell Curl": "arms", "Triceps Pushdown": "arms",
    "Hip Thrust": "glutes", "Calf Raise": "calves",
}


def e1rm(weight_kg: float, reps: int) -> float:
    """Epley estimated one-rep max. Reps above 12 are capped: the
    formula stops being trustworthy there, and honesty beats precision."""
    reps = max(1, min(int(reps), 12))
    return weight_kg * (1 + reps / 30.0)


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


@dataclass
class LiftReport:
    exercise: str
    exercise_template_id: str
    muscle: str
    sessions: int
    span_days: int
    best_e1rm: float
    latest_e1rm: float
    slope_kg_week: float
    status: str  # progressing | plateau | regressing | insufficient
    top_set: dict
    evidence: list = field(default_factory=list)
    prescription: dict = field(default_factory=dict)
    series: list = field(default_factory=list)  # [{date, e1rm, top}]


def _slope(xs, ys):
    if len(xs) < 2:
        return 0.0
    mx, my = statistics.mean(xs), statistics.mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0


def analyse_lift(exercise: str, sessions: list,
                 exercise_template_id: str = "") -> LiftReport:
    """sessions: [(datetime, [sets])] oldest first, Hevy set shape."""
    points = []
    for when, sets in sessions:
        work = [s for s in sets if s.get("type", "normal") != "warmup"
                and s.get("weight_kg") and s.get("reps")]
        if not work:
            continue
        top = max(work, key=lambda s: e1rm(s["weight_kg"], s["reps"]))
        points.append({"date": when.date().isoformat(),
                       "e1rm": round(e1rm(top["weight_kg"], top["reps"]), 1),
                       "top": f'{top["weight_kg"]:g} kg x {top["reps"]}',
                       "_when": when, "_top": top})
    rep = LiftReport(exercise=exercise,
                     exercise_template_id=exercise_template_id,
                     muscle=MUSCLE.get(exercise, "other"),
                     sessions=len(points), span_days=0, best_e1rm=0.0,
                     latest_e1rm=0.0, slope_kg_week=0.0,
                     status="insufficient", top_set={})
    if not points:
        rep.evidence.append("No weighted working sets found.")
        return rep
    rep.series = [{k: p[k] for k in ("date", "e1rm", "top")} for p in points]
    rep.span_days = (points[-1]["_when"] - points[0]["_when"]).days
    rep.best_e1rm = max(p["e1rm"] for p in points)
    rep.latest_e1rm = points[-1]["e1rm"]
    rep.top_set = {"weight_kg": points[-1]["_top"]["weight_kg"],
                   "reps": points[-1]["_top"]["reps"]}
    recent = points[-6:]
    weeks = [(p["_when"] - recent[0]["_when"]).days / 7.0 for p in recent]
    rep.slope_kg_week = round(_slope(weeks, [p["e1rm"] for p in recent]), 2)

    if len(points) < 4 or rep.span_days < 21:
        rep.evidence.append(
            f"Only {len(points)} sessions over {rep.span_days} days - "
            "too early to call a trend. Keep logging.")
        rep.prescription = {"action": "keep_logging",
                            "detail": "Repeat the same top set and add a rep if you can."}
        return rep

    early_best = max(p["e1rm"] for p in points[:-3]) if len(points) > 3 else rep.best_e1rm
    gain = rep.latest_e1rm - early_best
    if rep.slope_kg_week >= 0.5:
        rep.status = "progressing"
    elif rep.slope_kg_week <= -0.5:
        rep.status = "regressing"
    else:
        rep.status = "plateau"
    rep.evidence.append(
        f"e1RM trend {rep.slope_kg_week:+.2f} kg/week over the last "
        f"{len(recent)} sessions ({recent[0]['date']} to {recent[-1]['date']}).")
    rep.evidence.append(
        f"Best e1RM {rep.best_e1rm:.1f} kg, latest {rep.latest_e1rm:.1f} kg "
        f"({gain:+.1f} kg vs your best before the last 3 sessions).")

    w, r = rep.top_set["weight_kg"], rep.top_set["reps"]
    if rep.status == "progressing":
        rep.prescription = {
            "action": "add_load",
            "detail": f"Double progression is working. Next session: {w + 2.5:g} kg "
                      f"for {max(r - 2, 3)}-{r} reps, or keep {w:g} kg and chase {r + 1} reps.",
            "next_weight_kg": w + 2.5}
    elif rep.status == "regressing":
        rep.prescription = {
            "action": "deload",
            "detail": f"Performance is sliding. Deload one week at {round(w * 0.9 / 2.5) * 2.5:g} kg "
                      "(about 10% lighter), same reps, then rebuild. Check sleep and food "
                      "before adding volume.",
            "next_weight_kg": round(w * 0.9 / 2.5) * 2.5}
    else:
        rep.prescription = {
            "action": "break_plateau",
            "detail": f"Stuck at {w:g} kg x {r} for {rep.span_days} days. Two levers: "
                      "(1) swap the variation for 3 weeks (close-grip / pause / incline "
                      "equivalent), or (2) keep the lift, drop to "
                      f"{round(w * 0.85 / 2.5) * 2.5:g} kg and build back with +2 reps per set. "
                      "Do not just add sets at the same weight - that is what produced the plateau.",
            "next_weight_kg": round(w * 0.85 / 2.5) * 2.5}
    return rep


def weekly_volume(workouts: list, now: datetime | None = None) -> list:
    """Average hard sets per muscle per week over the last 4 weeks."""
    now = now or max((_parse(w["start_time"]) for w in workouts),
                     default=datetime.now(timezone.utc))
    cutoff = now - timedelta(weeks=4)
    counts: dict = {}
    for w in workouts:
        if _parse(w["start_time"]) < cutoff:
            continue
        for ex in w.get("exercises", []):
            muscle = MUSCLE.get(ex.get("title", ""), "other")
            hard = sum(1 for s in ex.get("sets", [])
                       if s.get("type", "normal") != "warmup")
            counts[muscle] = counts.get(muscle, 0) + hard
    out = []
    for muscle, total in sorted(counts.items()):
        per_week = round(total / 4.0, 1)
        lo, hi = LANDMARKS.get(muscle, (6, 16))
        verdict = ("below" if per_week < lo else
                   "above" if per_week > hi else "in range")
        out.append({"muscle": muscle, "sets_per_week": per_week,
                    "landmark": [lo, hi], "verdict": verdict})
    return out


def analyse(workouts: list) -> dict:
    """Full report from Hevy-shaped workouts (newest first or any order)."""
    by_exercise: dict = {}
    template_ids: dict = {}
    for w in workouts:
        when = _parse(w["start_time"])
        for ex in w.get("exercises", []):
            name = ex.get("title", "?")
            by_exercise.setdefault(name, []).append(
                (when, ex.get("sets", [])))
            if ex.get("exercise_template_id"):
                template_ids[name] = ex["exercise_template_id"]
    lifts = []
    for name, sessions in by_exercise.items():
        sessions.sort(key=lambda s: s[0])
        lifts.append(analyse_lift(name, sessions, template_ids.get(name, "")))
    order = {"plateau": 0, "regressing": 1, "progressing": 2, "insufficient": 3}
    lifts.sort(key=lambda r: (order[r.status], -r.best_e1rm))
    volume = weekly_volume(workouts)
    stuck = [r.exercise for r in lifts if r.status == "plateau"]
    headline = (
        "No workouts in this Hevy account yet, so there is no trend to "
        "analyse. Approve a starter session to create your first routine, "
        "then log it in Hevy."
        if not workouts else
        f"{len(stuck)} lift(s) plateaued: {', '.join(stuck)}. "
        "The plan below changes the stimulus instead of adding junk volume."
        if stuck else
        "No plateaus detected. Keep progressive overload simple and logged.")
    return {"headline": headline,
            "lifts": [r.__dict__ for r in lifts],
            "volume": volume,
            "workouts_analysed": len(workouts)}


def routine_payload(report: dict, title: str = "PlateauBreaker - next session") -> dict:
    """Hevy POST /v1/routines body. Only sent after the user approves
    the plan in the UI - the agent never writes silently."""
    exercises = []
    for lift in report["lifts"]:
        p = lift.get("prescription") or {}
        if p.get("action") in (None, "keep_logging"):
            continue
        # Hevy requires the catalog template ID, never the display name.
        # Skip rather than invent an ID when history did not carry one.
        if not lift.get("exercise_template_id"):
            continue
        exercises.append({
            "exercise_template_id": lift["exercise_template_id"],
            "sets": [{"type": "normal",
                      "weight_kg": p.get("next_weight_kg"),
                      "reps": lift["top_set"].get("reps")} for _ in range(3)],
            "notes": p.get("detail", "")})
    return {"routine": {"title": title, "exercises": exercises}}


# Search terms for a first session when the account has no history.
# Matched against the live Hevy catalog; IDs are never hardcoded/invented.
STARTER_SEARCHES = (
    ("squat (barbell)", "squat"),
    ("bench press (barbell)", "bench press"),
    ("bent over row (barbell)", "barbell row", "bent over row"),
    ("romanian deadlift (barbell)", "romanian deadlift"),
    ("overhead press (barbell)", "overhead press"),
)


def starter_routine_payload(templates: list) -> dict:
    """First-session routine from real catalog templates.

    No weights are prescribed: with zero history any load would be a
    guess, so sets carry reps only and the note tells the lifter to
    pick a light weight they can log honestly.
    """
    by_title = {}
    for t in templates:
        title = (t.get("title") or "").strip().lower()
        if title and t.get("id"):
            by_title.setdefault(title, t["id"])
    exercises, used = [], set()
    for terms in STARTER_SEARCHES:
        template_id = next((by_title[t] for t in terms if t in by_title), None)
        if template_id is None:  # fall back to a contains match, shortest title
            matches = sorted((title for title in by_title
                              if any(term in title for term in terms)),
                             key=len)
            template_id = by_title[matches[0]] if matches else None
        if not template_id or template_id in used:
            continue
        used.add(template_id)
        exercises.append({
            "exercise_template_id": template_id,
            "sets": [{"type": "normal", "reps": 8} for _ in range(3)],
            "notes": "Starter session: choose a light weight, log every "
                     "set in Hevy, and PlateauBreaker will analyse the trend."})
    return {"routine": {"title": "PlateauBreaker - starter session",
                        "exercises": exercises}}
