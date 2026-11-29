import logging
import os
import time
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from flask import Flask, render_template, request, session
from werkzeug.middleware.proxy_fix import ProxyFix

import demo
from auth import auth, check_csrf, csrf_token, limiter
from dashboard import dashboard
from premium import premium
from public import public
from settings import settings

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

app = Flask(__name__, static_url_path="")
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=2, x_proto=1, x_host=1, x_port=1)
app.secret_key = os.environ["SECRET_KEY"]
app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    MAX_CONTENT_LENGTH=64 * 1024,
)
app.url_map.strict_slashes = False
limiter.init_app(app)
app.before_request(check_csrf)

for blueprint in (auth, dashboard, premium, public, settings):
    app.register_blueprint(blueprint)

PAYPAL = "https://*.paypal.com https://www.paypalobjects.com"
CSP = (
    "default-src 'self'; "
    "img-src 'self' data: https://cdn.discordapp.com{paypal}; "
    "script-src 'self'{paypal}; "
    "frame-src{frames}; "
    "connect-src 'self'{paypal}; "
    "style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)


@app.after_request
def security_headers(response):
    premium = request.path.startswith("/premium")
    response.headers["Content-Security-Policy"] = CSP.format(
        paypal=f" {PAYPAL}" if premium else "",
        frames=f" {PAYPAL}" if premium else " 'none'",
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


SITE = os.environ["REDIRECT_URI"].split("/dashboard")[0].rstrip("/")
ERRORS = {
    400: ("Bad request", "That request could not be read."),
    401: ("Log in first", "You need to log in to do that."),
    403: ("No access", "Your account can't open this page."),
    404: ("Page not found", "This link may be wrong, or the page was removed."),
    429: ("Slow down", "Too many requests. Wait a moment, then try again."),
    502: ("Discord is not answering", "Try again in a minute."),
    500: ("Something broke", "The error is on our side. Try again in a minute."),
}


@app.context_processor
def template_globals():
    css = os.path.join(app.static_folder, "css", "app.css")
    return {
        "site": SITE,
        "viewer_id": session.get("user_id"),
        "csrf_token": csrf_token,
        "now": time.time(),
        "asset_v": int(os.path.getmtime(css)),
    }


@app.template_filter("utc")
def utc(ts):
    try:
        return datetime.fromtimestamp(float(ts), timezone.utc).strftime(
            "%b %-d, %Y, %H:%M UTC"
        )
    except (TypeError, ValueError):
        return ""


def render_error(e):
    code = getattr(e, "code", 500)
    code = code if code in ERRORS else 500
    title, message = ERRORS[code]
    custom = getattr(e, "description", None)
    if isinstance(custom, tuple):
        title, message = custom
    return (
        render_template("pages/error.html", code=code, title=title, message=message),
        code,
    )


for _code in ERRORS:
    app.register_error_handler(_code, render_error)


@app.route("/")
def home():
    return render_template("pages/home.html", **demo.landing())


@app.route("/terms")
def terms():
    return render_template("pages/terms.html")


@app.route("/privacy")
def privacy():
    return render_template("pages/privacy.html")


if __name__ == "__main__":
    app.run(port=int(os.environ["PORT"]))
