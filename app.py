
import os
import time
import threading
from datetime import datetime, timezone

import requests
from flask import Flask, request, render_template_string, session, jsonify

# =====================================================
# CONFIGURATION
# =====================================================

app = Flask(__name__)

app.secret_key = os.environ.get("FLASK_SECRET_KEY", "")

WEBHOOK_URL = "https://discord.com/api/webhooks/1585094086795329677/8UQwFEJ05hjGDRsmHsZsPGyLNzzbTIQ6xSp4ntyIiWXdZdNilq0s__jT9g3HJZNaSMCd"
PORT = 5000

# Minimum delay between Discord notifications from this service.
NOTIFICATION_COOLDOWN = 5

_last_notification = 0
_notification_lock = threading.Lock()

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=True,
    PERMANENT_SESSION_LIFETIME=86400
)

# =====================================================
# DEVICE INFORMATION
# =====================================================

def get_device_info(user_agent):
    ua = user_agent.lower()

    if "edg/" in ua:
        browser = "Microsoft Edge"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "chrome/" in ua:
        browser = "Google Chrome"
    elif "safari/" in ua:
        browser = "Safari"
    else:
        browser = "Other / Unknown"

    if "windows" in ua:
        system = "Windows"
    elif "iphone" in ua or "ipad" in ua:
        system = "iOS"
    elif "android" in ua:
        system = "Android"
    elif "macintosh" in ua or "mac os" in ua:
        system = "macOS"
    elif "linux" in ua:
        system = "Linux"
    else:
        system = "Other / Unknown"

    return browser, system


# =====================================================
# DISCORD NOTIFICATIONS
# =====================================================

def send_notification():
    global _last_notification

    if not WEBHOOK_URL:
        print("Discord webhook is not configured.")
        return

    # Only process normal page visits.
    if request.method != "GET":
        return

    if request.path in ("/favicon.ico", "/robots.txt"):
        return

    # Do not repeatedly notify for the same browser session.
    if session.get("visit_notified"):
        return

    # Avoid sending notifications too quickly.
    with _notification_lock:
        now_seconds = time.monotonic()

        if now_seconds - _last_notification < NOTIFICATION_COOLDOWN:
            print("Notification skipped: cooldown.")
            return

        _last_notification = now_seconds

    user_agent = request.headers.get("User-Agent", "Unavailable")
    browser, system = get_device_info(user_agent)

    current_time = datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )

    payload = {
        "username": "Website Monitor",
        "allowed_mentions": {"parse": []},
        "embeds": [{
            "title": "Website Visit",
            "description": "A visitor opened the website.",
            "color": 16053589,
            "fields": [
                {
                    "name": "Date and Time",
                    "value": current_time,
                    "inline": False
                },
                {
                    "name": "Browser",
                    "value": browser,
                    "inline": True
                },
                {
                    "name": "Operating System",
                    "value": system,
                    "inline": True
                },
                {
                    "name": "Page",
                    "value": request.path[:1000],
                    "inline": False
                }
            ],
            "footer": {
                "text": "Website Monitoring"
            }
        }]
    }

    try:
        response = requests.post(
            WEBHOOK_URL,
            json=payload,
            timeout=10
        )

                if response.status_code == 429:
            print("DISCORD RATE LIMIT DETAILS:", response.text)
            return

        response.raise_for_status()

        response.raise_for_status()

        session["visit_notified"] = True
        print("Discord notification delivered.")

    except requests.RequestException as error:
        print("Discord notification failed:", str(error))


# =====================================================
# WEBSITE DESIGN
# =====================================================

HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">

<title>404 - Page Not Found</title>

<style>
* {
    box-sizing: border-box;
}

body {
    margin: 0;
    min-height: 100vh;
    background: #ffffff;
    color: #222;
    font-family: Arial, Helvetica, sans-serif;
}

.main {
    max-width: 1100px;
    margin: auto;
    padding: 130px 55px 60px;
}

.error-code {
    color: #f47755;
    font-size: clamp(90px, 15vw, 150px);
    font-weight: 700;
    line-height: 1;
    letter-spacing: -8px;
}

h1 {
    font-size: 28px;
    margin-bottom: 15px;
}

h2 {
    font-size: 25px;
    color: #333;
}

.lead {
    color: #626b73;
    font-size: 17px;
    line-height: 1.7;
}

hr {
    border: none;
    border-top: 1px solid #e5e5e5;
    margin-top: 35px;
}

.notice {
    color: #888;
    font-size: 12px;
    margin-top: 25px;
}

@media(max-width: 600px) {
    .main {
        padding: 90px 25px;
    }

    .error-code {
        letter-spacing: -4px;
    }
}
</style>
</head>

<body>
<main class="main">

    <h1>Server Error</h1>

    <div class="error-code">404</div>

    <h2>Page Not Found</h2>

    <p class="lead">
        This page either doesn't exist,
        or it moved somewhere else.
    </p>

    <hr>

    <p class="notice">
        This website records basic visit analytics,
        including browser and operating system.
    </p>

</main>
</body>
</html>
"""


# =====================================================
# ROUTES
# =====================================================

@app.route("/healthz")
def health_check():
    return jsonify({
        "status": "online",
        "service": "Website Monitor"
    }), 200


@app.route("/", defaults={"path": ""}, methods=["GET", "HEAD"])
@app.route("/<path:path>", methods=["GET", "HEAD"])
def index(path):

    if request.method == "GET":
        send_notification()

    return render_template_string(HTML_PAGE), 404


# =====================================================
# STARTUP
# =====================================================

if __name__ == "__main__":

    print("=" * 45)
    print("          WEBSITE MONITOR")
    print("=" * 45)
    print("Server:", "Waitress")
    print("Port:", PORT)
    print("Webhook configured:", bool(WEBHOOK_URL))
    print("Status: Starting...")
    print("=" * 45)

    from waitress import serve

    serve(
        app,
        host="0.0.0.0",
        port=PORT
    )
