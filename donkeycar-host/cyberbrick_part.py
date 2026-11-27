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
Donkey Car Actuator Part for CyberBrick Drive-by-Wire (DBW).

Connects to the CyberBrick ESP32-C3 controller over USB CDC serial and
streams normalized steering and throttle commands at the Donkey Car loop rate (20 Hz).
"""

import time
import serial


class CyberBrickActuator:
    """
    Donkey Car part that interfaces with the CyberBrick DBW controller.
    """
    def __init__(self, port='/dev/ttyACM0', baudrate=115200, steering_trim=0.0, steering_scale=1.0, throttle_scale=1.0):
        self.port = port
        self.baudrate = baudrate
        self.steering_trim = steering_trim
        self.steering_scale = steering_scale
        self.throttle_scale = throttle_scale
        self.ser = None

        try:
            self.ser = serial.Serial(self.port, self.baudrate, timeout=0.05)
            time.sleep(0.5)  # Allow ESP32-C3 CDC handshake
            print(f"[CyberBrickActuator] Connected on {self.port} at {self.baudrate} baud.")
        except Exception as e:
            print(f"[CyberBrickActuator] Error connecting on {self.port}: {e}")

    def run(self, steering, throttle):
        """
        Receives normalized steering and throttle from Donkey Car framework [-1.0, 1.0]
        and transmits a newline-terminated ASCII packet to the CyberBrick.
        """
        if self.ser is None or not self.ser.is_open:
            return

        # Apply calibration, trim, and scaling
        s = (steering * self.steering_scale) + self.steering_trim
        t = throttle * self.throttle_scale

        # Clamp values to valid normalized bounds [-1.0, 1.0]
        s = max(-1.0, min(1.0, s))
        t = max(-1.0, min(1.0, t))

        # Format DBW ASCII packet: CMD,<angle>,<throttle>\n
        msg = f"CMD,{s:.2f},{t:.2f}\n"
        try:
            self.ser.write(msg.encode('ascii'))
        except Exception as e:
            print(f"[CyberBrickActuator] Serial write error: {e}")

    def shutdown(self):
        """
        Sends neutral failsafe command and cleanly releases the serial port.
        """
        if self.ser and self.ser.is_open:
            try:
                self.ser.write(b"CMD,0.00,0.00\n")
                time.sleep(0.05)
            except Exception:
                pass
            self.ser.close()
            print("[CyberBrickActuator] Cleanly shut down.")

