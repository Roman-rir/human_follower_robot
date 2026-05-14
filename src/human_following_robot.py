import atexit
import logging
import threading
import time

import cv2
from flask import Flask, Response, render_template_string
from picamera2 import Picamera2
import pyzbar.pyzbar as pyzbar
import RPi.GPIO as GPIO


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SERVO_PIN = 17
MOTOR_PINS = {
    "IN1": 27,
    "IN2": 22,
    "IN3": 23,
    "IN4": 24,
    "ENA": 25,
    "ENB": 12,
}
TRIG_PIN = 5
ECHO_PIN = 6


class UltrasonicSensor:
    def __init__(self, trig_pin, echo_pin):
        self.trig = trig_pin
        self.echo = echo_pin
        GPIO.setup(self.trig, GPIO.OUT)
        GPIO.setup(self.echo, GPIO.IN)
        GPIO.output(self.trig, False)
        time.sleep(0.1)

    def get_distance(self):
        GPIO.output(self.trig, True)
        time.sleep(0.00001)
        GPIO.output(self.trig, False)

        timeout = time.time() + 0.04
        start = time.time()
        while GPIO.input(self.echo) == 0:
            start = time.time()
            if start > timeout:
                return None

        end = time.time()
        while GPIO.input(self.echo) == 1:
            end = time.time()
            if end > timeout:
                return None

        duration = end - start
        distance = duration * 17150
        return round(distance, 2)


class RobotController:
    def __init__(self):
        self._setup_gpio()
        self._setup_servo()
        self._setup_motors()
        self.last_duty = None

    def _setup_gpio(self):
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)

    def _setup_servo(self):
        GPIO.setup(SERVO_PIN, GPIO.OUT)
        self.servo = GPIO.PWM(SERVO_PIN, 50)
        self.servo.start(0)
        time.sleep(0.5)

    def _setup_motors(self):
        for pin in MOTOR_PINS.values():
            GPIO.setup(pin, GPIO.OUT)
        self.left_pwm = GPIO.PWM(MOTOR_PINS["ENA"], 1000)
        self.right_pwm = GPIO.PWM(MOTOR_PINS["ENB"], 1000)
        self.left_pwm.start(0)
        self.right_pwm.start(0)

    def steer(self, angle):
        angle = max(-90, min(90, angle))
        duty = 2.5 + (angle + 90) * (10.0 / 180.0)
        duty = round(duty, 1)

        if duty != self.last_duty:
            self.servo.ChangeDutyCycle(duty)
            time.sleep(0.15)
            self.servo.ChangeDutyCycle(0)
            self.last_duty = duty

    def move_forward(self, speed=50):
        speed = max(30, min(70, speed))
        self.left_pwm.ChangeDutyCycle(speed)
        self.right_pwm.ChangeDutyCycle(speed)
        GPIO.output(MOTOR_PINS["IN1"], True)
        GPIO.output(MOTOR_PINS["IN2"], False)
        GPIO.output(MOTOR_PINS["IN3"], True)
        GPIO.output(MOTOR_PINS["IN4"], False)

    def stop_motors(self):
        GPIO.output(MOTOR_PINS["IN1"], False)
        GPIO.output(MOTOR_PINS["IN2"], False)
        GPIO.output(MOTOR_PINS["IN3"], False)
        GPIO.output(MOTOR_PINS["IN4"], False)
        self.left_pwm.ChangeDutyCycle(0)
        self.right_pwm.ChangeDutyCycle(0)

    def cleanup(self):
        self.stop_motors()
        self.steer(0)
        self.servo.stop()
        self.left_pwm.stop()
        self.right_pwm.stop()
        GPIO.cleanup()


