
import os
import time
import threading
from datetime import datetime, timezone

import requests
from flask import Flask, request, session, make_response, jsonify

# ==================================================
# DISCORD WEBHOOK - ADD YOUR URL HERE
# ==================================================

DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1585094086795329677/8UQwFEJ05hjGDRsmHsZsPGyLNzzbTIQ6xSp4ntyIiWXdZdNilq0s__jT9g3HJZNaSMCd"

# ==================================================
# WEBSITE SETTINGS
# ==================================================

app = Flask(__name__)
app.secret_key = os.urandom(32)

notification_lock = threading.Lock()
last_notification = 0
NOTIFICATION_COOLDOWN = 0.3

# ==================================================
# 404 PAGE
# ==================================================

PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>404 - Page Not Found</title>

<style>
* {
    box-sizing: border-box;
}

body {
    margin: 0;
    min-height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #080811;
    color: white;
    font-family: Arial, sans-serif;
    text-align: center;
}

.container {
    padding: 30px;
}

h1 {
    font-size: clamp(90px, 20vw, 170px);
    margin: 0;
    color: #a78bfa;
    text-shadow: 0 0 35px #7045ff66;
}

h2 {
    font-size: 25px;
}

p {
    color: #9999ad;
}

.line {
    width: 70px;
    height: 3px;
    background: #a78bfa;
    margin: 25px auto;
}

a {
    display: inline-block;
    margin-top: 20px;
    padding: 13px 24px;
    color: white;
    text-decoration: none;
    background: #7651db;
    border-radius: 8px;
}

a:hover {
    background: #916dff;
}
</style>
</head>

<body>
<div class="container">
    <h1>404</h1>
    <div class="line"></div>
    <h2>Page Not Found</h2>
    <p>The page you're looking for doesn't exist or has moved.</p>
    <a href="/">Return to Home</a>
</div>
</body>
</html>
"""

# ==================================================
# DEVICE DETECTION
# ==================================================

def get_device_info(user_agent):
    ua = user_agent.lower()

    if "edg/" in ua:
        browser = "Microsoft Edge"
    elif "chrome/" in ua:
        browser = "Google Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua:
        browser = "Safari"
    else:
        browser = "Other"

    if "windows" in ua:
        system = "Windows"
    elif "macintosh" in ua or "mac os" in ua:
        system = "macOS"
    elif "android" in ua:
        system = "Android"
    elif "iphone" in ua or "ipad" in ua:
        system = "iOS"
    elif "linux" in ua:
        system = "Linux"
    else:
        system = "Other"

    return browser, system

# ==================================================
# DISCORD NOTIFICATIONS
# ==================================================

def send_notification():
    global last_notification

    if session.get("visit_notified"):
        return

    if request.path.lower() in ("/favicon.ico", "/robots.txt"):
        return

    webhook = DISCORD_WEBHOOK_URL.strip()

    if not webhook or webhook == "PASTE_YOUR_DISCORD_WEBHOOK_HERE":
        print("ERROR: Add your Discord webhook URL at the top.")
        return

    with notification_lock:
        now = time.monotonic()

        if now - last_notification < NOTIFICATION_COOLDOWN:
            return

        last_notification = now

    browser, system = get_device_info(
        request.headers.get("User-Agent", "")
    )

    embed = {
        "title": "New Website Visit",
        "description": "Someone visited your 404 page.",
        "color": 10181046,
        "fields": [
            {
                "name": "Page",
                "value": request.path[:500],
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
                "name": "Time",
                "value": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M:%S UTC"
                ),
                "inline": False
            }
        ],
        "footer": {
            "text": "Website Visitor Notification"
        }
    }

    try:
        response = requests.post(
            webhook,
            json={"embeds": [embed]},
            timeout=10
        )

        if response.status_code == 429:
            print("Discord rate limit reached. Notification skipped.")
            return

        response.raise_for_status()

        session["visit_notified"] = True
        print("Discord notification sent successfully.")

    except requests.RequestException as error:
        print("Discord notification failed:", error)

# ==================================================
# WEBSITE ROUTES
# ==================================================

@app.route("/healthz")
def health_check():
    return jsonify({
        "status": "online"
    }), 200


@app.route("/", defaults={"path": ""}, methods=["GET", "HEAD"])
@app.route("/<path:path>", methods=["GET", "HEAD"])
def not_found(path):

    if request.method == "GET":
        send_notification()

    response = make_response(PAGE, 404)
    response.headers["Content-Type"] = "text/html; charset=utf-8"
    response.headers["Cache-Control"] = "no-store"

    return response


# ==================================================
# LOCAL SERVER
# ==================================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
