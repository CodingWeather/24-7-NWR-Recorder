import sqlite3
import threading
from flask import Flask, render_template_string, request
from recorder import init_db, run_forever, DB_PATH

app = Flask(__name__)

# Start background 24/7 NWS polling thread once
init_db()
worker_thread = threading.Thread(target=run_forever, daemon=True)
worker_thread.start()

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>24/7 Nationwide NWR EAS Recorder</title>
    <style>
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #0d1117; color: #e6edf3; margin: 0; padding: 20px; }
        .container { max-width: 1000px; margin: auto; }
        h1 { color: #ff5555; border-bottom: 2px solid #30363d; padding-bottom: 10px; }
        .filters { display: flex; gap: 10px; margin-bottom: 20px; flex-wrap: wrap; }
        input, button { padding: 10px; border-radius: 6px; border: 1px solid #30363d; background: #161b22; color: #fff; }
        button { background: #238636; border: none; cursor: pointer; font-weight: bold; }
        button:hover { background: #2ea043; }
        .card { background: #161b22; border: 1px solid #30363d; border-left: 5px solid #ff5555; border-radius: 8px; padding: 16px; margin-bottom: 16px; }
        .badge { display: inline-block; background: #da3633; color: white; padding: 3px 8px; border-radius: 4px; font-size: 0.85em; font-weight: bold; }
        .state-badge { display: inline-block; background: #1f6feb; color: white; padding: 3px 8px; border-radius: 4px; font-size: 0.85em; margin-left: 6px; }
        .same-box { font-family: monospace; background: #010409; padding: 6px 10px; border-radius: 4px; color: #7ee787; font-size: 0.85em; overflow-x: auto; margin: 10px 0; }
        .meta { color: #8b949e; font-size: 0.85em; margin-bottom: 8px; }
        audio { width: 100%; margin-top: 10px; height: 36px; }
        details summary { cursor: pointer; color: #58a6ff; margin-top: 8px; }
        pre { white-space: pre-wrap; font-family: inherit; background: #0d1117; padding: 10px; border-radius: 6px; font-size: 0.9em; }
    </style>
</head>
<body>
    <div class="container">
        <h1>📡 24/7 Nationwide NWR EAS Logger</h1>
        <form class="filters" method="GET">
            <input type="text" name="state" placeholder="State (e.g. IL, TX, FL)" value="{{ state_filter }}">
            <input type="text" name="event" placeholder="Alert Type (e.g. Tornado)" value="{{ event_filter }}">
            <button type="submit">Filter Logs</button>
            <a href="/" style="color:#8b949e; align-self:center; margin-left:8px;">Reset</a>
        </form>

        <p style="color:#8b949e;">Showing latest {{ alerts|length }} logged alerts (auto-recording every 30s in background)</p>

        {% for a in alerts %}
        <div class="card">
            <div>
                <span class="badge">{{ a[1] }} ({{ a[2] }})</span>
                <span class="state-badge">{{ a[4] }}</span>
            </div>
            <div class="meta" style="margin-top:8px;">
                <strong>Sent:</strong> {{ a[8] }} <br>
                <strong>Counties/Areas:</strong> {{ a[5] }}
            </div>
            <div class="same-box">{{ a[3] }}</div>
            {% if a[9] %}
                <audio controls preload="none">
                    <source src="/static/recordings/{{ a[9] }}" type="audio/wav">
                </audio>
            {% endif %}
            <details>
                <summary>Read Full Alert Text</summary>
                <pre>{{ a[7] }}</pre>
            </details>
        </div>
        {% endfor %}
    </div>
</body>
</html>
"""

@app.route("/")
def index():
    state_filter = request.args.get("state", "").strip().upper()
    event_filter = request.args.get("event", "").strip()

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    query = "SELECT * FROM alerts WHERE 1=1"
    params = []

    if state_filter:
        query += " AND states LIKE ?"
        params.append(f"%{state_filter}%")
    if event_filter:
        query += " AND event LIKE ?"
        params.append(f"%{event_filter}%")

    query += " ORDER BY rowid DESC LIMIT 100"
    c.execute(query, params)
    alerts = c.fetchall()
    conn.close()

    return render_template_string(
        HTML_TEMPLATE,
        alerts=alerts,
        state_filter=state_filter,
        event_filter=event_filter
    )

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
