"""Settings page (docs/pages/SETTINGS.md): the account, the profile and the nutrient targets.

The browser (static/settings.js) calculates the default targets from the profile, so they
update while the profile is typed; POST /api/settings stores the whole page at once.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from flask import Blueprint, jsonify, render_template
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from werkzeug.security import generate_password_hash

from app.composer import clean_text, parse_number
from db.create_connection import engine
from db.models import (
    NUTRIENT_CODES,
    ActivityLevel,
    BodyLog,
    Sex,
    TargetType,
    User,
    UserNutrientTarget,
)
from app.home import HEART_NUTRIENTS, NUTRIENT_LABELS, ApiError, current_user_id, json_body, num, page_config
from app.translations import t

bp = Blueprint("settings", __name__)

# The 8th heart can show any nutrient that isn't energy or one of the seven fixed hearts.
EXTRA_HEART_CHOICES = [c for c in NUTRIENT_CODES if c not in ("kcal", "kj", *HEART_NUTRIENTS)]
TARGET_CODES = [c for c in NUTRIENT_CODES if c != "kj"]  # the energy target is in kcal
MAX_TARGET = Decimal("999999.999")
PASSWORD_MIN = 8

# key: (label, lowest, highest, decimal places); the decimals fit the database columns.
PROFILE_NUMBERS = {
    "age": ("Age", 1, 120, 0),
    "height_cm": ("Height", 1, 300, 1),
    "bmr_kcal": ("BMR", 1, 10000, 0),
    "weight_kg": ("Weight", 1, 1000, 2),
    "body_fat_pct": ("Body fat", 0, 100, 2),
    "muscle_pct": ("Body muscle", 0, 100, 2),
}


def check_nickname(nickname: str):
    """Logging in accepts the username or the email, so a username can't look like an email."""
    if "@" in nickname:
        raise ApiError(t("A username can't contain @"))


def latest_body_log(db: Session, user_id: int) -> BodyLog | None:
    return db.scalars(
        select(BodyLog).where(BodyLog.user_id == user_id).order_by(BodyLog.log_date.desc(), BodyLog.id.desc())
    ).first()


@bp.get("/settings")
def settings_page():
    user_id = current_user_id()
    with Session(engine) as db:
        user = db.get(User, user_id)
        log = latest_body_log(db, user_id)
        profile = {
            "nickname": user.nickname,
            "name": user.name,
            "age": user.age,
            "sex": user.sex and user.sex.value,
            "height_cm": num(user.height_cm),
            "activity_level": user.activity_level and user.activity_level.value,
            "bmr_kcal": user.bmr_kcal,
            "weight_kg": num(log and log.weight_kg),
            "body_fat_pct": num(log and log.body_fat_pct),
            "muscle_pct": num(log and log.muscle_pct),
        }
        targets = {
            t.nutrient_code: {"value": float(t.target_value), "type": t.target_type.value, "is_calculated": t.is_calculated}
            for t in db.scalars(select(UserNutrientTarget).where(UserNutrientTarget.user_id == user_id))
        }
        config = page_config() | {
            "profile": profile,
            "targets": targets,
            "extra_heart": user.extra_heart_nutrient,
            "extra_heart_choices": EXTRA_HEART_CHOICES,
        }
    return render_template("settings.html", config=config)


def profile_number(data: dict, key: str) -> Decimal | None:
    """Empty -> None; else a number in the field's range, rounded to its decimal places."""
    label, lowest, highest, places = PROFILE_NUMBERS[key]
    if str(data.get(key) or "").strip() == "":
        return None
    number = parse_number(data[key], label).quantize(Decimal(1).scaleb(-places))
    if not lowest <= number <= highest:
        raise ApiError(t("{label} must be from {lowest} to {highest}", label=t(label), lowest=lowest, highest=highest))
    return number


def parse_targets(given) -> list[UserNutrientTarget]:
    """{code: {value, type, is_calculated}}: only the nutrients that have a target."""
    if not isinstance(given, dict) or not set(given) <= set(TARGET_CODES):
        raise ApiError(t("Invalid request"))
    targets = []
    for code, target in given.items():
        if not isinstance(target, dict):
            raise ApiError(t("Invalid request"))
        value = parse_number(target.get("value"), NUTRIENT_LABELS[code]).quantize(Decimal("0.001"))
        if not 0 <= value <= MAX_TARGET:
            raise ApiError(t("{label} target must be from 0 to {highest}", label=t(NUTRIENT_LABELS[code]), highest=MAX_TARGET))
        try:
            target_type = TargetType(target.get("type"))
        except ValueError:
            raise ApiError(t("Invalid target type")) from None
        targets.append(UserNutrientTarget(
            nutrient_code=code, target_value=value, target_type=target_type,
            is_calculated=bool(target.get("is_calculated")),
        ))
    return targets


@bp.post("/api/settings")
def save_settings():
    """{nickname, name, password, password_confirm, age, sex, height_cm, activity_level, bmr_kcal,
    weight_kg, body_fat_pct, muscle_pct, extra_heart, targets: {code: {value, type, is_calculated}}} -> {}.

    The targets replace all of the user's targets. Weight, body fat and muscle go to today's body log
    when they differ from the latest one (so their history is kept)."""
    user_id = current_user_id()
    data = json_body()
    nickname = clean_text(data.get("nickname"), 40, "Username")
    name = clean_text(data.get("name"), 100, "person|Name")
    if nickname is None or name is None:
        raise ApiError(t("Username and name can't be empty"))
    check_nickname(nickname)
    password = str(data.get("password") or "")
    if password and len(password) < PASSWORD_MIN:
        raise ApiError(t("The password must have at least {n} characters", n=PASSWORD_MIN))
    if password != str(data.get("password_confirm") or ""):
        raise ApiError(t("The passwords don't match"))
    numbers = {key: profile_number(data, key) for key in PROFILE_NUMBERS}
    try:
        sex = Sex(data["sex"]) if data.get("sex") else None
        activity = ActivityLevel(data["activity_level"]) if data.get("activity_level") else None
    except ValueError:
        raise ApiError(t("Invalid sex or activity")) from None
    extra_heart = data.get("extra_heart") or None
    if extra_heart is not None and extra_heart not in EXTRA_HEART_CHOICES:
        raise ApiError(t("Invalid 8th heart"))
    targets = parse_targets(data.get("targets") or {})

    with Session(engine) as db:
        if db.scalar(select(User.id).where(User.nickname == nickname, User.id != user_id)):
            raise ApiError(t("This username is taken"))
        user = db.get(User, user_id)
        user.nickname = nickname
        user.name = name
        if password:
            user.password_hash = generate_password_hash(password)
        user.age = numbers["age"]
        user.sex = sex
        user.height_cm = numbers["height_cm"]
        user.activity_level = activity
        user.bmr_kcal = numbers["bmr_kcal"]
        user.extra_heart_nutrient = extra_heart

        body = (numbers["weight_kg"], numbers["body_fat_pct"], numbers["muscle_pct"])
        log = latest_body_log(db, user_id)
        if body != ((log.weight_kg, log.body_fat_pct, log.muscle_pct) if log else (None, None, None)):
            if log is None or log.log_date != date.today():
                log = BodyLog(user_id=user_id, log_date=date.today())
                db.add(log)
            log.weight_kg, log.body_fat_pct, log.muscle_pct = body

        db.execute(delete(UserNutrientTarget).where(UserNutrientTarget.user_id == user_id))
        for target in targets:
            target.user_id = user_id
            db.add(target)
        db.commit()
    return jsonify()
