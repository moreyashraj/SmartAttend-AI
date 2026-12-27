# SmartAttend AI — TechExpo Dashboard

SmartAttend AI is a lightweight browser dashboard for an RFID attendance system plus anonymous camera-based presence monitoring.

## 1. Architecture

```text
RFID Card
   ↓
RC522 → ESP32 → normalized check-in event → Firebase Realtime Database
                                                ↓
                                      SmartAttend AI dashboard
                                                ↑
OpenCV + YOLO + ByteTrack/BoT-SORT → camera events/status → Firebase
   ↓
optional annotated MJPEG/HTTP stream ───────────────→ Live Monitoring
```

### Important identity boundary

YOLO detects people. A tracker assigns temporary IDs. Neither operation identifies a student.

The dashboard therefore **does not map `track_id` to `student_id` automatically**.

For example:

```text
Track #7 = anonymous camera track
STU001 = RFID-registered student
```

These are separate identities unless a future, separately verified identity-association component is added.

A disappearing track is also not automatically treated as an exit. Only a vision event explicitly reported as `PERSON_EXITED` is shown as a possible exit.

---

## 2. Files

```text
SmartAttendAI/
├── dashboard/
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   ├── firebase-config.example.js
│   └── assets/
│       └── logo.svg
├── vision/
│   └── camera_tracker.py
├── hardware/
│   └── rfid_attendance.ino
└── README.md
```

The Python and ESP32 files are integration templates. The dashboard itself is the fully implemented prototype.

---

## 3. Run the dashboard immediately

Do **not** double-click `index.html` if your browser blocks module/network behavior. Use a local HTTP server.

### Option A — Python

From the `SmartAttendAI` folder:

```bash
python -m http.server 5500
```

Open:

```text
http://localhost:5500/dashboard/
```

### Option B — VS Code Live Server

Install/use Live Server and open `dashboard/index.html`.

No Node.js, React, Next.js, or build step is required.

---

## 4. Demo Mode

Demo Mode is the default.

It includes:

- Sample registered students.
- Sample RFID check-ins.
- Sample anonymous camera events.
- Simulated card taps.
- Simulated camera events.
- Session start/end.
- Event review actions.
- Student add/edit/deactivate/reactivate.
- Attendance search and filtering.
- Camera monitoring UI.
- CSV export.
- Local persistence using browser `localStorage`.

### Demo data isolation

Demo actions **never write to Firebase**.

Demo records are stored under the browser's local storage key:

```text
smartattend_demo_state_v1
```

If you want to reset the demo completely, clear this site's local storage in browser developer tools.

---

## 5. Firebase Live Mode

### Step 1 — Create Firebase project

Create a Firebase project and add a **Web App**.

Enable:

- Realtime Database
- Firebase Authentication

For a quick prototype, Anonymous Authentication can be enabled. For a real deployment, use an appropriate authenticated teacher/admin provider.

### Step 2 — Create config

Copy:

```text
dashboard/firebase-config.example.js
```

to:

```text
dashboard/firebase-config.js
```

Fill in the Firebase Web App configuration.

The browser config contains public web-app identifiers. **Never put service-account private keys in this file.**

### Step 3 — Enable Live Mode

Open the dashboard.

Click:

```text
Switch to Live
```

The application will:

1. Load the Firebase browser SDK.
2. Initialize Firebase.
3. Attempt Firebase Authentication.
4. Listen to Firebase Realtime Database paths.
5. Update the UI through real-time listeners.

If Firebase is unreachable or authentication fails, the dashboard shows an error. It does **not** silently replace live data with fake data.

---

## 6. Firebase database structure

Recommended structure:

```text
students/
  STU001/
    student_id: "STU001"
    name: "Student A"
    card_uid: "A1B2C3D4"
    active: true

sessions/
  SESSION001/
    name: "Computer Science Lecture"
    status: "active"
    started_at: 1792100000000

check_ins/
  EVENT001/
    event_id: "EVENT001"
    event_type: "check_in"
    session_id: "SESSION001"
    card_uid: "A1B2C3D4"
    student_id: "STU001"
    timestamp: 1792100000000
    status: "checked_in"
    source: "esp32"

camera_events/
  EVENT002/
    event_id: "EVENT002"
    event_type: "PERSON_EXITED"
    session_id: "SESSION001"
    track_id: 7
    timestamp: 1792100300000
    source: "python_vision"
    review_status: "pending"

camera_status/
  connected: true
  last_heartbeat: 1792100300000
  last_event_timestamp: 1792100300000
  people_count: 3
  active_track_ids:
    - 1
    - 3
    - 7
  system_status: "running"
```