class QRCodeTracker:
    def __init__(self):
        self.target_size = 150
        self.last_seen_time = 0
        self.timeout = 3.0

    def detect_qr(self, frame):
        decoded = pyzbar.decode(frame)
        for code in decoded:
            data = code.data.decode("utf-8")
            if data.strip().upper() == "A":
                x, y, w, h = code.rect
                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.putText(
                    frame,
                    "QR A",
                    (x, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 255, 0),
                    2,
                )
                return {
                    "center": (x + w // 2, y + h // 2),
                    "size": max(w, h),
                    "data": data,
                }
        return None


class CameraSystem:
    def __init__(self, robot):
        self.camera = Picamera2()
        self.stream = Flask(__name__)
        self.frame = None
        self.lock = threading.Lock()
        self.robot = robot
        self.mode = {
            "manual": False,
            "speed": 50,
            "auto_speed": 40,
        }

        config = self.camera.create_preview_configuration(main={"size": (640, 480)})
        self.camera.configure(config)

        self.stream.add_url_rule("/", "index", self._index)
        self.stream.add_url_rule("/video_feed", "video_feed", self._video_feed)
        self.stream.add_url_rule("/control/<path:action>", "control", self._control)

    def start(self):
        self.camera.start()
        time.sleep(2)
        threading.Thread(
            target=self.stream.run,
            kwargs={"host": "0.0.0.0", "port": 2204},
            daemon=True,
        ).start()

    def get_frame(self):
        frame = self.camera.capture_array()
        return cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

    def update_stream(self, frame):
        with self.lock:
            self.frame = frame.copy()

    def _index(self):
        manual_display = "block" if self.mode["manual"] else "none"
        auto_display = "block" if not self.mode["manual"] else "none"
        manual_js_flag = "true" if self.mode["manual"] else "false"
        return render_template_string(
            f"""
            <html>
            <head>
                <title>QR Tracking Robot</title>
                <style>
                    body {{ font-family: Arial, sans-serif; text-align: center; }}
                    button {{ margin: 5px; padding: 10px; font-size: 16px; min-width: 100px; }}
                    #manualControls, #autoControls {{ margin: 20px auto; max-width: 500px; }}
                    #manualControls {{ display: {manual_display}; }}
                    #autoControls {{ display: {auto_display}; }}
                    .slider-container {{ margin: 15px 0; }}
                    .status {{ margin: 10px; font-weight: bold; }}
                </style>
            </head>
            <body>
                <h1>QR Tracking Robot Controller</h1>
                <div class="status">Current Mode: {'MANUAL' if self.mode['manual'] else 'AUTO'}</div>
                <img src="/video_feed" width="640"><br>

                <button onclick="sendCommand('toggle')" style="background: {'#ff5555' if self.mode['manual'] else '#55ff55'};">
                    Switch to {'AUTO' if self.mode['manual'] else 'MANUAL'}
                </button>

                <div id="manualControls">
                    <div class="slider-container">
                        <label for="speedRange">Manual Speed: <span id="speedVal">{self.mode['speed']}</span></label><br>
                        <input type="range" id="speedRange" min="30" max="70" value="{self.mode['speed']}" step="1">
                    </div>
                    <button onclick="sendCommand('forward')">Forward (W)</button><br>
                    <button onclick="sendCommand('left')">Left (A)</button>
                    <button onclick="sendCommand('stop')">Stop (S)</button>
                    <button onclick="sendCommand('right')">Right (D)</button>
                    <button onclick="sendCommand('center')">Center</button>
                </div>

                <div id="autoControls">
                    <div class="slider-container">
                        <label for="autoSpeedRange">Auto Speed: <span id="autoSpeedVal">{self.mode['auto_speed']}</span></label><br>
                        <input type="range" id="autoSpeedRange" min="30" max="70" value="{self.mode['auto_speed']}" step="1">
                    </div>
                    <button onclick="sendCommand('stop')" style="background: #ff5555;">Emergency Stop (S)</button>
                </div>

                <script>
                    let speed = {self.mode['speed']};
                    let autoSpeed = {self.mode['auto_speed']};
                    const speedRange = document.getElementById('speedRange');
                    const speedVal = document.getElementById('speedVal');
                    const autoSpeedRange = document.getElementById('autoSpeedRange');
                    const autoSpeedVal = document.getElementById('autoSpeedVal');

                    speedRange.addEventListener('input', () => {{
                        speed = speedRange.value;
                        speedVal.textContent = speed;
                        fetch(`/control/speed/${{speed}}`);
                    }});

                    autoSpeedRange.addEventListener('input', () => {{
                        autoSpeed = autoSpeedRange.value;
                        autoSpeedVal.textContent = autoSpeed;
                        fetch(`/control/auto_speed/${{autoSpeed}}`);
                    }});

                    function sendCommand(action) {{
                        if (action === 'toggle') {{
                            fetch('/control/toggle')
                                .then(response => {{
                                    if (response.ok) {{
                                        window.location.reload();
                                    }}
                                }});
                        }} else {{
                            fetch('/control/' + action);
                        }}
                    }}

                    document.addEventListener('keydown', function(event) {{
                        if (!{manual_js_flag}) return;
                        const key = event.key.toLowerCase();
                        if (['w', 'a', 's', 'd'].includes(key)) {{
                            event.preventDefault();
                            const cmd = {{'w': 'forward', 'a': 'left', 's': 'stop', 'd': 'right'}}[key];
                            sendCommand(cmd);
                        }}
                    }});
                </script>
            </body>
            </html>
            """
        )

    def _video_feed(self):
        def generate():
            while True:
                with self.lock:
                    if self.frame is None:
                        continue
                    ret, jpeg = cv2.imencode(".jpg", self.frame)
                    if not ret:
                        continue
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpeg.tobytes() + b"\r\n"
                )

        return Response(generate(), mimetype="multipart/x-mixed-replace; boundary=frame")

    def _control(self, action):
        if action == "toggle":
            self.mode["manual"] = not self.mode["manual"]
            self.robot.stop_motors()
            self.robot.steer(0)
            logger.info("Mode toggled to %s", "Manual" if self.mode["manual"] else "Auto")
            return Response(status=204)

        if action.startswith("speed/"):
            try:
                speed_val = int(action.split("/")[1])
                self.mode["speed"] = max(30, min(70, speed_val))
                logger.info("Manual speed set to %s", self.mode["speed"])
            except Exception as exc:
                logger.error("Failed to set speed: %s", exc)

        elif action.startswith("auto_speed/"):
            try:
                speed_val = int(action.split("/")[1])
                self.mode["auto_speed"] = max(30, min(70, speed_val))
                logger.info("Auto speed set to %s", self.mode["auto_speed"])
            except Exception as exc:
                logger.error("Failed to set auto speed: %s", exc)

        elif self.mode["manual"]:
            if action == "forward":
                self.robot.move_forward(self.mode["speed"])
            elif action == "stop":
                self.robot.stop_motors()
            elif action == "left":
                self.robot.steer(-30)
            elif action == "right":
                self.robot.steer(30)
            elif action == "center":
                self.robot.steer(0)

        elif action == "stop":
            self.robot.stop_motors()

        return "", 204


