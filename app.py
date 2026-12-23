import ipaddress
import os
import threading
from datetime import datetime, timezone

import requests
from flask import Flask, request, make_response, jsonify

app = Flask(__name__)

# Paste a NEW Discord webhook here. Regenerate the old one if it was shared.
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1585094086795329677/8UQwFEJ05hjGDRsmHsZsPGyLNzzbTIQ6xSp4ntyIiWXdZdNilq0s__jT9g3HJZNaSMCd"

# Prevent repeated Discord messages from rapid refreshes.
NOTIFICATION_COOLDOWN_SECONDS = 5
_last_notification = {}
_notification_lock = threading.Lock()

LOCATION_API_TIMEOUT = 8
DISCORD_TIMEOUT = 8


def get_visitor_ip():
    """
    Read the public visitor IP forwarded by Render's public proxy.
    Do not use ipify here: that would return the server's IP.
    """
    forwarded_for = request.headers.get("X-Forwarded-For", "")

    # Render normally supplies the visitor address in this proxy header.
    # Use the first address in the list, which represents the originating client.
    candidates = [part.strip() for part in forwarded_for.split(",") if part.strip()]

    if not candidates:
        candidates = [request.remote_addr or ""]

    for candidate in candidates:
        try:
            address = ipaddress.ip_address(candidate)
            if address.is_global:
                return str(address)
        except ValueError:
            continue

    return None


def get_location(ip):
    if not ip:
        return {
            "city": "Unavailable",
            "region": "Unavailable",
            "country": "Unavailable",
        }

    try:
        response = requests.get(
            f"https://ipwho.is/{ip}",
            timeout=LOCATION_API_TIMEOUT,
            headers={"User-Agent": "VisitorAnalytics/1.0"},
        )
        response.raise_for_status()
        data = response.json()

        if not data.get("success", False):
            return {
                "city": "Unavailable",
                "region": "Unavailable",
                "country": "Unavailable",
            }

        return {
            "city": data.get("city") or "Unavailable",
            "region": data.get("region") or "Unavailable",
            "country": data.get("country") or "Unavailable",
        }
    except (requests.RequestException, ValueError) as exc:
        print(f"Location lookup failed: {exc}", flush=True)
        return {
            "city": "Unavailable",
            "region": "Unavailable",
            "country": "Unavailable",
        }


def get_device_info(user_agent):
    ua = (user_agent or "").lower()

    if "edg/" in ua:
        browser = "Microsoft Edge"
    elif "opr/" in ua or "opera" in ua:
        browser = "Opera"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Google Chrome"
    elif "safari/" in ua and "chrome/" not in ua:
        browser = "Safari"
    else:
        browser = "Unavailable"

    if "windows" in ua:
        operating_system = "Windows"
    elif "mac os" in ua or "macintosh" in ua:
        operating_system = "macOS"
    elif "android" in ua:
        operating_system = "Android"
    elif "iphone" in ua or "ipad" in ua or "ios" in ua:
        operating_system = "iOS"
    elif "linux" in ua:
        operating_system = "Linux"
    else:
        operating_system = "Unavailable"

    return browser, operating_system


def should_send_notification(ip):
    key = ip or "unavailable"
    now = datetime.now(timezone.utc).timestamp()

    with _notification_lock:
        previous = _last_notification.get(key, 0)
        if now - previous < NOTIFICATION_COOLDOWN_SECONDS:
            return False
        _last_notification[key] = now
        return True


def send_discord_notification(ip, location, browser, operating_system, page):
    if not DISCORD_WEBHOOK_URL.startswith("https://discord.com/api/webhooks/"):
        print("Discord webhook is not configured. Add a new webhook in app.py.", flush=True)
        return

    if not should_send_notification(ip):
        print("Notification cooldown active for this visitor.", flush=True)
        return

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    embed = {
        "title": "Website Visit",
        "color": 0x8B5CF6,
        "fields": [
            {"name": "Public IP", "value": ip or "Unavailable", "inline": True},
            {"name": "City", "value": location["city"], "inline": True},
            {"name": "State / Region", "value": location["region"], "inline": True},
            {"name": "Country", "value": location["country"], "inline": True},
            {"name": "Browser", "value": browser, "inline": True},
            {"name": "Operating System", "value": operating_system, "inline": True},
            {"name": "Page", "value": page[:900], "inline": False},
        ],
        "footer": {"text": f"Approximate network location • {timestamp}"},
    }

    try:
        response = requests.post(
            DISCORD_WEBHOOK_URL,
            json={"embeds": [embed]},
            timeout=DISCORD_TIMEOUT,
        )

        if response.status_code == 204 or response.ok:
            print("Discord notification sent.", flush=True)
        else:
            print(
                f"Discord notification failed: HTTP {response.status_code} "
                f"{response.text[:300]}",
                flush=True,
            )
    except requests.RequestException as exc:
        print(f"Discord request failed: {exc}", flush=True)


PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>404 — Page Not Found</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; display: grid; place-items: center;
      padding: 24px; color: #f5f3ff;
      font-family: Arial, Helvetica, sans-serif;
      background:
        radial-gradient(circle at 50% 35%, rgba(126, 34, 206, .28), transparent 38%),
        linear-gradient(145deg, #090714, #17102b 55%, #080711);
    }
    main { width: min(100%, 620px); text-align: center; }
    .code {
      margin: 0; font-size: clamp(90px, 23vw, 170px); line-height: .95;
      font-weight: 900; letter-spacing: -10px; color: #c4a5fd;
      text-shadow: 0 0 35px rgba(168, 85, 247, .35);
    }
    h1 { margin: 24px 0 10px; font-size: clamp(24px, 5vw, 34px); }
    p { color: #b9b2ca; line-height: 1.6; }
    a {
      display: inline-block; margin-top: 18px; padding: 13px 22px;
      border-radius: 10px; color: white; text-decoration: none;
      background: #7c3aed; font-weight: 700;
    }
    a:hover { background: #6d28d9; }
    .notice { margin: 32px auto 0; max-width: 490px; font-size: 12px; color: #91899f; }
  </style>
</head>
<body>
  <main>
    <p class="code">404</p>
    <h1>Page not found</h1>
    <p>The page you're looking for doesn't exist or may have moved.</p>
    <a href="/">Return to Home</a>
    <p class="notice">
      This website may process your public IP address, approximate network location,
      browser, and operating system for visitor analytics.
    </p>
  </main>
</body>
</html>
"""


@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok"}), 200


@app.route("/", defaults={"path": ""}, methods=["GET", "HEAD"])
@app.route("/<path:path>", methods=["GET", "HEAD"])
def not_found(path):
    # Do not send notifications for HEAD requests made by automated checks.
    if request.method == "GET":
        ip = get_visitor_ip()
        location = get_location(ip)
        browser, operating_system = get_device_info(request.headers.get("User-Agent", ""))
        page = request.path

        print(
            f"Visit: ip={ip or 'Unavailable'} "
            f"city={location['city']} region={location['region']} "
            f"country={location['country']}",
            flush=True,
        )

        send_discord_notification(
            ip,
            location,
            browser,
            operating_system,
            page,
        )

    response = make_response(PAGE, 404)
    response.headers["Content-Type"] = "text/html; charset=utf-8"
    response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
