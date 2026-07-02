"""
app.py
------
Rayuga Smart Factory IoT Platform - Flask Backend

Serves the dashboard pages and exposes a small set of REST APIs that the
front-end JavaScript uses to render live tables and charts. Data is read
from a local SQLite database (rayuga.db) that is populated by
generate_sensor_data.py.

Run:
    python app.py
Then open http://127.0.0.1:5000
"""

from flask import Flask, render_template, jsonify, request, send_from_directory, abort
import sqlite3
import os
import json
from datetime import datetime

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "rayuga.db")
SENSOR_DATA_DIR = os.path.join(APP_DIR, "sensor_data")

app = Flask(__name__)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# --------------------------------------------------------------------------
# Page routes
# --------------------------------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html", active="home")


@app.route("/sensors")
def sensors_page():
    return render_template("sensors.html", active="sensors")


@app.route("/device/<sensor_id>")
def device_details_page(sensor_id):
    return render_template("device_details.html", sensor_id=sensor_id, active="sensors")


@app.route("/alerts")
def alerts_page():
    return render_template("alerts.html", active="alerts")


@app.route("/analytics")
def analytics_page():
    return render_template("analytics.html", active="analytics")


@app.route("/admin")
def admin_page():
    return render_template("admin.html", active="admin")


@app.route("/data-files")
def data_files_page():
    return render_template("data_files.html", active="data")


# --------------------------------------------------------------------------
# REST APIs
# --------------------------------------------------------------------------

