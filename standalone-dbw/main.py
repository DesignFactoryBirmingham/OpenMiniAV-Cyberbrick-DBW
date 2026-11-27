# MIT License
#
# Copyright (c) 2026 Design Factory Birmingham, Aston University
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""
OpenMiniAV CyberBrick Standalone MicroPython DBW Controller.

Converts an ESP32-C3 CyberBrick chassis controller into a dedicated,
serial-controlled Drive-by-Wire actuator for host computers (Raspberry Pi,
Donkey Car, ROS 2, Jetson).

Pin Configuration (CyberBrick ESP32-C3):
  - GPIO 3: Steering Servo (PWM 50 Hz)
  - GPIO 4: Motor 1 IN1 (PWM)
  - GPIO 5: Motor 1 IN2 (PWM)
  - GPIO 6: Motor 2 IN1 (PWM)
  - GPIO 7: Motor 2 IN2 (PWM)
  - GPIO 8: Status RGB NeoPixel (WS2812)

Serial Protocol:
  - Format: CMD,<angle>,<throttle>\\n
  - <angle>: Float in [-1.0, 1.0] (-1.0=Full Left, 0.0=Center, 1.0=Full Right)
  - <throttle>: Float in [-1.0, 1.0] (-1.0=Full Reverse, 0.0=Stop, 1.0=Full Forward)
