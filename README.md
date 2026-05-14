# Human Following Smart Trolley

This repository contains the project code and report for a Raspberry Pi based smart grocery trolley. The trolley can follow a specific user carrying QR code `A`, stop when an obstacle is nearby, measure item weight with an HX711 load cell, generate a QR code for the measured weight, and scan/log QR codes through a small Flask web app.

## Project Features

- Human following using Raspberry Pi Camera, QR detection, servo steering, and DC motor control.
- Obstacle detection with an HC-SR04 ultrasonic sensor.
- Weight measurement using a load cell and HX711 amplifier.
- QR generation for measured weight on an ST7735 display.
- QR scanning dashboard that logs scan data to `Database.csv`.

## Hardware

- Raspberry Pi 3 Model B
- Raspberry Pi Camera Module V2
- Load cell with HX711 amplifier
- HC-SR04 ultrasonic sensor
- ST7735 display
- Two DC motors
- L298N motor driver
- Servo motor
- Breadboard, wiring, buck converter, and battery supply

## Repository Layout

```text
src/
  human_following_robot.py  # QR target following, obstacle detection, web controls
  weight_qr_display.py      # HX711 weight reading and QR display
  qr_scan_web.py            # IP-camera QR scanner and Flask log page
templates/
  index.html                # QR scan log page
docs/
  Project report Robotics(1).pdf
requirements.txt
```

## Setup

Install the Python dependencies on the Raspberry Pi:

```bash
python3 -m pip install -r requirements.txt
```

Some hardware packages, especially `picamera2`, `RPi.GPIO`, and display drivers, are Raspberry Pi specific. Install missing system packages with `apt` when needed.

## Run

Human-following robot controller:

```bash
python3 src/human_following_robot.py
```

Weight measurement and QR display:

```bash
python3 src/weight_qr_display.py
```

QR scanner dashboard:

```bash
python3 src/qr_scan_web.py
```

The robot controller serves its control page on port `2204`. The QR scanner dashboard serves its page on port `5000`.

## Notes

- The human-following code tracks QR code data `A`.
- The obstacle threshold is `20 cm`.
- The weight calibration factor in the report is `-2.77`; recalibrate this value for your own load cell.
- The QR scanner uses an IP camera URL in `src/qr_scan_web.py`; update it for your phone or camera stream.
