
from flask import Flask, request, render_template_string
from datetime import datetime
from waitress import serve
import requests

app = Flask(__name__)

# ==========================================
# CONFIGURATION
# ==========================================

WEBHOOK_URL = "https://discord.com/api/webhooks/1585075677265264751/JUemm21VFC3G31rHouDS7lGxwaGWuV0hhTy6uKWzyNq0qGHcA2BgZ1z231u0esBuEqQu"
PORT = 5000

# ==========================================
# DEVICE INFORMATION
# ==========================================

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
        browser = "Unknown"

    if "windows" in ua:
        system = "Windows"
    elif "iphone" in ua or "ipad" in ua:
        system = "iOS"
    elif "android" in ua:
        system = "Android"
    elif "macintosh" in ua:
        system = "macOS"
    elif "linux" in ua:
        system = "Linux"
    else:
        system = "Unknown"

    return browser, system


# ==========================================
# DISCORD NOTIFICATION
# ==========================================

def send_notification():

    if not WEBHOOK_URL.startswith(
        "https://discord.com/api/webhooks/"
    ):
        print("ERROR: Configure your Discord webhook.")
        return

    user_agent = request.headers.get(
        "User-Agent", "Unavailable"
    )

    browser, system = get_device_info(user_agent)

    now = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    payload = {
        "username": "Website Monitor",
        "embeds": [
            {
                "title": "Website Visit",
                "description": "A visitor opened your website.",
                "color": 16053589,
                "fields": [
                    {
                        "name": "Date",
                        "value": now,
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
            }
        ]
    }

    try:
        response = requests.post(
            WEBHOOK_URL,
            json=payload,
            timeout=10
        )
        response.raise_for_status()
        print("Discord notification delivered.")

    except requests.RequestException as error:
        print("Discord notification failed:", error)


# ==========================================
# 404 PAGE
# ==========================================

HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">

<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>404 Not Found</title>

<style>
* {
    box-sizing: border-box;
}

body {
    margin: 0;
    font-family: Arial, sans-serif;
    background: white;
}

.main {
    padding: 10rem 5rem 5rem;
}

.error-code {
    color: #f47755;
    font-size: 8rem;
    line-height: 1;
}

.lead {
    font-size: 1.6rem;
    color: #4f5a64;
}

.notice {
    color: #777;
    font-size: 12px;
    margin-top: 30px;
}

@media(max-width: 600px) {
    .main {
        padding: 5rem 2rem;
    }

    .error-code {
        font-size: 6rem;
    }
}
</style>
</head>

<body>

<div class="main">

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

</div>

</body>
</html>
"""


# ==========================================
# WEBSITE ROUTES
# ==========================================

@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def index(path):

    send_notification()

    return render_template_string(HTML_PAGE), 404


# ==========================================
# ERROR HANDLING
# ==========================================

@app.errorhandler(404)
def not_found(error):
    return render_template_string(HTML_PAGE), 404


# ==========================================
# START SERVER
# ==========================================

if __name__ == "__main__":

    print("=" * 45)
    print("          WEBSITE MONITOR")
    print("=" * 45)
    print("Server: Waitress")
    print("Port:", PORT)
    print("Status: Starting...")
    print("=" * 45)

    serve(
        app,
        host="0.0.0.0",
        port=PORT
    )
