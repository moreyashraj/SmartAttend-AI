
import os
import time
import argparse
import urllib.request
import urllib.error

import cv2
import firebase_admin
from firebase_admin import credentials, firestore
from ultralytics import YOLO

# ---------- CONFIGURATION ----------
# Set FIREBASE_SERVICE_ACCOUNT (or GOOGLE_APPLICATION_CREDENTIALS) to your
# Firebase Admin service-account JSON path.
SERVICE_ACCOUNT = (
    os.getenv("FIREBASE_SERVICE_ACCOUNT")
    or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
)

if not SERVICE_ACCOUNT:
    raise RuntimeError(
        "Missing Firebase credentials. Set FIREBASE_SERVICE_ACCOUNT "
        "(or GOOGLE_APPLICATION_CREDENTIALS) to your service-account JSON path."
    )

MODEL_NAME = "yolo11n.pt"
CAMERA_INDEX = 0

# False-alert reduction settings
CONFIDENCE_THRESHOLD = 0.5
MIN_TRACK_SECONDS = 3
MISSING_SECONDS = 8

SESSION_CHECK_INTERVAL = 2
CAMERA_ALERT_URL = "http://127.0.0.1:8765/camera-alert"

parser = argparse.ArgumentParser()
parser.add_argument("--session-id", required=True)
args = parser.parse_args()

MONITORED_SESSION_ID = args.session_id

# ---------- FIREBASE CONNECTION ----------
if not firebase_admin._apps:
    cred = credentials.Certificate(SERVICE_ACCOUNT)
    firebase_admin.initialize_app(cred)

db = firestore.client()
session_ref = db.collection("session_status").document("current_session")


def session_is_active():
    """Continue only while the original session remains active."""
    try:
        snapshot = session_ref.get()

        if not snapshot.exists:
            return False

        data = snapshot.to_dict()

        return (
            data.get("session_active", False) is True
            and str(data.get("session_id", "")) == MONITORED_SESSION_ID
        )

    except Exception as error:
        print("Could not verify session status:", error)
        return False


print("Starting SmartAttend AI camera...")
print("Monitoring session:", MONITORED_SESSION_ID)
print("Confidence threshold:", CONFIDENCE_THRESHOLD)
print("Minimum track duration:", MIN_TRACK_SECONDS, "seconds")
print("Missing-track timeout:", MISSING_SECONDS, "seconds")

if not session_is_active():
    print("Session is inactive or has changed. Camera will not start.")
    raise SystemExit(0)

model = YOLO(MODEL_NAME)
camera = cv2.VideoCapture(CAMERA_INDEX)

if not camera.isOpened():
    raise RuntimeError("Could not open webcam. Check CAMERA_INDEX.")

# Track information
first_seen = {}
last_seen = {}
known_tracks = set()
missing_reported = set()

last_session_check = 0

print("Camera monitoring started. Press Q to quit.")
print("Prototype mode: missing track means possible departure, not proof.")

try:
    while True:
        now = time.time()

        # Check whether the lecture session is still active.
        if now - last_session_check >= SESSION_CHECK_INTERVAL:
            last_session_check = now

            if not session_is_active():
                print("Session ended or changed. Stopping camera.")
                break

        ok, frame = camera.read()

        if not ok:
            print("Could not read camera frame.")
            break

        results = model.track(
            frame,
            persist=True,
            tracker="custom_bytetrack.yaml",
            classes=[0],
            conf=CONFIDENCE_THRESHOLD,
            verbose=False
        )

        now = time.time()
        current_ids = set()
        boxes = results[0].boxes

        if boxes is not None and boxes.id is not None:
            current_ids = set(boxes.id.int().cpu().tolist())

            for track_id in current_ids:
                # Record when this track was first detected.
                if track_id not in first_seen:
                    first_seen[track_id] = now

                last_seen[track_id] = now
                known_tracks.add(track_id)

                # A returning track starts a new missing episode.
                missing_reported.discard(track_id)

        for track_id in list(known_tracks):
            # Ignore tracks that never remained visible long enough.
            track_duration = (
                last_seen.get(track_id, now)
                - first_seen.get(track_id, now)
            )

            if track_duration < MIN_TRACK_SECONDS:
                continue

            missing_for = now - last_seen.get(track_id, now)

            if (
                missing_for >= MISSING_SECONDS
                and track_id not in missing_reported
            ):
                missing_reported.add(track_id)

                event = {
                    "track_id": track_id,
                    "session_id": MONITORED_SESSION_ID,
                    "event_type": "simulated_early_departure",
                    "attendance_status": "LEFT EARLY",
                    "review_required": True,
                    "missing_seconds": round(missing_for, 1),
                    "track_duration_seconds": round(track_duration, 1),
                    "timestamp": firestore.SERVER_TIMESTAMP
                }

                try:
                    db.collection("camera_events").add(event)

                    print(
                        f"Track {track_id} missing for "
                        f"{missing_for:.1f}s after being tracked for "
                        f"{track_duration:.1f}s - event saved."
                    )

                except Exception as error:
                    print("Could not save camera event:", error)

                # Trigger the existing ESP32 buzzer relay.
                try:
                    request = urllib.request.Request(
                        CAMERA_ALERT_URL,
                        data=b"",
                        method="POST"
                    )

                    with urllib.request.urlopen(
                        request, timeout=2
                    ) as response:
                        print(
                            "Camera buzzer relay response:",
                            response.status
                        )

                except (urllib.error.URLError, TimeoutError) as error:
                    print("Camera alert relay unavailable:", error)

        display = results[0].plot()
        cv2.imshow("SmartAttend AI - Prototype", display)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.release()
    cv2.destroyAllWindows()
    print("Camera stopped.")
