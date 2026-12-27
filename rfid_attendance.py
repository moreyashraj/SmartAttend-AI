
import os
import time
import re
import sys
import threading
import subprocess
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import serial
import firebase_admin
from firebase_admin import credentials, firestore

# ---------- CONFIGURATION ----------
SERIAL_PORT = os.getenv("SERIAL_PORT", "COM5")
BAUD_RATE = int(os.getenv("BAUD_RATE", "115200"))
CAMERA_ALERT_HOST = "127.0.0.1"
CAMERA_ALERT_PORT = 8765

BASE_DIR = Path(__file__).resolve().parent
CAMERA_SCRIPT = BASE_DIR / "vision_firebase.py"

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

# ---------- FIREBASE CONNECTION ----------
if not firebase_admin._apps:
    cred = credentials.Certificate(SERVICE_ACCOUNT)
    firebase_admin.initialize_app(cred)

db = firestore.client()

# ---------- SHARED STATE ----------
esp32 = None
serial_lock = threading.Lock()
camera_lock = threading.Lock()
camera_process = None
camera_session_id = None
camera_started_sessions = set()


def normalize_uid(value):
    return re.sub(r"[^0-9A-Fa-f]", "", value).upper()


def send_command(connection, command):
    with serial_lock:
        if connection is None or not connection.is_open:
            raise serial.SerialException("ESP32 serial connection is closed")

        connection.write((command + "\n").encode("utf-8"))
        connection.flush()


# ---------- AUTOMATIC CAMERA CONTROL ----------
def start_camera_for_session(session_id):
    global camera_process, camera_session_id

    with camera_lock:
        # Never launch a second camera for the same session.
        if session_id in camera_started_sessions:
            print("Camera already started for this session.")
            return

        if not CAMERA_SCRIPT.is_file():
            print("Camera script not found:", CAMERA_SCRIPT)
            return

        # Stop an old camera process if it is still running.
        if camera_process is not None and camera_process.poll() is None:
            if camera_session_id == session_id:
                return

            print("Stopping previous session's camera process...")
            camera_process.terminate()

            try:
                camera_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                camera_process.kill()
                camera_process.wait()

        try:
            camera_process = subprocess.Popen(
                [
                    sys.executable,
                    str(CAMERA_SCRIPT),
                    "--session-id",
                    str(session_id)
                ],
                cwd=str(BASE_DIR)
            )

            camera_session_id = session_id
            camera_started_sessions.add(session_id)

            print("Camera tracking launched for session:", session_id)

        except Exception as error:
            print("Could not start camera tracking:", error)


# ---------- CAMERA ALERT RELAY ----------
class CameraAlertHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/camera-alert":
            self.send_error(404)
            return

        try:
            send_command(esp32, "CAMERA_ALERT")

            body = b"Camera alert command sent to ESP32"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

            print("Camera alert command sent to ESP32.")

        except (serial.SerialException, OSError) as error:
            print("Camera alert command failed:", error)
            self.send_error(503, "ESP32 is not connected")

    def log_message(self, format, *args):
        pass


def start_camera_alert_server():
    try:
        server = ThreadingHTTPServer(
            (CAMERA_ALERT_HOST, CAMERA_ALERT_PORT),
            CameraAlertHandler
        )

        print(
            f"Camera alert relay ready at "
            f"http://{CAMERA_ALERT_HOST}:{CAMERA_ALERT_PORT}"
        )

        server.serve_forever()

    except OSError as error:
        print("Could not start camera alert relay:", error)


# ---------- STUDENT LOOKUP ----------
def find_student(card_uid):
    for doc in db.collection("students").stream():
        student = doc.to_dict()
        saved_uid = normalize_uid(str(student.get("card_uid", "")))

        if saved_uid == card_uid and student.get("active", True):
            return doc.id, student

    return None, None


# ---------- ATTENDANCE ----------
def record_attendance(card_uid, connection):
    student_id, student = find_student(card_uid)

    if not student:
        print("UNKNOWN CARD:", card_uid)
        send_command(connection, "UNKNOWN_CARD")
        return

    session_ref = db.collection("session_status").document(
        "current_session"
    )
    session = session_ref.get()

    if not session.exists:
        print("Session document not found.")
        send_command(connection, "NO_SESSION")
        return

    session_data = session.to_dict()

    if not session_data.get("session_active", False):
        print("No active session. Attendance not recorded.")
        send_command(connection, "NO_SESSION")
        return

    session_id = str(session_data.get("session_id", "current_session"))
    checkin_id = f"{session_id}_{student_id}"
    checkin_ref = db.collection("check_ins").document(checkin_id)

    if checkin_ref.get().exists:
        print(f"Already checked in: {student.get('name', student_id)}")
        send_command(connection, "DUPLICATE")
        return

    # Save attendance first.
    checkin_ref.set({
        "student_id": student.get("student_id", student_id),
        "name": student.get("name", "Unknown"),
        "card_uid": card_uid,
        "session_id": session_id,
        "timestamp": firestore.SERVER_TIMESTAMP,
        "status": "present",
        "source": "rfid"
    })

    print(f"Attendance recorded: {student.get('name', student_id)}")
    send_command(connection, "ATTENDANCE_OK")

    # Start camera only after attendance is successfully saved.
    start_camera_for_session(session_id)


# ---------- MAIN ----------
def main():
    global esp32

    print("SmartAttend AI - RFID Attendance Bridge")
    print("Camera script:", CAMERA_SCRIPT)
    print(f"Connecting to {SERIAL_PORT}...")

    relay_thread = threading.Thread(
        target=start_camera_alert_server,
        daemon=True
    )
    relay_thread.start()

    try:
        esp32 = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.2)
        time.sleep(2)
        esp32.reset_input_buffer()

        print("ESP32 connected.")
        print("Camera starts after the first successful check-in.")
        print("Press Ctrl+C to stop the RFID bridge.")

        last_uid = ""
        last_scan_time = 0

        while True:
            line = esp32.readline().decode(
                "utf-8", errors="ignore"
            ).strip()

            if not line:
                continue

            print("ESP32:", line)

            match = re.search(
                r"UID\s*:\s*([0-9A-Fa-f][0-9A-Fa-f :\-]*)",
                line,
                re.IGNORECASE
            )

            if not match:
                continue

            uid = normalize_uid(match.group(1))

            if len(uid) not in (8, 14, 20):
                print("Invalid UID format:", uid)
                continue

            now = time.time()

            if uid == last_uid and now - last_scan_time < 3:
                continue

            last_uid = uid
            last_scan_time = now

            print("Card scanned:", uid)

            try:
                record_attendance(uid, esp32)

            except Exception as error:
                print("Attendance error:", error)

                try:
                    send_command(esp32, "SYSTEM_ERROR")
                except (serial.SerialException, OSError):
                    print("Could not send error response.")

    except serial.SerialException as error:
        print("Serial connection error:", error)
        print(f"Close Arduino Serial Monitor and verify {SERIAL_PORT}.")

    except KeyboardInterrupt:
        print("\nStopping SmartAttend AI...")

    finally:
        # Ensure the camera doesn't remain running after the bridge exits.
        with camera_lock:
            if camera_process is not None and camera_process.poll() is None:
                camera_process.terminate()

                try:
                    camera_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    camera_process.kill()
                    camera_process.wait()

        if esp32 is not None and esp32.is_open:
            esp32.close()

        print("ESP32 serial connection closed.")


if __name__ == "__main__":
    main()
