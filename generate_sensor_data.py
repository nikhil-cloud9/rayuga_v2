"""
generate_sensor_data.py
------------------------
Rayuga Smart Factory IoT Platform - Sensor Data Generator

This script simulates telemetry transmitted by industrial IoT sensors
deployed across Rayuga Technologies' partner factories in India.

For every simulated transmission it generates a JSON document following
a fixed schema and writes it to the /sensor_data/ folder using the
naming convention:

    Sensor_<SensorID>_<Timestamp>.json

It also (re)builds a local SQLite database (rayuga.db) that the Flask
application reads from, so the web app always reflects the freshly
generated dataset.

Run:
    python generate_sensor_data.py            # generates 10,000 records (default)
    python generate_sensor_data.py 25000       # generates a custom record count
"""

import json
import os
import random
import sqlite3
import sys
import uuid
from datetime import datetime, timedelta

from azure_upload import upload_file, close

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sensor_data")
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rayuga.db")

DEFAULT_RECORD_COUNT = 10000
DEFAULT_SENSOR_COUNT = 120  # number of distinct physical sensors simulated

SENSOR_TYPES = [
    "Temperature Sensor",
    "Pressure Sensor",
    "Humidity Sensor",
    "Vibration Sensor",
    "Flow Sensor",
    "Gas Sensor",
    "Energy Meter",
]

# 30+ Indian cities with approximate factory coordinates and state
CITIES = [
    ("Mumbai", "Maharashtra", 19.0760, 72.8777),
    ("Pune", "Maharashtra", 18.5204, 73.8567),
    ("Nagpur", "Maharashtra", 21.1458, 79.0882),
    ("Ahmedabad", "Gujarat", 23.0225, 72.5714),
    ("Surat", "Gujarat", 21.1702, 72.8311),
    ("Vadodara", "Gujarat", 22.3072, 73.1812),
    ("Bengaluru", "Karnataka", 12.9716, 77.5946),
    ("Mysuru", "Karnataka", 12.2958, 76.6394),
    ("Hubballi", "Karnataka", 15.3647, 75.1240),
    ("Chennai", "Tamil Nadu", 13.0827, 80.2707),
    ("Coimbatore", "Tamil Nadu", 11.0168, 76.9558),
    ("Madurai", "Tamil Nadu", 9.9252, 78.1198),
    ("Hyderabad", "Telangana", 17.3850, 78.4867),
    ("Warangal", "Telangana", 17.9689, 79.5941),
    ("Visakhapatnam", "Andhra Pradesh", 17.6868, 83.2185),
    ("Vijayawada", "Andhra Pradesh", 16.5062, 80.6480),
    ("Kolkata", "West Bengal", 22.5726, 88.3639),
    ("Durgapur", "West Bengal", 23.5204, 87.3119),
    ("Delhi", "Delhi", 28.7041, 77.1025),
    ("Noida", "Uttar Pradesh", 28.5355, 77.3910),
    ("Lucknow", "Uttar Pradesh", 26.8467, 80.9462),
    ("Kanpur", "Uttar Pradesh", 26.4499, 80.3319),
    ("Jaipur", "Rajasthan", 26.9124, 75.7873),
    ("Jodhpur", "Rajasthan", 26.2389, 73.0243),
    ("Chandigarh", "Punjab", 30.7333, 76.7794),
    ("Ludhiana", "Punjab", 30.9010, 75.8573),
    ("Bhopal", "Madhya Pradesh", 23.2599, 77.4126),
    ("Indore", "Madhya Pradesh", 22.7196, 75.8577),
    ("Patna", "Bihar", 25.5941, 85.1376),
    ("Ranchi", "Jharkhand", 23.3441, 85.3096),
    ("Bhubaneswar", "Odisha", 20.2961, 85.8245),
    ("Guwahati", "Assam", 26.1445, 91.7362),
    ("Kochi", "Kerala", 9.9312, 76.2673),
    ("Thiruvananthapuram", "Kerala", 8.5241, 76.9366),
    ("Dehradun", "Uttarakhand", 30.3165, 78.0322),
    ("Raipur", "Chhattisgarh", 21.2514, 81.6296),
]

FACTORY_NAMES = [
    "Rayuga Heavy Industries", "Rayuga Precision Works", "Rayuga Power Systems",
    "Rayuga Auto Components", "Rayuga Steel Plant", "Rayuga Chemical Works",
    "Rayuga Electronics Unit", "Rayuga Textile Mill", "Rayuga Plastics Division",
    "Rayuga Energy Plant",
]

DEVICE_STATUSES = ["Online", "Online", "Online", "Online", "Offline", "Maintenance"]

random.seed(42)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def build_sensor_fleet(count):
    """Create a fixed list of physical sensors with stable metadata."""
    fleet = []
    for i in range(1, count + 1):
        city, state, lat, lon = random.choice(CITIES)
        # jitter coordinates slightly so each factory has a unique pin
        lat = round(lat + random.uniform(-0.05, 0.05), 6)
        lon = round(lon + random.uniform(-0.05, 0.05), 6)
        fleet.append({
            "sensor_id": f"RYG-{i:05d}",
            "factory_id": f"FAC-{random.randint(1, 40):03d}",
            "factory_name": random.choice(FACTORY_NAMES) + f" - {city}",
            "city": city,
            "state": state,
            "latitude": lat,
            "longitude": lon,
            "sensor_type": random.choice(SENSOR_TYPES),
        })
    return fleet


def realistic_reading(sensor_type, abnormal):
    """Generate physically plausible readings, occasionally abnormal."""
    base = {
        "temperature": round(random.uniform(28, 65), 2),
        "humidity": round(random.uniform(30, 70), 2),
        "pressure": round(random.uniform(0.9, 5.5), 2),
        "vibration": round(random.uniform(0.1, 3.5), 2),
        "voltage": round(random.uniform(210, 240), 2),
        "current": round(random.uniform(2, 18), 2),
    }

    if abnormal:
        # push one or two readings into dangerous territory
        spike = random.choice(["temperature", "pressure", "vibration", "voltage"])
        if spike == "temperature":
            base["temperature"] = round(random.uniform(85, 120), 2)
        elif spike == "pressure":
            base["pressure"] = round(random.uniform(8.0, 14.0), 2)
        elif spike == "vibration":
            base["vibration"] = round(random.uniform(6.0, 12.0), 2)
        elif spike == "voltage":
            base["voltage"] = round(random.uniform(260, 290), 2)

    return base


def determine_status_and_alert(readings, battery_level):
    """Derive device status and alert status from readings."""
    alert = "Normal"
    if readings["temperature"] > 80 or readings["pressure"] > 7.5 or \
       readings["vibration"] > 5.0 or readings["voltage"] > 255:
        alert = "Critical"
    elif readings["temperature"] > 70 or readings["pressure"] > 6.0 or \
         readings["vibration"] > 4.0:
        alert = "Warning"
    elif battery_level < 15:
        alert = "Low Battery"

    return alert


def random_timestamp(days_back=30):
    now = datetime.now()
    delta = timedelta(
        days=random.randint(0, days_back),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
        seconds=random.randint(0, 59),
    )
    return now - delta


# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------

def init_db(conn):
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS sensor_readings")
    cur.execute("""
        CREATE TABLE sensor_readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id TEXT,
            timestamp TEXT,
            sensor_id TEXT,
            factory_id TEXT,
            factory_name TEXT,
            city TEXT,
            state TEXT,
            latitude REAL,
            longitude REAL,
            sensor_type TEXT,
            temperature REAL,
            humidity REAL,
            pressure REAL,
            vibration REAL,
            voltage REAL,
            current REAL,
            battery_level REAL,
            signal_strength REAL,
            device_status TEXT,
            alert_status TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sensor_latest (
            sensor_id TEXT PRIMARY KEY,
            factory_id TEXT,
            factory_name TEXT,
            city TEXT,
            state TEXT,
            latitude REAL,
            longitude REAL,
            sensor_type TEXT,
            temperature REAL,
            humidity REAL,
            pressure REAL,
            vibration REAL,
            voltage REAL,
            current REAL,
            battery_level REAL,
            signal_strength REAL,
            device_status TEXT,
            alert_status TEXT,
            last_updated TEXT
        )
    """)
    cur.execute("DELETE FROM sensor_latest")
    conn.commit()


# --------------------------------------------------------------------------
# Main generation routine
# --------------------------------------------------------------------------

def generate(record_count=DEFAULT_RECORD_COUNT, sensor_count=DEFAULT_SENSOR_COUNT):
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    fleet = build_sensor_fleet(sensor_count)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    cur = conn.cursor()

    latest_by_sensor = {}

    print(f"Generating {record_count} sensor records across {sensor_count} sensors...")

    for i in range(record_count):
        sensor = random.choice(fleet)
        abnormal = random.random() < 0.08          # ~8% abnormal readings
        offline = random.random() < 0.05            # ~5% offline transmissions
        low_battery = random.random() < 0.10

        readings = realistic_reading(sensor["sensor_type"], abnormal)
        battery_level = round(random.uniform(2, 15), 1) if low_battery else round(random.uniform(40, 100), 1)
        signal_strength = round(random.uniform(10, 35), 1) if offline else round(random.uniform(60, 100), 1)
        device_status = "Offline" if offline else random.choices(
            ["Online", "Online", "Online", "Maintenance"], weights=[8, 8, 8, 1]
        )[0]
        alert_status = determine_status_and_alert(readings, battery_level) if device_status != "Offline" else "Offline"

        ts = random_timestamp()
        record_id = str(uuid.uuid4())

        doc = {
            "Timestamp": ts.strftime("%Y-%m-%dT%H:%M:%S"),
            "SensorID": sensor["sensor_id"],
            "FactoryID": sensor["factory_id"],
            "FactoryName": sensor["factory_name"],
            "City": sensor["city"],
            "State": sensor["state"],
            "Latitude": sensor["latitude"],
            "Longitude": sensor["longitude"],
            "SensorType": sensor["sensor_type"],
            "Temperature": readings["temperature"],
            "Humidity": readings["humidity"],
            "Pressure": readings["pressure"],
            "Vibration": readings["vibration"],
            "Voltage": readings["voltage"],
            "Current": readings["current"],
            "BatteryLevel": battery_level,
            "SignalStrength": signal_strength,
            "DeviceStatus": device_status,
            "AlertStatus": alert_status,
        }

        # Write every transmission as its own JSON file, e.g.
        # Sensor_RYG-00042_20260630T142205_000001.json
        filename = f"Sensor_{sensor['sensor_id']}_{ts.strftime('%Y%m%dT%H%M%S')}_{i+1:06d}.json"
        file_path = os.path.join(OUTPUT_DIR, filename)

        with open(file_path, "w") as f:
            json.dump(doc, f, indent=2)

        # Upload file to Azure Data Lake Storage Gen2
        upload_file(file_path)

        cur.execute("""
            INSERT INTO sensor_readings (
                record_id, timestamp, sensor_id, factory_id, factory_name, city, state,
                latitude, longitude, sensor_type, temperature, humidity, pressure,
                vibration, voltage, current, battery_level, signal_strength,
                device_status, alert_status
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            record_id, doc["Timestamp"], doc["SensorID"], doc["FactoryID"], doc["FactoryName"],
            doc["City"], doc["State"], doc["Latitude"], doc["Longitude"], doc["SensorType"],
            doc["Temperature"], doc["Humidity"], doc["Pressure"], doc["Vibration"],
            doc["Voltage"], doc["Current"], doc["BatteryLevel"], doc["SignalStrength"],
            doc["DeviceStatus"], doc["AlertStatus"]
        ))

        existing = latest_by_sensor.get(sensor["sensor_id"])
        if existing is None or ts > existing["_ts"]:
            doc["_ts"] = ts
            latest_by_sensor[sensor["sensor_id"]] = doc

        if (i + 1) % 1000 == 0:
            print(f"  ...{i + 1} records generated")

    # populate "latest reading per sensor" table used for live dashboard views
    for sensor_id, doc in latest_by_sensor.items():
        cur.execute("""
            INSERT OR REPLACE INTO sensor_latest (
                sensor_id, factory_id, factory_name, city, state, latitude, longitude,
                sensor_type, temperature, humidity, pressure, vibration, voltage, current,
                battery_level, signal_strength, device_status, alert_status, last_updated
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            sensor_id, doc["FactoryID"], doc["FactoryName"], doc["City"], doc["State"],
            doc["Latitude"], doc["Longitude"], doc["SensorType"], doc["Temperature"],
            doc["Humidity"], doc["Pressure"], doc["Vibration"], doc["Voltage"], doc["Current"],
            doc["BatteryLevel"], doc["SignalStrength"], doc["DeviceStatus"], doc["AlertStatus"],
            doc["Timestamp"]
        ))

    conn.commit()
    conn.close()

    print(f"Done. {record_count} records written to SQLite ({DB_PATH}).")
    print(f"All {record_count} JSON files saved in: {OUTPUT_DIR}")

    close()  # closes the Azure SFTP connection if one was opened; no-op otherwise


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_RECORD_COUNT
    generate(record_count=count)