### Timestamp convention

This dashboard expects JavaScript/Python epoch timestamps in **milliseconds**.

If your hardware or vision service produces Unix seconds, convert them to milliseconds before writing:

```text
milliseconds = seconds × 1000
```

Use one convention everywhere.

---

## 7. Event contract

### RFID check-in

Required:

```json
{
  "event_id": "EVENT001",
  "event_type": "check_in",
  "session_id": "SESSION001",
  "card_uid": "A1B2C3D4",
  "student_id": "STU001",
  "timestamp": 1792100000000,
  "status": "checked_in",
  "source": "esp32"
}
```

Required fields:

- `event_id`
- `event_type`
- `session_id`
- `card_uid`
- `student_id`
- `timestamp`
- `status`
- `source`

### Camera event

Required:

```json
{
  "event_id": "EVENT002",
  "event_type": "PERSON_EXITED",
  "session_id": "SESSION001",
  "track_id": 7,
  "timestamp": 1792100300000,
  "source": "python_vision",
  "review_status": "pending"
}
```

Required:

- `event_id`
- `event_type`
- `session_id`
- `timestamp`
- `source`

`track_id` is required for track-specific events when available.

Optional:

- `quality`
- `details`
- `region`
- `confidence`
- `reviewed_at`

**Do not require `student_id` on camera events.**

### Camera status

```json
{
  "connected": true,
  "last_heartbeat": 1792100300000,
  "last_event_timestamp": 1792100300000,
  "people_count": 3,
  "active_track_ids": [1, 3, 7],
  "system_status": "running"
}
```

---

## 8. ESP32 → Firebase integration

### Recommended production/demo architecture

Do **not** put a Firebase service-account private key on the ESP32.

For a quick TechExpo prototype, use one of these approaches:

### Option A — ESP32 → small authenticated API → Firebase

```text
ESP32 → HTTP POST → Python/Node/Cloud Function endpoint → Firebase
```

This is preferable when you want the ESP32 to have minimal Firebase credentials.

### Option B — ESP32 Firebase client with restricted authenticated access

Use a supported Firebase client/authentication method and tightly scoped Realtime Database rules.

The ESP32 should send normalized events such as:

```json
{
  "event_type": "check_in",
  "session_id": "SESSION001",
  "card_uid": "A1B2C3D4",
  "student_id": "STU001",
  "timestamp": 1792100000000,
  "status": "checked_in",
  "source": "esp32"
}
```

### Duplicate check-in rule

The integration layer should reject or ignore a second check-in for the same active student/session unless the product explicitly supports re-entry.

Preserve the original event rather than deleting it.

---

## 9. Python vision → Firebase integration

The Python application should:

1. Capture webcam frames with OpenCV.
2. Run YOLO person detection.
3. Track detections using ByteTrack or BoT-SORT.
4. Maintain temporary track IDs.
5. Optionally detect a configured exit boundary.
6. Write normalized camera events.
7. Update `camera_status`.
8. Optionally serve an annotated MJPEG/HTTP stream.

### Important event semantics

Use:

```text
PERSON_DETECTED
PERSON_ENTERED
PERSON_EXITED
TRACK_LOST
TRACK_REACQUIRED
CAMERA_DISCONNECTED
CAMERA_RECONNECTED
MONITORING_STARTED
MONITORING_STOPPED
```

Do not emit `PERSON_EXITED` merely because a tracker lost a detection.

For example:

```text
TRACK_LOST
```

means the tracker temporarily lost the person.

```text
PERSON_EXITED
```

means the vision logic believes the person crossed the configured exit condition.

The dashboard deliberately displays these differently.

---

## 10. Camera stream

The dashboard supports an optional stream URL.

Example:

```text
http://127.0.0.1:8080/video
```

