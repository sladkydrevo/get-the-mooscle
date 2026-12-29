from datetime import timedelta
from urllib.parse import urlsplit

from config import settings as cfg

from app.home import bp as home_blueprint
from app.composer import bp as composer_blueprint
from app.add_ingredient import bp as add_ingredient_blueprint
from app.settings_page import bp as settings_blueprint
from app.workouts import bp as workouts_blueprint
from app.auth import bp as auth_blueprint
from app.translations import COOKIE, LANGUAGES, js_texts, language, t

from flask import Flask, redirect, request

app = Flask(__name__)
app.secret_key = cfg.flask.secret_key.get_secret_value()
# Logged in for 30 days; the cookie isn't sent with requests from other sites.
app.config.update(PERMANENT_SESSION_LIFETIME=timedelta(days=30), SESSION_COOKIE_SAMESITE="Lax")
app.register_blueprint(home_blueprint)
app.register_blueprint(composer_blueprint)
app.register_blueprint(add_ingredient_blueprint)
app.register_blueprint(settings_blueprint)
app.register_blueprint(workouts_blueprint)
app.register_blueprint(auth_blueprint)


@app.route("/", methods=["GET", "POST"])
def home():
    return redirect("/home")


@app.context_processor
def translation_helpers():
    """t() for the templates, the language and the table for the pages' JavaScript (translations.py)."""
    return {"t": t, "lang": language(), "js_texts": js_texts()}


@app.get("/language/<lang>")
def set_language(lang: str):
    """The CS/EN switch: remembers the language for a year and goes back to the same page."""
    back = urlsplit(request.referrer or "")
    path = "/" + back.path.lstrip("/\\")  # only a path on this site: "//x" or "/\x" would leave it
    response = redirect(path + (f"?{back.query}" if back.query else ""))
    if lang in LANGUAGES:
        response.set_cookie(COOKIE, lang, max_age=365 * 24 * 3600, samesite="Lax")
    return response

