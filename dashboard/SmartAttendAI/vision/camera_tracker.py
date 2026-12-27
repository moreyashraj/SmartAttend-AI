"""
SmartAttend AI camera integration template.

This file is intentionally a producer-side reference, not a fake camera.
Install:
  pip install opencv-python ultralytics firebase-admin flask

For the TechExpo, connect this to your real YOLO + ByteTrack/BoT-SORT
pipeline. Do not add student_id to camera events unless a separately
verified identity-association component exists.
"""

import os
import time
from datetime import datetime, timezone

# Example normalized event shape:
def camera_event(event_id, event_type, session_id, track_id=None, quality=None):
    event = {
        "event_id": event_id,
        "event_type": event_type,
        "session_id": session_id,
        "timestamp": int(time.time() * 1000),
        "source": "python_vision",
        "review_status": "pending" if event_type == "PERSON_EXITED" else "reviewed",
    }
    if track_id is not None:
        event["track_id"] = int(track_id)
    if quality is not None:
        event["quality"] = float(quality)
    return event

# Recommended status payload:
def camera_status(connected, people_count, active_track_ids, system_status="running"):
    now = int(time.time() * 1000)
    return {
        "connected": bool(connected),
        "last_heartbeat": now,
        "last_event_timestamp": now,
        "people_count": int(people_count),
        "active_track_ids": [int(x) for x in active_track_ids],
        "system_status": system_status,
    }

# IMPORTANT:
# - TRACK_LOST means the tracker lost a person.
# - PERSON_EXITED should only be emitted when your configured exit
#   boundary/logic indicates an actual possible exit.
# - Never infer a student identity from track_id alone.
#
# Firebase write pseudocode:
#
# db.reference(f"camera_events/{event['event_id']}").set(event)
# db.reference("camera_status").set(camera_status(...))
#
# Keep Firebase Admin credentials on the Python/server side only.
