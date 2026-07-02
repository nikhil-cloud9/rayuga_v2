# Rayuga Smart Factory IoT Platform

An enterprise industrial monitoring web application built for **Rayuga Technologies Pvt. Ltd.**,
simulating a network of industrial IoT sensors deployed across factories in India.

## Overview

Rayuga manufactures industrial IoT sensors. This application provides a live monitoring
dashboard for the resulting sensor telemetry: device health, environmental and electrical
readings, alerting, and fleet-wide analytics.

## Tech Stack

- **Backend:** Python (Flask), REST APIs
- **Frontend:** HTML, CSS, Bootstrap 5, vanilla JavaScript, Chart.js
- **Database:** SQLite
- **Data simulation:** `generate_sensor_data.py`

## Folder Structure

```
rayuga/
├── app.py                     # Flask application & REST API routes
├── generate_sensor_data.py    # Simulated IoT data generator (10,000+ records)
├── azure_upload.py             # Optional: uploads JSON files to Azure ADLS Gen2 (API or SFTP)
├── requirements.txt
├── rayuga.db                  # SQLite database (generated)
├── sensor_data/                # Sample JSON telemetry documents
│   └── Sensor_<SensorID>_<Timestamp>.json
├── templates/
│   ├── base.html               # Shared layout & navigation
│   ├── index.html              # Home dashboard
│   ├── sensors.html            # Sensor fleet listing
│   ├── device_details.html     # Single device detail view
│   ├── alerts.html             # Active alerts page
│   ├── analytics.html          # Charts & trends
│   └── admin.html              # Admin console
└── static/
    ├── css/style.css           # Industrial control-room design system
    └── js/app.js                # Shared front-end helpers
```

## Getting Started

1. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

2. Generate the simulated sensor dataset (run once, or re-run to refresh data):
   ```
   python generate_sensor_data.py 10000
   ```
   This populates `rayuga.db` and writes a sample of telemetry JSON documents to `sensor_data/`.

3. Start the web application:
   ```
   python app.py
   ```

4. Open the dashboard in your browser:
   ```
   http://127.0.0.1:5000
   ```

## Cloud Upload to Azure (Optional)

`generate_sensor_data.py` can optionally push every generated JSON file straight
to Azure Data Lake Storage Gen2, matching the project's landing-zone step. This
is handled by `azure_upload.py` and is **off by default** — local generation
works exactly as before with zero configuration.

To enable it:

1. Install the dependency for whichever method you want:
   ```
   pip install azure-storage-file-datalake   # for API uploads
   pip install paramiko                      # for SFTP uploads
   ```

2. Set environment variables before running the generator:

   **API method** (recommended — uses the Azure Storage SDK over HTTPS):
   ```
   set AZURE_UPLOAD_METHOD=api
   set AZURE_STORAGE_ACCOUNT=<your_storage_account_name>
   set AZURE_STORAGE_KEY=<your_storage_account_key>
   set AZURE_FILESYSTEM=rayuga-landing
   set AZURE_LANDING_PATH=landing
   ```

   **SFTP method** (uses ADLS Gen2's native SFTP endpoint — must be enabled
   on the storage account, with a local user configured):
   ```
   set AZURE_UPLOAD_METHOD=sftp
   set AZURE_STORAGE_ACCOUNT=<your_storage_account_name>
   set AZURE_SFTP_USERNAME=<storage_account>.<local_user>
   set AZURE_SFTP_KEY_PATH=C:\path\to\private_key   (or AZURE_SFTP_PASSWORD)
   set AZURE_FILESYSTEM=rayuga-landing
   set AZURE_LANDING_PATH=landing
   ```
   (On macOS/Linux use `export` instead of `set`.)

3. Run the generator as usual:
   ```
   python generate_sensor_data.py 10000
   ```
   Each file is written locally to `/sensor_data/` as before, and then
   uploaded to the configured Azure destination. If an upload fails (bad
   credentials, no network, etc.) it is logged but never stops data
   generation.

See the top of `azure_upload.py` for the full configuration reference.



Every simulated sensor transmission produces a JSON document with the following fields:

```json
{
  "Timestamp": "2026-06-30T14:22:05",
  "SensorID": "RYG-00042",
  "FactoryID": "FAC-012",
  "FactoryName": "Rayuga Heavy Industries - Pune",
  "City": "Pune",
  "State": "Maharashtra",
  "Latitude": 18.5204,
  "Longitude": 73.8567,
  "SensorType": "Temperature Sensor",
  "Temperature": 42.6,
  "Humidity": 55.1,
  "Pressure": 2.3,
  "Vibration": 1.1,
  "Voltage": 228.4,
  "Current": 7.6,
  "BatteryLevel": 87.0,
  "SignalStrength": 92.0,
  "DeviceStatus": "Online",
  "AlertStatus": "Normal"
}
```

## Pages

| Page | Description |
|---|---|
| Dashboard | Network-wide KPIs, live status chart, recent alerts |
| Sensors | Searchable, filterable list of all registered sensors |
| Device Details | Full reading detail and transmission history for one sensor |
| Alerts | All sensors currently in Warning, Critical, or Low Battery state |
| Analytics | Temperature trend, device health, alert breakdown, factory load, status distribution |
| Admin | Operational counters: devices, alerts, data volume, coverage |

## Notes

- The dataset is simulated and regenerated locally via `generate_sensor_data.py`; no external
  services or cloud accounts are required to run the application.
- Alert thresholds (temperature, pressure, vibration, voltage, battery level) are evaluated
  per reading to classify each sensor as Normal, Warning, Critical, or Low Battery.
