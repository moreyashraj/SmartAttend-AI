# SmartAttend AI

**RFID-Based Attendance with AI-Powered Presence Monitoring**

SmartAttend AI is a prototype classroom attendance and presence-monitoring system that combines an **ESP32 + RC522 RFID reader** for verified check-ins, **YOLO11n + ByteTrack** computer vision for anonymous presence monitoring, **Cloud Firestore** for real-time persistence, and a lightweight browser **Attendance Console** for live visibility and session management.

> **Prototype Status:** The included ESP32 sketch (`dashboard/SmartAttendAI/hardware/rfid_attendance.ino`) is currently a **basic template**, and end-to-end physical hardware integration (ESP32 + RC522 + buzzer + live webcam session) is **not fully verified**.

---

## Core Design Principle: Identity Boundary

SmartAttend AI intentionally separates **student identity** from **camera tracking**:

- **RFID check-in** establishes a student's verified identity (`student_id`) via their registered card UID (`card_uid`).
- **Computer vision** detects and tracks anonymous people using temporary tracker IDs (`track_id`).
- The system **does not automatically map `track_id` to `student_id`**.
- A missing camera track is logged as a **possible early departure requiring human review** (`review_required: true`), not proof that a specific student left.

---

## Features

- **RFID Attendance Bridge (`rfid_attendance.py`)**
  - Reads `UID: ...` lines from an ESP32 over USB serial (default `COM5`, `115200` baud; configurable via `SERIAL_PORT` and `BAUD_RATE`).
  - Normalizes hex card UIDs and validates length (8, 14, or 20 hex characters) with a 3-second debounce.
  - Verifies active student registration and active class session in Cloud Firestore.
  - Prevents duplicate check-ins per student and session (`<session_id>_<student_id>`).
  - Sends feedback commands back over serial (`ATTENDANCE_OK`, `DUPLICATE`, `UNKNOWN_CARD`, `NO_SESSION`, `SYSTEM_ERROR`, `CAMERA_ALERT`).
  - Automatically launches the camera monitoring script after the first successful check-in for a session.
  - Hosts a localhost HTTP relay (`http://127.0.0.1:8765/camera-alert`) so the vision service can trigger ESP32 alerts.

- **AI Presence Monitoring (`vision_firebase.py`)**
  - Captures webcam frames using OpenCV and runs `yolo11n.pt` person detection (`classes=[0]`).
  - Tracks people with ByteTrack using a custom configuration (`custom_bytetrack.yaml`).
  - Applies false-alert reduction (`CONFIDENCE_THRESHOLD = 0.5`, `MIN_TRACK_SECONDS = 3`, `MISSING_SECONDS = 8`).
  - Polls Firestore every 2 seconds and stops automatically when the monitored session ends or changes.
  - Logs possible departure events to `camera_events` and triggers the local alert relay.

- **Web Attendance Console (`dashboard/SmartAttendAI/dashboard/`)**
  - Pure HTML/CSS/ES module JavaScript (no Node.js build step required).
  - Connects to Cloud Firestore using the Firebase Web SDK (`11.10.0`) with Anonymous Authentication.
  - Real-time views for **Overview**, **Students**, **Attendance**, **Sessions**, and **Camera Events**.
  - Register students with duplicate active RFID UID checks, start/end class sessions, search attendance, and inspect departure alerts.

---

## Architecture

```mermaid
flowchart LR
    Card["RFID Card"] --> RC522["RC522 Reader"]
    RC522 --> ESP32["ESP32 (USB Serial)"]
    ESP32 -- "UID: XX XX XX XX" --> Bridge["rfid_attendance.py"]
    Bridge -- "ATTENDANCE_OK / CAMERA_ALERT / ..." --> ESP32
    Bridge -- "Read/Write" --> Firestore[("Cloud Firestore")]
    Bridge -- "Auto-launch (--session-id)" --> Vision["vision_firebase.py"]
    Cam["Webcam"] --> Vision
    Vision -- "YOLO11n + ByteTrack" --> Vision
    Vision -- "camera_events" --> Firestore
    Vision -- "POST /camera-alert (127.0.0.1:8765)" --> Bridge
    Dashboard["Web Dashboard (index.html / app.js)"] <--> |"Real-time listeners & Anonymous Auth"| Firestore
```

---

## Project Structure

