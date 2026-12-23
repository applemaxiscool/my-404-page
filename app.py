
import os
import time
import threading
from datetime import datetime, timezone

import requests
from flask import Flask, request, session, make_response, jsonify

# ==========================================
# DISCORD WEBHOOK
# ==========================================

DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1585094086795329677/8UQwFEJ05hjGDRsmHsZsPGyLNzzbTIQ6xSp4ntyIiWXdZdNilq0s__jT9g3HJZNaSMCd"

# ==========================================
# SETTINGS
# ==========================================

app = Flask(__name__)
app.secret_key = os.urandom(32)

lock = threading.Lock()
last_notification = 0
COOLDOWN = 0.2

# ==========================================
# 404 PAGE
# ==========================================

PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>404 - Page Not Found</title>
<style>
*{box-sizing:border-box}
body{
margin:0;min-height:100vh;display:flex;align-items:center;
justify-content:center;background:#080811;color:white;
font-family:Arial,sans-serif;text-align:center
}
.container{padding:30px}
h1{font-size:clamp(90px,20vw,170px);margin:0;
color:#a78bfa;text-shadow:0 0 35px #7045ff66}
h2{font-size:25px}
p{color:#9999ad}
.line{width:70px;height:3px;background:#a78bfa;margin:25px auto}
a{display:inline-block;margin-top:20px;padding:13px 24px;
color:white;text-decoration:none;background:#7651db;border-radius:8px}
</style>
</head>
<body>
<div class="container">
<h1>404</h1>
<div class="line"></div>
<h2>Page Not Found</h2>
<p>The page you're looking for doesn't exist or has moved.</p>
<a href="/">Return to Home</a>
<p style="font-size:11px;margin-top:35px">
This site uses approximate network location and browser information
for visitor analytics.
</p>
</div>
</body>
</html>
"""

# ==========================================
# DEVICE INFORMATION
# ==========================================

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


# ==========================================
# APPROXIMATE LOCATION
# ==========================================

def get_location(ip_address):
    try:
        response = requests.get(
            "https://ipwho.is/" + ip_address,
            timeout=5
        )
        response.raise_for_status()
        data = response.json()

        if not data.get("success"):
            return {
                "city": "Unavailable",
                "region": "Unavailable",
                "country": "Unavailable"
            }

        return {
            "city": data.get("city") or "Unavailable",
            "region": data.get("region") or "Unavailable",
            "country": data.get("country") or "Unavailable"
        }

    except (requests.RequestException, ValueError):
        return {
            "city": "Unavailable",
            "region": "Unavailable",
            "country": "Unavailable"
        }


# ==========================================
# DISCORD NOTIFICATION
# ==========================================

def send_notification():
    global last_notification

    if session.get("visit_notified"):
        return

    webhook = DISCORD_WEBHOOK_URL.strip()

    if not webhook or webhook == "PASTE_YOUR_DISCORD_WEBHOOK_HERE":
        print("Discord webhook is not configured.")
        return

    with lock:
        now = time.monotonic()

        if now - last_notification < COOLDOWN:
            return

        last_notification = now

    # Only use the direct peer address.
    # Do not trust arbitrary X-Forwarded-For headers.
    ip_address = request.remote_addr or "Unavailable"

    browser, system = get_device_info(
        request.headers.get("User-Agent", "")
    )

    location = get_location(ip_address)

    embed = {
        "title": "New Website Visit",
        "color": 10181046,
        "fields": [
            {
                "name": "IP Address",
                "value": ip_address,
                "inline": True
            },
            {
                "name": "City",
                "value": location["city"],
                "inline": True
            },
            {
                "name": "State / Region",
                "value": location["region"],
                "inline": True
            },
            {
                "name": "Country",
                "value": location["country"],
                "inline": True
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
                "value": request.path[:500],
                "inline": False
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
            "text": "Approximate IP location — not a street address"
        }
    }

    try:
        response = requests.post(
            webhook,
            json={"embeds": [embed]},
            timeout=10
        )

        if response.status_code == 429:
            print("Discord rate limited this notification.")
            return

        response.raise_for_status()
        session["visit_notified"] = True
        print("Discord notification sent.")

    except requests.RequestException as error:
        print("Discord error:", error)


# ==========================================
# ROUTES
# ==========================================

@app.route("/healthz")
def health():
    return jsonify({"status": "online"}), 200


@app.route("/", defaults={"path": ""}, methods=["GET", "HEAD"])
@app.route("/<path:path>", methods=["GET", "HEAD"])
def not_found(path):
    if request.method == "GET":
        send_notification()

    response = make_response(PAGE, 404)
    response.headers["Content-Type"] = "text/html; charset=utf-8"
    response.headers["Cache-Control"] = "no-store"
    return response


# ==========================================
# START SERVER
# ==========================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