"""

import sys
import time
import select
import machine
import neopixel
import uasyncio

# ---------------------------------------------------------------------------
# Hardware Calibration & Configuration
# ---------------------------------------------------------------------------
CONFIG = {
    # Steering Servo Calibration
    "servo_pin": 3,
    "servo_center_deg": 90,     # Neutral angle in degrees
    "servo_range_deg": 55,      # Deflection limit (90 - 55 = 35 deg, 90 + 55 = 145 deg)
    
    # Motor Calibration
    "motor1_pin1": 4,
    "motor1_pin2": 5,
    "motor2_pin1": 6,
    "motor2_pin2": 7,
    "motor1_invert": True,      # Inverted due to opposing mechanical axle gearing
    "motor2_invert": False,
    "motor_pwm_freq": 1000,     # PWM frequency in Hz for machine.PWM
    
    # Status LED
    "led_pin": 8,
    
    # Failsafe Watchdog
    "watchdog_timeout_ms": 500, # Zero throttle and center steering if silent
}


# ---------------------------------------------------------------------------
# Actuator Drivers
# ---------------------------------------------------------------------------
class CyberBrickServo:
    """Controls the steering servo using standard 50 Hz PWM pulses."""
    def __init__(self, pin=CONFIG["servo_pin"], center=CONFIG["servo_center_deg"], angle_range=CONFIG["servo_range_deg"]):
        self.center = center
        self.range = angle_range
        self.pwm = machine.PWM(machine.Pin(pin), freq=50)
        self.set_normalized(0.0)

    def set_angle(self, angle):
        """Sets servo angle clamped to symmetric physical limits [35 deg, 145 deg]."""
        min_angle = self.center - self.range
        max_angle = self.center + self.range
        angle = max(min_angle, min(max_angle, angle))
        # 50 Hz period = 20ms. Standard 10-bit duty: 25 (~0.5ms) to 127 (~2.5ms)
        duty_10bit = int((angle * 102.0 / 180.0) + 25.0)
        try:
            self.pwm.duty(duty_10bit)
        except AttributeError:
            self.pwm.duty_u16(int(duty_10bit * 65535 / 1023))

    def set_normalized(self, norm):
        """Maps normalized steering input [-1.0, 1.0] to servo angle."""
        norm = max(-1.0, min(1.0, norm))
        angle = self.center + (norm * self.range)
        self.set_angle(angle)

    def center_servo(self):
        self.set_angle(self.center)


class CyberBrickMotors:
    """
    Controls dual H-bridge DC motors.
    Supports both factory CyberBrick firmware (easypwm) and generic vanilla MicroPython (machine.PWM).
    """
    def __init__(self):
        self.use_easypwm = False
        try:
            import easypwm
            self.easypwm = easypwm
            self.easypwm.init()
            self.easypwm.config(0, CONFIG["motor1_pin1"])
            self.easypwm.config(1, CONFIG["motor1_pin2"])
            self.easypwm.config(2, CONFIG["motor2_pin1"])
            self.easypwm.config(3, CONFIG["motor2_pin2"])
            self.use_easypwm = True
        except ImportError:
            # Fall back to standard MicroPython machine.PWM
            freq = CONFIG["motor_pwm_freq"]
            self.m1_p1 = machine.PWM(machine.Pin(CONFIG["motor1_pin1"]), freq=freq)
            self.m1_p2 = machine.PWM(machine.Pin(CONFIG["motor1_pin2"]), freq=freq)
            self.m2_p1 = machine.PWM(machine.Pin(CONFIG["motor2_pin1"]), freq=freq)
            self.m2_p2 = machine.PWM(machine.Pin(CONFIG["motor2_pin2"]), freq=freq)
        self.stop()

    def _apply_motor(self, p1_ch, p2_ch, p1_pwm, p2_pwm, power):
        """Sets power for a single H-bridge channel (power between -1.0 and 1.0)."""
        power = max(-1.0, min(1.0, power))
        if self.use_easypwm:
            if power > 0.0:
                self.easypwm.duty(p1_ch, power * 100.0)
                self.easypwm.duty(p2_ch, 0.0)
            elif power < 0.0:
                self.easypwm.duty(p1_ch, 0.0)
                self.easypwm.duty(p2_ch, -power * 100.0)
            else:
                self.easypwm.duty(p1_ch, 100.0)
                self.easypwm.duty(p2_ch, 100.0)
        else:
            if power > 0.0:
                duty = int(power * 1023)
                p1_pwm.duty(duty)
                p2_pwm.duty(0)
            elif power < 0.0:
                duty = int(-power * 1023)
                p1_pwm.duty(0)
                p2_pwm.duty(duty)
            else:
                # Active brake / stop
                p1_pwm.duty(1023)
                p2_pwm.duty(1023)

    def set_throttle(self, throttle):
        """Sets normalized throttle [-1.0, 1.0] across both motors with polarity adjustments."""
        t1 = -throttle if CONFIG["motor1_invert"] else throttle
        t2 = -throttle if CONFIG["motor2_invert"] else throttle

        if self.use_easypwm:
            self._apply_motor(0, 1, None, None, t1)
            self._apply_motor(2, 3, None, None, t2)
        else:
            self._apply_motor(None, None, self.m1_p1, self.m1_p2, t1)
            self._apply_motor(None, None, self.m2_p1, self.m2_p2, t2)

    def stop(self):
        """Brakes both motors to a complete stop."""
        if self.use_easypwm:
            self.easypwm.duty(0, 100.0)
            self.easypwm.duty(1, 100.0)
            self.easypwm.duty(2, 100.0)
            self.easypwm.duty(3, 100.0)
        else:
            self.m1_p1.duty(1023)
            self.m1_p2.duty(1023)
            self.m2_p1.duty(1023)
            self.m2_p2.duty(1023)


class CyberBrickLED:
    """Status RGB NeoPixel on GPIO 8."""
    COLOR_IDLE = (15, 15, 15)      # Dim white (standby / watchdog idle)
    COLOR_ACTIVE = (0, 80, 0)      # Green (receiving live DBW commands)
    COLOR_FAILSAFE = (80, 20, 0)   # Amber (watchdog timed out)

    def __init__(self, pin=CONFIG["led_pin"]):
        self.np = neopixel.NeoPixel(machine.Pin(pin, machine.Pin.OUT), 1)
        self.current_color = None
        self.set_color(self.COLOR_IDLE)

    def set_color(self, color):
        if self.current_color != color:
            self.current_color = color
            self.np[0] = color
            self.np.write()


# ---------------------------------------------------------------------------
# Core Drive-by-Wire Runtime
# ---------------------------------------------------------------------------
class CyberBrickDBW:
    def __init__(self):
        self.servo = CyberBrickServo()
        self.motors = CyberBrickMotors()
        self.led = CyberBrickLED()
        
        self.last_cmd_ms = 0
        self.active = False
        
        # Setup non-blocking USB CDC stdin polling
        self.poll = select.poll()
        self.poll.register(sys.stdin, select.POLLIN)

    async def serial_reader_task(self):
        """Non-blocking reader consuming ASCII packets from USB CDC."""
        buf = ""
        while True:
            try:
                while self.poll.poll(0):
                    char = sys.stdin.read(1)
                    if not char:
                        break
                    if char == "\n":
                        line = buf.strip()
                        buf = ""
                        self._process_command(line)
                    elif char != "\r":
                        buf += char
            except Exception:
                buf = ""
            await uasyncio.sleep(0.005)

    def _process_command(self, line):
        """Parses: CMD,<angle>,<throttle>"""
        if not line.startswith("CMD,"):
            return
        try:
            parts = line.split(",")
            if len(parts) >= 3:
                steer = float(parts[1])
                throttle = float(parts[2])
                
                # Apply commands immediately to hardware
                self.servo.set_normalized(steer)
                self.motors.set_throttle(throttle)
                
                self.last_cmd_ms = time.ticks_ms()
                self.active = True
                self.led.set_color(CyberBrickLED.COLOR_ACTIVE)
        except (ValueError, IndexError):
            pass

    async def watchdog_task(self):
        """Ensures motors and steering failsafe to neutral if host stops transmitting."""
        timeout_ms = CONFIG["watchdog_timeout_ms"]
        while True:
            now = time.ticks_ms()
            if self.active and time.ticks_diff(now, self.last_cmd_ms) > timeout_ms:
                # Failsafe event: zero actuators
                self.motors.stop()
                self.servo.center_servo()
                self.active = False
                self.led.set_color(CyberBrickLED.COLOR_IDLE)
            await uasyncio.sleep(0.02)


def main():
    print("[CyberBrick DBW] Initializing MicroPython DBW Controller...")
    dbw = CyberBrickDBW()
    print("[CyberBrick DBW] Ready. Listening on USB CDC at 115200 baud.")
    
    loop = uasyncio.get_event_loop()
    loop.create_task(dbw.serial_reader_task())
    loop.create_task(dbw.watchdog_task())
    loop.run_forever()


if __name__ == "__main__":
    main()