```text
SmartAttendAI/
├── rfid_attendance.py                     # Main ESP32 serial <-> Firestore bridge & alert relay
├── vision_firebase.py                     # YOLO11n + ByteTrack presence monitor -> Firestore
├── custom_bytetrack.yaml                  # Custom ByteTrack parameters (track_buffer: 180)
├── camera_test.py                         # Standalone webcam + YOLO11n + default ByteTrack test
├── serial_test.py                         # Standalone ESP32 serial reader test (uses SERIAL_PORT)
├── test_firebase.py                       # Standalone Firestore write connectivity test
├── requirements.txt                       # Pinned Python dependencies
├── dashboard/
│   └── SmartAttendAI/
│       ├── dashboard/
│       │   ├── index.html                 # Active Firestore dashboard UI
│       │   ├── style.css                  # Dashboard styles
│       │   ├── app.js                     # Active Firestore dashboard logic
│       │   ├── firebase-config.example.js # Template config (note: see Setup below)
│       │   ├── CONFIGURE-FIREBASE.txt     # Short config reminder
│       │   └── assets/
│       │       └── logo.svg               # SVG mark
│       ├── hardware/
│       │   └── rfid_attendance.ino        # ESP32 + RC522 starter sketch (template)
│       ├── vision/
│       │   └── camera_tracker.py          # Earlier RTDB event-schema reference template
│       └── README.md                      # Older TechExpo RTDB dashboard documentation
├── backend/                               # Empty placeholder directory
├── hardware/                              # Empty placeholder directory
├── vision/                                # Empty placeholder directory
├── .gitignore
└── README.md
```

> **Ignored locally (not committed to Git):** `.venv/`, `__pycache__/`, `yolo11n.pt`, live `firebase-config.js`, backup files (`*.bak`, `*.backup.*`), zip archives (`*.zip`), and the older `imp/` dashboard snapshot.

---

## Hardware Requirements

- **ESP32** development board
- **RC522 (MFRC522)** 13.56 MHz RFID reader module
- Compatible RFID cards/key fobs
- USB data cable connecting ESP32 to the host computer
- Webcam (built-in or USB) accessible via OpenCV (`CAMERA_INDEX = 0`)
- Optional: buzzer / status LEDs (requires extending the ESP32 sketch to handle serial commands)

In the included starter sketch (`dashboard/SmartAttendAI/hardware/rfid_attendance.ino`):

| RC522 Signal | ESP32 GPIO (template) |
| --- | --- |
| SDA (SS) | GPIO `5` |
| RST | GPIO `22` |
| SCK / MOSI / MISO | Board default hardware SPI pins |

Verify your specific ESP32 board pinout and power requirements (RC522 uses **3.3 V**, not 5 V) before wiring.

---

## Software Stack

| Layer | Technologies |
| --- | --- |
| **Bridge & Backend** | Python 3.14, `pyserial`, `firebase-admin`, standard-library `http.server` |
| **Computer Vision** | OpenCV (`opencv-python`), Ultralytics (`YOLO11n`), PyTorch, ByteTrack (`lap`, `PyYAML`) |
| **Firmware** | Arduino C++ (`SPI.h`, `MFRC522.h`) |
| **Database & Auth** | Google Cloud Firestore, Firebase Anonymous Authentication |
| **Frontend** | Vanilla HTML5, CSS3, ES Modules, Firebase Web SDK `11.10.0` (CDN) |

---

## Firestore Data Model

The active Python services and web dashboard use **Cloud Firestore** with the following collections and documents:

| Path | Key Fields | Written By |
| --- | --- | --- |
| `students/{student_id}` | `student_id`, `name`, `card_uid`, `active`, `updated_at` | Dashboard |
| `sessions/{session_id}` | `name`, `status` (`"active"` / `"ended"`), `started_at`, `ended_at` | Dashboard |
| `session_status/current_session` | `session_active`, `session_name`, `session_id`, `started_at`, `ended_at` | Dashboard |
| `check_ins/{session_id}_{student_id}` | `student_id`, `name`, `card_uid`, `session_id`, `timestamp`, `status` (`"present"`), `source` (`"rfid"`) | `rfid_attendance.py` |
| `camera_events/{auto_id}` | `track_id`, `session_id`, `event_type`, `attendance_status`, `review_required`, `missing_seconds`, `track_duration_seconds`, `timestamp` | `vision_firebase.py` (and `test_firebase.py`) |
| `camera_status/current_status` | `camera_online` / `connected`, `last_heartbeat` *(expected by dashboard; not yet emitted by `vision_firebase.py`)* | External / planned |

---

## Setup & Running Locally

### 1. Create a Python virtual environment and install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On first run, Ultralytics downloads `yolo11n.pt` automatically if it is not already in the project root.

### 2. Configure Firebase & Serial Environment Variables

1. Create a Firebase project with **Cloud Firestore** and **Authentication → Anonymous** enabled.
2. Add a **Web App** in Firebase Console.
3. Generate a **Firebase Admin SDK service-account JSON** key and store it **outside this repository** (never commit it).
4. Copy `.env.example` as a reference and set these environment variables in your shell before running the Python scripts (the scripts read shell environment variables directly and do not auto-load a `.env` file):

| Variable | Default | Description |
| --- | --- | --- |
| `FIREBASE_SERVICE_ACCOUNT` | *(required)* | Path to your Firebase Admin SDK service-account JSON key file (kept outside the repo). `GOOGLE_APPLICATION_CREDENTIALS` is also supported as a fallback. |
| `SERIAL_PORT` | `COM5` | USB serial port assigned to the ESP32 (e.g., `COM5` on Windows or `/dev/ttyUSB0` on Linux). |
| `BAUD_RATE` | `115200` | Serial baud rate matching `Serial.begin(...)` in the ESP32 sketch. |

