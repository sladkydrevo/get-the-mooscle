"""Workouts page (docs/pages/WORKOUTS.md): import a Strong CSV export, graphs and a table of all sets.

GET /api/workouts gives every set as one row; the browser (static/workouts.js) filters them,
draws the graphs and the table.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from decimal import Decimal

from flask import Blueprint, jsonify, render_template
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.composer import clean_text, parse_number
from db.create_connection import engine
from db.models import BodyLog, WorkoutExercise, WorkoutSession, WorkoutSet, WorkoutSource
from app.home import ApiError, current_user_id, json_body, num, page_config
from app.translations import t

bp = Blueprint("workouts", __name__)

# The Strong columns the import uses (RPE is left out: it has no column in the database).
STRONG_COLUMNS = ["Date", "Workout Name", "Duration", "Exercise Name", "Set Order", "Weight", "Reps", "Distance", "Seconds"]
NAME_MAX = 150


@bp.get("/workouts")
def workouts_page():
    return render_template("workouts.html", config=page_config())


@bp.get("/api/workouts")
def list_sets():
    """-> {sets: [{date, workout, duration, exercise, set, weight, reps, distance_m, seconds}], newest first,
    body_weights: [{date, kg}], oldest first (assisted exercises are counted as body weight − the help)}."""
    user_id = current_user_id()
    with Session(engine) as db:
        rows = db.execute(
            select(
                WorkoutSession.workout_date, WorkoutSession.workout_name, WorkoutSession.duration_seconds,
                WorkoutExercise.exercise_name, WorkoutSet.set_order, WorkoutSet.weight_kg, WorkoutSet.reps,
                WorkoutSet.distance_m, WorkoutSet.seconds,
            )
            .select_from(WorkoutSession)
            .join(WorkoutExercise, WorkoutExercise.workout_session_id == WorkoutSession.id)
            .join(WorkoutSet, WorkoutSet.workout_exercise_id == WorkoutExercise.id)
            .where(WorkoutSession.user_id == user_id)
            .order_by(WorkoutSession.workout_date.desc(), WorkoutSession.id,
                      WorkoutExercise.exercise_order, WorkoutSet.set_order)
        ).all()
        weights = db.execute(
            select(BodyLog.log_date, BodyLog.weight_kg)
            .where(BodyLog.user_id == user_id, BodyLog.weight_kg.is_not(None))
            .order_by(BodyLog.log_date, BodyLog.id)
        ).all()
        return jsonify(sets=[{
            "date": r.workout_date.isoformat(), "workout": r.workout_name, "duration": r.duration_seconds,
            "exercise": r.exercise_name, "set": r.set_order, "weight": num(r.weight_kg), "reps": r.reps,
            "distance_m": num(r.distance_m), "seconds": r.seconds,
        } for r in rows], body_weights=[{"date": d.isoformat(), "kg": num(kg)} for d, kg in weights])


def csv_number(row: dict, column: str, line: int) -> Decimal | None:
    """0 or more; Strong writes 0 for "not used", which is stored as unknown (None)."""
    number = parse_number(row[column] or 0, t("Line {line}: {column}", line=line, column=column))
    if number < 0:
        raise ApiError(t("Line {line}: {column} can't be negative", line=line, column=column))
    return number or None


def duration_seconds(text: str, line: int) -> int | None:
    """Strong's session length, e.g. "1h 23m", "45m" or "1h"."""
    parts = re.fullmatch(r"(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:(\d+)s)?", text.strip())
    if parts is None:
        raise ApiError(t("Line {line}: invalid Duration", line=line))
    hours, minutes, seconds = (int(part or 0) for part in parts.groups())
    return hours * 3600 + minutes * 60 + seconds or None


class ImportBody(BaseModel):
    csv: str = ""


@bp.post("/api/workouts/import")
def import_strong():
    """{csv: the file's text} -> {imported, skipped}. One row is one set; the rows of one session
    share Date and Workout Name. A session already saved (same date and name) is skipped, so a newer
    export of the whole history adds only the new workouts. Nothing is saved if any row is wrong."""
    user_id = current_user_id()
    reader = csv.DictReader(io.StringIO(json_body(ImportBody).csv.lstrip("﻿")))
    missing = [c for c in STRONG_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ApiError(t("This isn't a Strong CSV export (missing columns: {columns})", columns=", ".join(missing)))

    sessions: dict[tuple[str, str | None], WorkoutSession] = {}
    for line, row in enumerate(reader, start=2):  # line 1 is the header
        name = clean_text(row["Workout Name"], NAME_MAX, t("Line {line}: {column}", line=line, column="Workout Name"))
        session = sessions.get((row["Date"], name))
        if session is None:
            try:
                workout_date = datetime.strptime(row["Date"].strip(), "%Y-%m-%d %H:%M:%S").date()
            except ValueError:
                raise ApiError(t("Line {line}: invalid Date", line=line)) from None
            session = sessions[(row["Date"], name)] = WorkoutSession(
                user_id=user_id, workout_date=workout_date, workout_name=name,
                duration_seconds=duration_seconds(row["Duration"], line), source=WorkoutSource.CSV_IMPORT,
            )
        exercise = clean_text(row["Exercise Name"], NAME_MAX, t("Line {line}: {column}", line=line, column="Exercise Name"))
        if exercise is None:
            raise ApiError(t("Line {line}: Exercise Name can't be empty", line=line))
        if not session.exercises or session.exercises[-1].exercise_name != exercise:
            session.exercises.append(WorkoutExercise(exercise_name=exercise, exercise_order=len(session.exercises) + 1))
        try:
            set_order = int(row["Set Order"])
        except ValueError:
            raise ApiError(t("Line {line}: Set Order must be a whole number", line=line)) from None
        weight, reps, distance_km, seconds = (csv_number(row, c, line) for c in ("Weight", "Reps", "Distance", "Seconds"))
        session.exercises[-1].sets.append(WorkoutSet(
            set_order=set_order, weight_kg=weight, reps=reps and int(reps),
            distance_m=distance_km and distance_km * 1000, seconds=seconds and int(seconds),
        ))
    if not sessions:
        raise ApiError(t("The file has no workouts"))

    with Session(engine) as db:
        saved = {tuple(r) for r in db.execute(
            select(WorkoutSession.workout_date, WorkoutSession.workout_name).where(WorkoutSession.user_id == user_id)
        )}
        new = [s for s in sessions.values() if (s.workout_date, s.workout_name) not in saved]
        db.add_all(new)
        db.commit()
    return jsonify(imported=len(new), skipped=len(sessions) - len(new))