def main():
    GPIO.setmode(GPIO.BCM)
    robot = RobotController()
    camera = CameraSystem(robot)
    tracker = QRCodeTracker()
    ultrasonic = UltrasonicSensor(TRIG_PIN, ECHO_PIN)

    atexit.register(robot.cleanup)
    camera.start()

    logger.info("Starting QR tracking robot...")

    try:
        while True:
            frame = camera.get_frame()
            if frame is None:
                continue

            qr_data = tracker.detect_qr(frame)
            distance = ultrasonic.get_distance()

            if not camera.mode["manual"] and qr_data:
                tracker.last_seen_time = time.time()
                center_x, _ = qr_data["center"]
                qr_size = qr_data["size"]
                frame_center = frame.shape[1] // 2

                if center_x < frame_center - 50:
                    robot.steer(-30)
                elif center_x > frame_center + 50:
                    robot.steer(30)
                else:
                    robot.steer(0)

                if qr_size < tracker.target_size - 20:
                    if distance is not None and distance > 20:
                        robot.move_forward(camera.mode["auto_speed"])
                    else:
                        robot.stop_motors()
                        logger.info("Obstacle detected at %s cm", distance)
                else:
                    robot.stop_motors()
            elif not camera.mode["manual"] and time.time() - tracker.last_seen_time > tracker.timeout:
                robot.stop_motors()
                robot.steer(0)

            if distance is not None:
                cv2.putText(
                    frame,
                    f"Distance: {distance}cm",
                    (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 0, 0),
                    2,
                )
            cv2.putText(
                frame,
                f"Mode: {'MANUAL' if camera.mode['manual'] else 'AUTO'}",
                (10, 90),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 255),
                2,
            )
            cv2.putText(
                frame,
                f"Target Size: {tracker.target_size}px",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2,
            )
            cv2.line(
                frame,
                (frame.shape[1] // 2, 0),
                (frame.shape[1] // 2, frame.shape[0]),
                (0, 0, 255),
                1,
            )

            camera.update_stream(frame)

    except KeyboardInterrupt:
        logger.info("Shutting down...")
    finally:
        robot.cleanup()
        logger.info("Robot stopped")


if __name__ == "__main__":
    main()
