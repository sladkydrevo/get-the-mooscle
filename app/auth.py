"""Log in, register and log out (docs/pages/LOGIN.md).

The logged-in user's id is kept in Flask's signed session cookie for 30 days (__init__.py).
Every other page and API needs it: without it, pages go to /login and the API answers 401.
"""

from __future__ import annotations

import re

from flask import Blueprint, redirect, render_template, request, session
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from werkzeug.security import check_password_hash, generate_password_hash

from app.composer import clean_text
from db.create_connection import engine
from db.models import User
from app.home import ApiError
from app.settings_page import PASSWORD_MIN, check_nickname
from app.translations import t

bp = Blueprint("auth", __name__)

PUBLIC_ENDPOINTS = {"auth.login_page", "auth.login", "auth.register_page", "auth.register", "set_language", "static"}
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


@bp.before_app_request
def require_login():
    if request.endpoint in PUBLIC_ENDPOINTS or "user_id" in session:
        return None
    if request.path.startswith("/api/"):
        return {"error": t("Please log in again")}, 401
    return redirect("/login")


def log_in(user_id: int):
    session.clear()
    session["user_id"] = user_id
    session.permanent = True  # kept for PERMANENT_SESSION_LIFETIME, not only until the browser closes


@bp.get("/login")
def login_page():
    return render_template("login.html")


@bp.post("/login")
def login():
    """The username or the email, and the password."""
    login_text = request.form.get("login", "").strip()
    with Session(engine) as db:
        user = db.scalars(select(User).where(or_(User.nickname == login_text, User.email == login_text))).first()
    if user is None or not check_password_hash(user.password_hash, request.form.get("password", "")):
        return render_template("login.html", error=t("Wrong username, email or password"), login=login_text)
    log_in(user.id)
    return redirect("/home")


@bp.get("/register")
def register_page():
    return render_template("register.html", values={})


@bp.post("/register")
def register():
    """A new account; then Settings, where the profile and the targets are set (docs/overview/PRODUCT.md)."""
    form = request.form
    try:
        name = clean_text(form.get("name"), 100, "person|Name")
        nickname = clean_text(form.get("nickname"), 40, "Username")
        email = clean_text(form.get("email"), 255, "Email")
        if name is None or nickname is None or email is None:
            raise ApiError(t("Fill in all fields"))
        check_nickname(nickname)
        email = email.lower()
        if not EMAIL_PATTERN.fullmatch(email):
            raise ApiError(t("This isn't a valid email"))
        password = form.get("password", "")
        if len(password) < PASSWORD_MIN:
            raise ApiError(t("The password must have at least {n} characters", n=PASSWORD_MIN))
        if password != form.get("password_confirm", ""):
            raise ApiError(t("The passwords don't match"))
        with Session(engine) as db:
            if db.scalar(select(User.id).where(User.nickname == nickname)):
                raise ApiError(t("This username is taken"))
            if db.scalar(select(User.id).where(User.email == email)):
                raise ApiError(t("This email already has an account"))
            user = User(name=name, nickname=nickname, email=email, password_hash=generate_password_hash(password))
            db.add(user)
            db.commit()
            log_in(user.id)
    except ApiError as error:
        return render_template("register.html", error=str(error), values=form)
    return redirect("/settings")


@bp.get("/logout")
def logout():
    session.clear()
    return redirect("/login")