@app.route("/api/summary")
def api_summary():
    """Top-line KPI numbers for the home dashboard."""
    conn = get_db()
    cur = conn.cursor()

    total = cur.execute("SELECT COUNT(*) c FROM sensor_latest").fetchone()["c"]
    online = cur.execute("SELECT COUNT(*) c FROM sensor_latest WHERE device_status='Online'").fetchone()["c"]
    offline = cur.execute("SELECT COUNT(*) c FROM sensor_latest WHERE device_status='Offline'").fetchone()["c"]
    maintenance = cur.execute("SELECT COUNT(*) c FROM sensor_latest WHERE device_status='Maintenance'").fetchone()["c"]
    alerts = cur.execute(
        "SELECT COUNT(*) c FROM sensor_latest WHERE alert_status IN ('Critical','Warning','Low Battery')"
    ).fetchone()["c"]
    today_volume = cur.execute("SELECT COUNT(*) c FROM sensor_readings").fetchone()["c"]

    conn.close()
    return jsonify({
        "total_sensors": total,
        "online": online,
        "offline": offline,
        "maintenance": maintenance,
        "active_alerts": alerts,
        "data_points_today": today_volume,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


@app.route("/api/sensors")
def api_sensors():
    """List of all sensors with latest readings. Supports basic filters."""
    status = request.args.get("status")
    sensor_type = request.args.get("type")
    city = request.args.get("city")
    search = request.args.get("search")

    query = "SELECT * FROM sensor_latest WHERE 1=1"
    params = []

    if status:
        query += " AND device_status = ?"
        params.append(status)
    if sensor_type:
        query += " AND sensor_type = ?"
        params.append(sensor_type)
    if city:
        query += " AND city = ?"
        params.append(city)
    if search:
        query += " AND (sensor_id LIKE ? OR factory_name LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])

    query += " ORDER BY sensor_id"

    conn = get_db()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/sensor/<sensor_id>")
def api_sensor_detail(sensor_id):
    """Full latest detail + recent history for one sensor."""
    conn = get_db()
    latest = conn.execute("SELECT * FROM sensor_latest WHERE sensor_id = ?", (sensor_id,)).fetchone()
    history = conn.execute(
        "SELECT * FROM sensor_readings WHERE sensor_id = ? ORDER BY timestamp DESC LIMIT 50",
        (sensor_id,)
    ).fetchall()
    conn.close()

    if latest is None:
        return jsonify({"error": "Sensor not found"}), 404

    return jsonify({
        "latest": dict(latest),
        "history": [dict(h) for h in history],
    })


@app.route("/api/alerts")
def api_alerts():
    """Sensors currently in a Warning/Critical/Low Battery state."""
    conn = get_db()
    rows = conn.execute("""
        SELECT * FROM sensor_latest
        WHERE alert_status IN ('Critical','Warning','Low Battery')
        ORDER BY
            CASE alert_status
                WHEN 'Critical' THEN 1
                WHEN 'Warning' THEN 2
                WHEN 'Low Battery' THEN 3
                ELSE 4
            END,
            last_updated DESC
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/analytics/temperature-trend")
def api_temp_trend():
    """Average temperature grouped by hour bucket for the last 24 data hours."""
    conn = get_db()
    rows = conn.execute("""
        SELECT substr(timestamp, 1, 13) AS hour_bucket, ROUND(AVG(temperature), 2) AS avg_temp
        FROM sensor_readings
        GROUP BY hour_bucket
        ORDER BY hour_bucket DESC
        LIMIT 24
    """).fetchall()
    conn.close()
    data = [dict(r) for r in rows][::-1]
    return jsonify(data)


@app.route("/api/analytics/device-health")
def api_device_health():
    conn = get_db()
    rows = conn.execute("""
        SELECT device_status, COUNT(*) AS count FROM sensor_latest GROUP BY device_status
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/analytics/alerts-breakdown")
def api_alerts_breakdown():
    conn = get_db()
    rows = conn.execute("""
        SELECT alert_status, COUNT(*) AS count FROM sensor_latest GROUP BY alert_status
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/analytics/factory-devices")
def api_factory_devices():
    conn = get_db()
    rows = conn.execute("""
        SELECT factory_name, COUNT(*) AS count
        FROM sensor_latest
        GROUP BY factory_name
        ORDER BY count DESC
        LIMIT 10
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/analytics/status-distribution")
def api_status_distribution():
    conn = get_db()
    rows = conn.execute("""
        SELECT sensor_type, device_status, COUNT(*) AS count
        FROM sensor_latest
        GROUP BY sensor_type, device_status
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/admin/stats")
def api_admin_stats():
    conn = get_db()
    cur = conn.cursor()
    total = cur.execute("SELECT COUNT(*) c FROM sensor_latest").fetchone()["c"]
    online = cur.execute("SELECT COUNT(*) c FROM sensor_latest WHERE device_status='Online'").fetchone()["c"]
    offline = cur.execute("SELECT COUNT(*) c FROM sensor_latest WHERE device_status='Offline'").fetchone()["c"]
    daily_volume = cur.execute("SELECT COUNT(*) c FROM sensor_readings").fetchone()["c"]
    alert_count = cur.execute(
        "SELECT COUNT(*) c FROM sensor_latest WHERE alert_status IN ('Critical','Warning','Low Battery')"
    ).fetchone()["c"]
    cities = cur.execute("SELECT COUNT(DISTINCT city) c FROM sensor_latest").fetchone()["c"]
    factories = cur.execute("SELECT COUNT(DISTINCT factory_name) c FROM sensor_latest").fetchone()["c"]
    conn.close()
    return jsonify({
        "total_devices": total,
        "online_devices": online,
        "offline_devices": offline,
        "daily_data_generated": daily_volume,
        "alert_count": alert_count,
        "cities_covered": cities,
        "factories_covered": factories,
    })


@app.route("/api/filters")
def api_filters():
    """Distinct values used to populate filter dropdowns on the Sensors page."""
    conn = get_db()
    types = [r["sensor_type"] for r in conn.execute("SELECT DISTINCT sensor_type FROM sensor_latest ORDER BY sensor_type").fetchall()]
    cities = [r["city"] for r in conn.execute("SELECT DISTINCT city FROM sensor_latest ORDER BY city").fetchall()]
    statuses = [r["device_status"] for r in conn.execute("SELECT DISTINCT device_status FROM sensor_latest ORDER BY device_status").fetchall()]
    conn.close()
    return jsonify({"types": types, "cities": cities, "statuses": statuses})


# --------------------------------------------------------------------------
# JSON telemetry file browser
# --------------------------------------------------------------------------

@app.route("/api/data-files")
def api_data_files():
    """
    Paginated listing of raw JSON telemetry files written to /sensor_data/.
    Supports ?search=<sensor id substring>&page=<n>&page_size=<n>
    """
    search = (request.args.get("search") or "").strip().upper()
    page = max(1, int(request.args.get("page", 1)))
    page_size = min(200, max(10, int(request.args.get("page_size", 50))))

    if not os.path.isdir(SENSOR_DATA_DIR):
        return jsonify({"files": [], "total": 0, "page": page, "page_size": page_size})

    all_files = sorted(os.listdir(SENSOR_DATA_DIR), reverse=True)
    if search:
        all_files = [f for f in all_files if search in f.upper()]

    total = len(all_files)
    start = (page - 1) * page_size
    page_files = all_files[start:start + page_size]

    items = []
    for fname in page_files:
        try:
            size = os.path.getsize(os.path.join(SENSOR_DATA_DIR, fname))
        except OSError:
            size = 0
        items.append({"filename": fname, "size_bytes": size})

    return jsonify({
        "files": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    })


@app.route("/api/data-files/<path:filename>")
def api_data_file_content(filename):
    """Return the parsed JSON content of one telemetry file for inline preview."""
    safe_path = os.path.normpath(os.path.join(SENSOR_DATA_DIR, filename))
    if not safe_path.startswith(SENSOR_DATA_DIR) or not os.path.isfile(safe_path):
        abort(404)
    with open(safe_path) as f:
        data = json.load(f)
    return jsonify(data)


@app.route("/data-files/download/<path:filename>")
def download_data_file(filename):
    """Direct file download for a single JSON telemetry document."""
    safe_path = os.path.normpath(os.path.join(SENSOR_DATA_DIR, filename))
    if not safe_path.startswith(SENSOR_DATA_DIR) or not os.path.isfile(safe_path):
        abort(404)
    return send_from_directory(SENSOR_DATA_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        print("Database not found. Run generate_sensor_data.py first.")
    app.run(debug=True, host="0.0.0.0", port=5000)
