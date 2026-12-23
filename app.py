import os
import time
import ipaddress
import threading
from datetime import datetime, timezone

import requests
from flask import Flask, request, session, make_response, jsonify

# ==================================================
# DISCORD WEBHOOK
# ==================================================
# Paste your NEW Discord webhook URL here.
# Do not commit a real webhook URL to a public GitHub repository.
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1585094086795329677/8UQwFEJ05hjGDRsmHsZsPGyLNzzbTIQ6xSp4ntyIiWXdZdNilq0s__jT9g3HJZNaSMCd"

# ==================================================
# APP SETTINGS
# ==================================================
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)

# Discord notification protection
notification_lock = threading.Lock()
last_notification = 0.0
retry_after_time = 0.0
COOLDOWN_SECONDS = 3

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
h1{
    font-size:clamp(90px,20vw,170px);margin:0;
    color:#a78bfa;text-shadow:0 0 35px #7045ff66
}
h2{font-size:25px}
p{color:#9999ad}
.line{width:70px;height:3px;background:#a78bfa;margin:25px auto}
a{
    display:inline-block;margin-top:20px;padding:13px 24px;
    color:white;text-decoration:none;background:#7651db;border-radius:8px
}
a:hover{background:#8968ed}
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
# VISITOR IP
# ==================================================
def validate_public_ip(value):
    """Return a normalized public IP address, or None."""
    if not value:
        return None

    # Header values may contain whitespace or a port.
    value = value.strip().strip('"')

    # Handle bracketed IPv6 addresses, optionally followed by a port.
    if value.startswith("[") and "]" in value:
        value = value[1:value.index("]")]
    else:
        # Remove an IPv4 port, but do not split an IPv6 address.
        if value.count(":") == 1 and "." in value:
            value = value.rsplit(":", 1)[0]

    try:
        address = ipaddress.ip_address(value)
        return str(address) if address.is_global else None
    except ValueError:
        return None


def get_visitor_ip():
    """
    Render sits behind edge proxies. Prefer Cloudflare's client-IP header.
    Fall back to the first address in X-Forwarded-For, which Render documents
    as the original client address for its normal proxy path.
    These headers are for approximate analytics, not security decisions.
    """
    cloudflare_ip = validate_public_ip(
        request.headers.get("CF-Connecting-IP", "")
    )
    if cloudflare_ip:
        return cloudflare_ip

    forwarded_for = request.headers.get("X-Forwarded-For", "")
    if forwarded_for:
        first_address = forwarded_for.split(",", 1)[0].strip()
        forwarded_ip = validate_public_ip(first_address)
        if forwarded_ip:
            return forwarded_ip

    # Useful for local testing; on Render this may be an internal proxy IP.
    return validate_public_ip(request.remote_addr)


# ==================================================
# APPROXIMATE IP LOCATION
# ==================================================
def get_location(ip):
    unavailable = {
        "city": "Unavailable",
        "region": "Unavailable",
        "country": "Unavailable",
    }

    if not ip:
        return unavailable

    try:
        response = http.get(
            f"https://ipwho.is/{ip}",
            timeout=6,
        )
        response.raise_for_status()
        data = response.json()

        if not data.get("success"):
            return unavailable

        return {
            "city": data.get("city") or "Unavailable",
            "region": data.get("region") or "Unavailable",
            "country": data.get("country") or "Unavailable",
        }
    except (requests.RequestException, ValueError, TypeError):
        return unavailable


# ==================================================
# DEVICE INFORMATION
# ==================================================
def get_device_info(user_agent):
    ua = (user_agent or "").lower()

    if "edg/" in ua:
        browser = "Microsoft Edge"
    elif "opr/" in ua or "opera" in ua:
        browser = "Opera"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Google Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua:
        browser = "Safari"
    else:
        browser = "Other / Unknown"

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
        system = "Other / Unknown"

    return browser, system


# ==================================================
# DISCORD NOTIFICATIONS
# ==================================================
def send_notification():
    global last_notification, retry_after_time

    # Avoid sending the same visitor another notification in this session.
    if session.get("visit_notified"):
        return

    webhook = DISCORD_WEBHOOK_URL.strip()
    if (
        not webhook
        or webhook == "PASTE_NEW_DISCORD_WEBHOOK_HERE"
        or "PASTE_" in webhook
    ):
        print("Discord webhook is not configured.")
        return

    with notification_lock:
        now = time.monotonic()

        if now < retry_after_time:
            print("Discord cooldown active.")
            return

        if now - last_notification < COOLDOWN_SECONDS:
            print("Notification cooldown active.")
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
                "value": ip or "Unavailable",
                "inline": False,
            },
            {
                "name": "City",
                "value": location["city"],
                "inline": True,
            },
            {
                "name": "State / Region",
                "value": location["region"],
                "inline": True,
            },
            {
                "name": "Country",
                "value": location["country"],
                "inline": True,
            },
            {
                "name": "Browser",
                "value": browser,
                "inline": True,
            },
            {
                "name": "Operating System",
                "value": system,
                "inline": True,
            },
            {
                "name": "Page",
                "value": (request.path or "/")[:500],
                "inline": False,
            },
            {
                "name": "Time",
                "value": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M:%S UTC"
                ),
                "inline": False,
            },
        ],
        "footer": {
            "text": "IP-based location is approximate, not a street address."
        },
    }

    try:
        response = http.post(
            webhook,
            json={"embeds": [embed]},
            timeout=10,
        )

        if response.status_code == 429:
            try:
                data = response.json()
                delay = float(data.get("retry_after", 30))
            except (ValueError, TypeError):
                delay = 30.0

            with notification_lock:
                retry_after_time = time.monotonic() + max(delay, 1.0)

            print(f"Discord rate limited. Retry in about {delay:.1f} seconds.")
            return

        response.raise_for_status()
        session["visit_notified"] = True
        print("Discord notification sent.")

    except requests.RequestException as error:
        print("Discord notification failed:", error)


# ==================================================
# ROUTES
# ==================================================
@app.route("/healthz", methods=["GET"])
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
# LOCAL START
# ==================================================
if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )
