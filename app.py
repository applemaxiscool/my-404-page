
import os
import time
import ipaddress
import threading
from datetime import datetime, timezone

import requests
from flask import Flask, request, session, make_response, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix

# ==================================================
# DISCORD WEBHOOK
# ==================================================

DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1585094086795329677/8UQwFEJ05hjGDRsmHsZsPGyLNzzbTIQ6xSp4ntyIiWXdZdNilq0s__jT9g3HJZNaSMCd"

# ==================================================
# APP SETTINGS
# ==================================================

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)

# Trust exactly one proxy hop.
# Only use this if Render is confirmed to provide one trusted proxy.
# Do not enable this blindly if your deployment topology differs.
TRUST_RENDER_PROXY = False

if TRUST_RENDER_PROXY:
    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=1,
        x_proto=1,
        x_host=0,
        x_port=0,
        x_prefix=0
    )

lock = threading.Lock()
last_notification = 0
retry_after_time = 0
COOLDOWN = 10

http = requests.Session()

# ==================================================
# 404 PAGE
# ==================================================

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
<p style="font-size:11px;margin-top:30px">
Approximate network location and browser information may be used
for visitor analytics.
</p>
</div>
</body>
</html>
"""

# ==================================================
# IP VALIDATION
# ==================================================

def get_visitor_ip():
    candidate = request.remote_addr

    if not candidate:
        return None

    try:
        address = ipaddress.ip_address(candidate)

        if not address.is_global:
            return None

        return str(address)

    except ValueError:
        return None


# ==================================================
# APPROXIMATE IP LOCATION
# ==================================================

def get_location(ip):
    if not ip:
        return {
            "city": "Unavailable",
            "region": "Unavailable",
            "country": "Unavailable"
        }

    try:
        response = http.get(
            f"https://ipwho.is/{ip}",
            timeout=5
        )
        response.raise_for_status()
        data = response.json()

        if not data.get("success"):
            raise ValueError("Location lookup unsuccessful")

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


# ==================================================
# DEVICE INFORMATION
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
    global last_notification, retry_after_time

    if session.get("visit_notified"):
        return

    webhook = DISCORD_WEBHOOK_URL.strip()

    if not webhook or webhook == "PASTE_YOUR_DISCORD_WEBHOOK_HERE":
        print("Discord webhook is not configured.")
        return

    with lock:
        now = time.monotonic()

        if now < retry_after_time:
            print("Discord cooldown active.")
            return

        if now - last_notification < COOLDOWN:
            return

        last_notification = now

    ip = get_visitor_ip()

    browser, system = get_device_info(
        request.headers.get("User-Agent", "")
    )

    location = get_location(ip)

    embed = {
        "title": "New Website Visit",
        "color": 10181046,
        "fields": [
            {
                "name": "Visitor IP",
                "value": ip or "Unavailable - trusted proxy not configured",
                "inline": False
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
            "text": "IP location is approximate, not a street address."
        }
    }

    try:
        response = http.post(
            webhook,
            json={"embeds": [embed]},
            timeout=10
        )

        if response.status_code == 429:
            try:
                data = response.json()
                delay = float(data.get("retry_after", 30))
            except (ValueError, TypeError):
                delay = 30

            with lock:
                retry_after_time = (
                    time.monotonic() + max(delay, 1)
                )

            print("Discord rate limited. Waiting before next notification.")
            return

        response.raise_for_status()
        session["visit_notified"] = True
        print("Discord notification sent.")

    except requests.RequestException as error:
        print("Discord notification failed:", error)


# ==================================================
# ROUTES
# ==================================================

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


# ==================================================
# START
# ==================================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
