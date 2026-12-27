/*
  SmartAttend AI — RC522 + ESP32 producer template

  Wiring depends on your ESP32 board. Verify your board's SPI pins before
  powering the RC522. This sketch demonstrates the event contract and
  serial output; it intentionally does not embed Firebase admin credentials.

  Recommended architecture:
    ESP32 -> authenticated API / secure integration layer -> Firebase

  Required event fields:
    event_id, event_type, session_id, card_uid, student_id, timestamp,
    status, source

  The RFID UID alone should be mapped to a student by a trusted integration
  layer. Do not trust a browser-provided student_id blindly.
*/

#include <SPI.h>
#include <MFRC522.h>

#define SS_PIN 5
#define RST_PIN 22

MFRC522 rfid(SS_PIN, RST_PIN);

void setup() {
  Serial.begin(115200);
  SPI.begin();
  rfid.PCD_Init();
  Serial.println("SmartAttend RFID reader ready");
}

void loop() {
  if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) {
    delay(50);
    return;
  }

  String uid = "";
  for (byte i = 0; i < rfid.uid.size; i++) {
    if (rfid.uid.uidByte[i] < 0x10) uid += "0";
    uid += String(rfid.uid.uidByte[i], HEX);
  }
  uid.toUpperCase();

  Serial.print("RFID UID: ");
  Serial.println(uid);

  // TODO:
  // 1. Get the active session_id from your trusted integration layer.
  // 2. Resolve uid -> student_id using the registered students mapping.
  // 3. Prevent duplicate check-in for the same student/session.
  // 4. POST a normalized check-in event to your authenticated endpoint.
  //
  // Example JSON:
  // {
  //   "event_type":"check_in",
  //   "session_id":"SESSION001",
  //   "card_uid":"A1B2C3D4",
  //   "student_id":"STU001",
  //   "timestamp":1792100000000,
  //   "status":"checked_in",
  //   "source":"esp32"
  // }

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
  delay(500);
}