The stream must be compatible with browser `<img>` loading, such as an MJPEG stream.

If no URL is configured, the dashboard displays:

> Camera stream is not connected.

It never generates fake video.

If your Python server uses a different transport, adapt the camera-feed component to that transport rather than pretending it is MJPEG.

---

## 11. Authentication and security

Do not use:

```text
allow read, write: if true
```

for a real deployment.

Use authenticated access and Realtime Database rules that constrain:

- teachers/admins
- student records
- sessions
- check-in writes
- camera event writes
- review actions

A stronger production architecture is:

```text
Teacher browser
     ↓
Firebase Authentication
     ↓
Realtime Database rules

ESP32 / Python
     ↓
authenticated API/service
     ↓
Firebase
```

The browser should never contain:

- Firebase service-account JSON
- private keys
- admin credentials
- backend secrets

---

## 12. Current functional scope

### Fully functional in Demo Mode

- Overview
- Attendance table
- Search
- Attendance filters
- Pagination
- Live Monitoring layout
- Anonymous track list
- Camera events timeline
- Event review actions
- Students
- Add student
- Edit student
- Deactivate/reactivate student
- Duplicate RFID UID validation
- Session start/end
- Session history
- CSV export
- Settings
- Camera stream configuration
- Toasts
- Confirmation dialogs
- Responsive navigation
- Demo/live distinction
- Local persistence

### Functional when Firebase is configured

- Firebase initialization
- Authentication attempt
- Realtime students listener
- Realtime sessions listener
- Realtime check-ins listener
- Realtime camera events listener
- Realtime camera status listener
- Live student writes
- Live session writes/updates
- Live event review writes
- Connection state reporting

### Requires external integration

- Physical RC522 + ESP32
- Actual RFID card UID reading
- Python OpenCV camera capture
- YOLO inference
- ByteTrack/BoT-SORT tracking
- Exit-boundary logic
- Actual Firebase event producer
- Actual annotated camera stream

The dashboard does not claim those components are connected until they actually report data.

---

## 13. Common troubleshooting

### `firebase-config.js` not found

Copy:

```text
firebase-config.example.js
```

to:

```text
firebase-config.js
```

Then fill in the real Web App values.

### Live Mode says Firebase is offline

Check:

- Firebase project exists.
- Realtime Database is enabled.
- `databaseURL` is correct.
- Browser has internet access.
- Firebase Authentication is enabled.
- Database rules allow the authenticated user.
- Browser console for the exact Firebase error.

### Authentication fails

Enable the authentication provider selected for the prototype.

For the built-in quick prototype path, enable Anonymous Authentication.

For a real college deployment, use teacher/admin authentication instead.

### Camera stream does not appear

Check:

- URL is reachable from the browser.
- The server actually provides an MJPEG-compatible stream.
- Browser/CORS/network restrictions.
- Python server is listening on the expected address/port.

The dashboard intentionally falls back to a disconnected state.

### Camera shows zero people

Check:

- Python vision process is running.
- Webcam is accessible.
- YOLO model loaded.
- Tracker is producing IDs.
- `camera_status.people_count` is being updated.

### Student appears checked in but camera says Not Associated

That is expected.

RFID proves the card was checked in.

The anonymous camera tracker does not prove which student the track belongs to.

---

## 14. TechExpo demo flow

For the exhibition:

1. Open the dashboard.
2. Keep it in Demo Mode initially.
3. Start the demo lecture session.
4. Show the Overview KPIs.
5. Open Attendance.
6. Click **Simulate Card Tap** and show the table update.
7. Open Live Monitoring.
8. Explain that Track #7 is anonymous.
9. Simulate a camera exit event.
10. Open Camera Events.
11. Mark it as False Alert or Confirmed Exit.
12. Show the review queue changing.
13. Open Students and demonstrate RFID registration.
14. Export the attendance CSV.
15. If Firebase is configured and working, switch to Live Mode and show the real connection indicator.

The strongest technical point to explain to judges is:

> “RFID establishes student attendance at check-in. Computer vision establishes anonymous physical presence. We intentionally do not claim student identity from a temporary camera track without a verified association mechanism.”

That distinction makes the prototype technically defensible.
