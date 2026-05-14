import csv
import threading
import time
from datetime import datetime

import cv2
from flask import Flask, render_template


app = Flask(__name__, template_folder="../templates")

IP_CAMERA_URL = "http://192.168.159.126:8080/video"
cap = cv2.VideoCapture(IP_CAMERA_URL)
detector = cv2.QRCodeDetector()

scan_log = []
last_scanned_data = ""
last_scan_time = 0


def scan_qr():
    global last_scanned_data, last_scan_time

    while True:
        ret, img = cap.read()
        if not ret:
            time.sleep(0.1)
            continue

        data, bbox, _ = detector.detectAndDecode(img)
        if bbox is not None and data:
            timestamp = datetime.now().strftime("%d-%b-%Y %H:%M:%S")

            if data != last_scanned_data or (time.time() - last_scan_time) > 5:
                print("Scanned:", data, timestamp)
                scan_log.append((data, timestamp))

                with open("Database.csv", mode="a", newline="", encoding="utf-8") as csvfile:
                    csv_writer = csv.writer(csvfile, delimiter=",", quotechar='"', quoting=csv.QUOTE_ALL)
                    csv_writer.writerow([data, timestamp])

                last_scanned_data = data
                last_scan_time = time.time()


@app.route("/")
def index():
    return render_template("index.html", data=scan_log[::-1])


if __name__ == "__main__":
    thread = threading.Thread(target=scan_qr, daemon=True)
    thread.start()
    app.run(host="0.0.0.0", port=5000, debug=False)
