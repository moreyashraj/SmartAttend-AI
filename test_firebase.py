import os
import firebase_admin
from firebase_admin import credentials, firestore

SERVICE_ACCOUNT = (
    os.getenv("FIREBASE_SERVICE_ACCOUNT")
    or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
)

if not SERVICE_ACCOUNT:
    raise RuntimeError(
        "Missing Firebase credentials. Set FIREBASE_SERVICE_ACCOUNT "
        "(or GOOGLE_APPLICATION_CREDENTIALS) to your service-account JSON path."
    )

cred = credentials.Certificate(SERVICE_ACCOUNT)

firebase_admin.initialize_app(cred)
db = firestore.client()

db.collection("camera_events").add({
    "track_id": 99,
    "event_type": "connection_test",
    "review_required": False,
    "timestamp": firestore.SERVER_TIMESTAMP
})

print("Firebase connection successful!")