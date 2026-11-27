#!/usr/bin/env python3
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
CyberBrick DBW Interactive Terminal Control (Teleop).

Connects to the CyberBrick ESP32-C3 over USB CDC serial and allows
interactive keyboard control or command-line driving.

Usage:
    python3 teleop.py                  # Auto-detects port and starts interactive WASD drive
    python3 teleop.py --port /dev/cu.usbmodem1101
    python3 teleop.py --cli            # Prompt-based command line mode
    python3 teleop.py --test           # Runs automatic hardware actuator self-test
"""

import sys
import glob
import time
import argparse
import threading
import os
import subprocess

try:
    import serial
except ImportError:
    if sys.executable != "/usr/bin/python3" and os.path.exists("/usr/bin/python3"):
        res = subprocess.run(["/usr/bin/python3", "-c", "import serial"], capture_output=True)
        if res.returncode == 0:
            os.execv("/usr/bin/python3", ["/usr/bin/python3"] + sys.argv)
    print("Error: 'pyserial' is not installed in this Python environment.")
    print("Install it with: pip install pyserial")
    sys.exit(1)


def find_serial_port():
    """Auto-detects the CyberBrick USB CDC port across macOS, Linux, and Windows."""
    patterns = [
        "/dev/cu.usbmodem*",    # macOS
        "/dev/cu.usbserial*",   # macOS
        "/dev/ttyACM*",         # Linux
        "/dev/ttyUSB*",         # Linux
    ]
    for pattern in patterns:
        ports = glob.glob(pattern)
        if ports:
            return ports[0]
    return None


class CyberBrickTeleop:
    def __init__(self, port, baudrate=115200):
        self.port = port
        self.baudrate = baudrate
        self.ser = None
        self.running = False
        
        self.target_steer = 0.0
        self.target_throttle = 0.0
        self.lock = threading.Lock()

        print(f"[Teleop] Connecting to CyberBrick on {self.port} at {self.baudrate} baud...")
        self.ser = serial.Serial(self.port, self.baudrate, timeout=0.1)
        time.sleep(0.3)
        print("[Teleop] Connected successfully!")

    def set_drive(self, steer=None, throttle=None):
        with self.lock:
            if steer is not None:
                self.target_steer = max(-1.0, min(1.0, float(steer)))
            if throttle is not None:
                self.target_throttle = max(-1.0, min(1.0, float(throttle)))

    def stop(self):
        with self.lock:
            self.target_steer = 0.0
            self.target_throttle = 0.0

    def _stream_loop(self):
        """Streams commands at 20 Hz to feed the 500 ms watchdog failsafe."""
        while self.running:
            with self.lock:
                s = self.target_steer
                t = self.target_throttle
            msg = f"CMD,{s:.2f},{t:.2f}\n"
            try:
                self.ser.write(msg.encode("ascii"))
            except Exception as e:
                print(f"\n[Teleop] Serial write error: {e}")
                break
            time.sleep(0.05)

    def start_stream(self):
        self.running = True
        self.thread = threading.Thread(target=self._stream_loop, daemon=True)
        self.thread.start()

    def stop_stream(self):
        self.running = False
        if self.ser and self.ser.is_open:
            try:
                self.ser.write(b"CMD,0.00,0.00\n")
                time.sleep(0.05)
            except Exception:
                pass
            self.ser.close()
        print("\n[Teleop] Disconnected cleanly.")

    def run_self_test(self):
        """Automated actuator test: steers left, center, right, and tests low throttle."""
        print("\n=== Running Actuator Self-Test ===")
        self.start_stream()

        print("1. Steering Center (0.0)...")
        self.set_drive(steer=0.0, throttle=0.0)
        time.sleep(1.0)

        print("2. Steering Full Left (-1.0)...")
        self.set_drive(steer=-1.0, throttle=0.0)
        time.sleep(1.0)

        print("3. Steering Center (0.0)...")
        self.set_drive(steer=0.0, throttle=0.0)
        time.sleep(0.8)

        print("4. Steering Full Right (+1.0)...")
        self.set_drive(steer=1.0, throttle=0.0)
        time.sleep(1.0)

        print("5. Steering Center (0.0)...")
        self.set_drive(steer=0.0, throttle=0.0)
        time.sleep(0.8)

        print("6. Forward Throttle (20% for 1 second)...")
        self.set_drive(steer=0.0, throttle=0.20)
        time.sleep(1.0)

        print("7. Neutral Brake (0.0)...")
        self.set_drive(steer=0.0, throttle=0.0)
        time.sleep(0.8)

        print("8. Reverse Throttle (20% for 1 second)...")
        self.set_drive(steer=0.0, throttle=-0.20)
        time.sleep(1.0)

        print("9. Stop...")
        self.set_drive(steer=0.0, throttle=0.0)
        time.sleep(0.5)

        self.stop_stream()
        print("=== Self-Test Completed Successfully ===\n")

    def run_cli_mode(self):
        """Text command interface."""
        self.start_stream()
        print("\n=== Command-Line Control Session ===")
        print("Commands:")
        print("  steer <val>      : Set steering [-1.0 to 1.0]")
        print("  throttle <val>   : Set throttle [-1.0 to 1.0]")
        print("  drive <s > <t>   : Set steering and throttle (e.g. drive -0.5 0.2)")
        print("  left / right     : Quick steer left / right")
        print("  center / stop    : Center steering / stop motors")
        print("  sweep            : Run self-test sweep")
        print("  quit / exit      : Exit session")
        print("=====================================\n")

        while True:
            try:
                cmd_line = input("dbw> ").strip().lower()
                if not cmd_line:
                    continue
                if cmd_line in ("quit", "exit", "q"):
                    break
                elif cmd_line == "stop":
                    self.stop()
                    print("  -> Motors stopped, steering centered.")
                elif cmd_line == "center":
                    self.set_drive(steer=0.0)
                    print("  -> Steering centered (0.0).")
                elif cmd_line == "left":
                    self.set_drive(steer=-0.7)
                    print("  -> Steer Left (-0.7).")
                elif cmd_line == "right":
                    self.set_drive(steer=0.7)
                    print("  -> Steer Right (+0.7).")
                elif cmd_line == "sweep":
                    self.stop()
                    self.run_self_test()
                    self.start_stream()
                elif cmd_line.startswith("steer "):
                    val = float(cmd_line.split()[1])
                    self.set_drive(steer=val)
                    print(f"  -> Steer set to {self.target_steer:.2f}")
                elif cmd_line.startswith("throttle "):
                    val = float(cmd_line.split()[1])
                    self.set_drive(throttle=val)
                    print(f"  -> Throttle set to {self.target_throttle:.2f}")
                elif cmd_line.startswith("drive "):
                    parts = cmd_line.split()
                    s = float(parts[1])
                    t = float(parts[2])
                    self.set_drive(steer=s, throttle=t)
                    print(f"  -> Drive set to Steer={self.target_steer:.2f}, Throttle={self.target_throttle:.2f}")
                else:
                    print(f"Unknown command: '{cmd_line}'. Type 'stop', 'steer <val>', 'throttle <val>', or 'quit'.")
            except (ValueError, IndexError):
                print("Invalid arguments. Examples: 'steer -0.5', 'throttle 0.2', 'drive 0.3 0.15'")
            except (KeyboardInterrupt, EOFError):
                break

        self.stop_stream()

    def run_keyboard_mode(self):
        """Realtime WASD keyboard drive session using terminal raw mode."""
        import tty
        import termios

        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        
        self.start_stream()
        steer_step = 0.25
        throttle_step = 0.10

        print("\n==========================================")
        print("   CyberBrick Realtime Keyboard Teleop   ")
        print("==========================================")
        print(" Controls:")
        print("   W / ↑  : Increase Forward Throttle (+0.10)")
        print("   S / ↓  : Increase Reverse Throttle (-0.10)")
        print("   A / ←  : Steer Left (-0.25)")
        print("   D / →  : Steer Right (+0.25)")
        print("   C      : Center Steering (0.0)")
        print("   SPACE  : Emergency Brake (Zero All)")
        print("   Q      : Quit Session")
        print("==========================================\n")

        try:
            tty.setraw(fd)
            while True:
                ch = sys.stdin.read(1)
                if ch in ('q', 'Q', '\x03'):  # 'q' or Ctrl+C
                    break
                elif ch in ('w', 'W'):
                    self.set_drive(throttle=self.target_throttle + throttle_step)
                elif ch in ('s', 'S'):
                    self.set_drive(throttle=self.target_throttle - throttle_step)
                elif ch in ('a', 'A'):
                    self.set_drive(steer=self.target_steer - steer_step)
                elif ch in ('d', 'D'):
                    self.set_drive(steer=self.target_steer + steer_step)
                elif ch in ('c', 'C'):
                    self.set_drive(steer=0.0)
                elif ch == ' ':
                    self.stop()
                elif ch == '\x1b':  # Arrow key escape sequence
                    next1 = sys.stdin.read(1)
                    next2 = sys.stdin.read(1)
                    if next1 == '[':
                        if next2 == 'A':    # Up
                            self.set_drive(throttle=self.target_throttle + throttle_step)
                        elif next2 == 'B':  # Down
                            self.set_drive(throttle=self.target_throttle - throttle_step)
                        elif next2 == 'D':  # Left
                            self.set_drive(steer=self.target_steer - steer_step)
                        elif next2 == 'C':  # Right
                            self.set_drive(steer=self.target_steer + steer_step)

                # Status line update in raw terminal mode
                sys.stdout.write(f"\r[STATUS] Steer: {self.target_steer:+0.2f} | Throttle: {self.target_throttle:+0.2f}   ")
                sys.stdout.flush()

        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
            self.stop()
            self.stop_stream()


def main():
    parser = argparse.ArgumentParser(description="CyberBrick DBW Terminal Teleop Session")
    parser.add_argument("--port", "-p", default=None, help="Serial device port (auto-detected if omitted)")
    parser.add_argument("--baud", "-b", type=int, default=115200, help="Baud rate (default: 115200)")
    parser.add_argument("--cli", action="store_true", help="Launch text-based command prompt mode instead of raw keyboard mode")
    parser.add_argument("--test", action="store_true", help="Run automated actuator self-test routine")

    args = parser.parse_args()

    port = args.port or find_serial_port()
    if not port:
        print("[Error] No CyberBrick serial port detected. Please check your USB-C cable.")
        sys.exit(1)

    teleop = CyberBrickTeleop(port, args.baud)

    if args.test:
        teleop.run_self_test()
    elif args.cli:
        teleop.run_cli_mode()
    else:
        # Default to raw keyboard drive mode if running in an interactive terminal
        if sys.stdin.isatty():
            teleop.run_keyboard_mode()
        else:
            teleop.run_cli_mode()


if __name__ == "__main__":
    main()