```powershell
$env:FIREBASE_SERVICE_ACCOUNT = "C:\path\to\your-firebase-adminsdk.json"
$env:SERIAL_PORT = "COM5"
$env:BAUD_RATE = "115200"
```

5. Create `dashboard/SmartAttendAI/dashboard/firebase-config.js` with your Web App config (do **not** commit this file; it is ignored by `.gitignore`):

```js
window.SMARTATTEND_FIREBASE_CONFIG = {
  apiKey: "YOUR_WEB_API_KEY",
  authDomain: "YOUR_PROJECT_ID.firebaseapp.com",
  projectId: "YOUR_PROJECT_ID",
  storageBucket: "YOUR_PROJECT_ID.firebasestorage.app",
  messagingSenderId: "YOUR_SENDER_ID",
  appId: "YOUR_WEB_APP_ID"
};
```

> **Note:** The active `app.js` uses Cloud Firestore and does not require `databaseURL` (that field in `dashboard/SmartAttendAI/dashboard/firebase-config.example.js` is left over from an earlier Realtime Database prototype).

6. Configure **Firestore Security Rules** in Firebase Console before using with real data. Do not leave public unrestricted rules (`allow read, write: if true`) enabled.

### 3. Flash the ESP32 *(Basic Template)*

The included `dashboard/SmartAttendAI/hardware/rfid_attendance.ino` sketch is a **basic one-way template** for reading RFID UIDs. Hardware integration (including buzzer/LED command handling) is not yet fully verified.

Open it in the Arduino IDE (with the `MFRC522` library installed), verify `SS_PIN` and `RST_PIN` for your board, upload it, and close the Serial Monitor before running Python. Note the assigned serial port (e.g., `COM5` on Windows) and set `$env:SERIAL_PORT` if yours differs.

### 4. Start the Web Dashboard

Serve the dashboard over HTTP (do not open `index.html` via `file://`):

```powershell
cd dashboard\SmartAttendAI
python -m http.server 5500
```

Open `http://localhost:5500/dashboard/` in your browser. Start a lecture session before scanning RFID cards.

### 5. Start the RFID Attendance Bridge

Run from the repository root so relative paths (`yolo11n.pt`, `custom_bytetrack.yaml`) resolve properly:

```powershell
.\.venv\Scripts\python.exe rfid_attendance.py
```

When the first registered student scans their card during an active session, `rfid_attendance.py` records attendance and automatically spawns `vision_firebase.py --session-id <session_id>`.

### Optional Diagnostic Scripts

```powershell
.\.venv\Scripts\python.exe serial_test.py     # Verify raw ESP32 serial output (SERIAL_PORT)
.\.venv\Scripts\python.exe camera_test.py     # Verify webcam + YOLO11n tracking (press Q to quit)
.\.venv\Scripts\python.exe test_firebase.py   # Writes a connection_test doc to camera_events
```

---

## Security Notes

- **Never commit** Firebase Admin SDK service-account JSON files (`*firebase-adminsdk*.json`) or live `firebase-config.js` files.
- Always restrict Firestore access with proper **Security Rules**. Anonymous Authentication is intended only for rapid prototyping, not production deployments.
- The local alert relay (`127.0.0.1:8765/camera-alert`) binds to loopback only and has no authentication header.

---

## Current Limitations & Known Issues

This repository reflects a working prototype stage with the following known gaps:

1. **ESP32 firmware is a basic template & hardware integration is not fully verified:** `rfid_attendance.ino` only prints scanned UIDs over serial. It does not yet parse incoming serial commands or drive buzzer/LED feedback for `ATTENDANCE_OK`, `DUPLICATE`, `UNKNOWN_CARD`, `NO_SESSION`, `SYSTEM_ERROR`, or `CAMERA_ALERT`, and end-to-end physical hardware testing has not been fully verified.
2. **No live `camera_status` heartbeat:** The dashboard listens to `camera_status/current_status`, but `vision_firebase.py` currently only writes to `camera_events`.
3. **No `firestore.rules` or automated test suite:** Security rules and automated unit/integration tests are not yet packaged in the repo.
4. **Out-of-sync nested docs/config:** `dashboard/SmartAttendAI/README.md`, `dashboard/SmartAttendAI/vision/camera_tracker.py`, and `firebase-config.example.js` reference an earlier **Firebase Realtime Database** schema, while the active code uses **Cloud Firestore**.
5. **Import-time Firebase initialization:** The Python scripts initialize `firebase_admin` at module import time rather than inside a `main()` guard (and require `FIREBASE_SERVICE_ACCOUNT` or `GOOGLE_APPLICATION_CREDENTIALS` to be set).
6. **Full collection scan on RFID lookup:** `find_student()` streams the entire `students` collection on each card scan rather than querying by `card_uid`.
7. **Relative model/config paths & GUI requirement:** `vision_firebase.py` must run from the repo root (for `yolo11n.pt` and `custom_bytetrack.yaml`) and uses `cv2.imshow()`, which requires a desktop display session.
8. **Departure alerts are heuristic:** A person leaving the camera frame or being occluded for `8` seconds triggers a `simulated_early_departure` alert for human review—not a confirmed exit.
