
import os
import serial
import time

SERIAL_PORT = os.getenv("SERIAL_PORT", "COM5")
BAUD_RATE = int(os.getenv("BAUD_RATE", "115200"))

print("Starting SmartAttend AI serial test...", flush=True)

try:
    esp32 = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
    time.sleep(2)

    print(f"Connected to ESP32 on {SERIAL_PORT}!", flush=True)
    print("Scan your RFID card...", flush=True)

    while True:
        line = esp32.readline().decode("utf-8", errors="ignore").strip()
        if line:
            print("ESP32:", line, flush=True)

except serial.SerialException as e:
    print("Serial error:", e, flush=True)

except KeyboardInterrupt:
    print("\nTest stopped.", flush=True)

finally:
    if "esp32" in locals() and esp32.is_open:
        esp32.close()
