# OpenMiniAV CyberBrick Drive-by-Wire (DBW)

Open-source MicroPython controller and companion drivers to convert the **CyberBrick (ESP32-C3)** chassis into a serial-controlled **Drive-by-Wire (DBW)** actuator target for automated vehicle development (such as a Raspberry Pi running DonkeyCar or ROS 2).

> [!NOTE]
> Tested and verified with **CyberBrick Firmware version 1.1.4.13**.

---

## Choose Your Path

This repository supports two operating modes depending on your use case:

| Feature | [Option 1: Standalone DBW](standalone-dbw/README.md) *(Recommended)* | [Option 2: Stock Hybrid Patch](stock-hybrid-patch/README.md) |
|:---|:---|:---|
| **Primary Use Case** | Automated Driving Interface without Cyberbrick Manual Remote Control | Automated Driving Interface with Cyberbrick Manual Remote Control |
| **Setup Method** | Upload single [`standalone-dbw/main.py`](standalone-dbw/main.py) via Thonny | Flash [`DFB-Custom-DBW.json`](stock-hybrid-patch/DFB-Custom-DBW.json) in CyberBrick App + patch `/app/rc_main.py` |
| **MicroPython Compatibility** | Generic upstream MicroPython or factory build | Factory CyberBrick MicroPython image |
| **Vendor Code Dependencies** | **None** (100% Clean-room, MIT licensed) | Uses vendor files installed via official app |

👉 **For automated vehicle SW platforms (e.g. DonkeyCar / ROS 2)**: Go to **[standalone-dbw/](standalone-dbw/README.md)**. Drop `main.py` onto your board and start driving.

👉 **If you want to keep your handheld Cyberbrick remote control**: Go to **[stock-hybrid-patch/](stock-hybrid-patch/README.md)** to add the DBW serial task to your factory setup.

---

## Monorepo Structure

```text
OpenMiniAV-Cyberbrick-DBW/
├── README.md               # Repository documentation and navigation
├── LICENSE                 # MIT License
├── teleop.py               # Interactive keyboard (WASD) and CLI testing tool
├── standalone-dbw/         # OPTION 1: 100% clean-room MicroPython DBW Controller
│   ├── README.md           # Standalone flashing guide (Thonny IDE)
│   └── main.py             # Self-contained hardware driver and serial listener
├── stock-hybrid-patch/     # OPTION 2: Mod for stock factory remote + DBW
│   ├── README.md           # Step-by-step instructions to patch stock vehicle
│   └── DFB-Custom-DBW.json # Custom CyberBrick app profile for desktop app
└── donkeycar-host/         # Host companion computer integration
    ├── README.md           # DonkeyCar installation and setup guide
    └── cyberbrick_part.py  # Python actuator part for DonkeyCar (20 Hz)
```

---

## Serial Interface Specification

Both controller options share the identical newline-terminated ASCII protocol over USB CDC:

| Parameter | Specification |
|:---|:---|
| **Physical Layer** | USB CDC Serial (Virtual COM Port via USB-C) |
| **Device Node** | `/dev/ttyACM0` (Linux / Raspberry Pi), `/dev/cu.usbmodem*` (macOS), or `COM*` (Windows) |
| **Baud Rate** | `115200` bps (8 data bits, no parity, 1 stop bit — `8-N-1`) |
| **Nominal Loop Rate** | **20 Hz** (50 ms cycle, standard DonkeyCar control budget) |
| **Failsafe Timeout** | **500 ms** (Zeroes throttle and centers steering if packets stop) |

### Protocol Format

```text
CMD,<angle>,<throttle>\n
```

* `<angle>`: Normalized steering target in `[-1.0, 1.0]`
  * `-1.0`: Maximum Left (35°)
  * `0.0`: Center Neutral (90°)
  * `1.0`: Maximum Right (145°)
* `<throttle>`: Normalized motor power in `[-1.0, 1.0]`
  * `-1.0`: Full Reverse
  * `0.0`: Neutral Stop / Active Brake
  * `1.0`: Full Forward

### Examples

```text
CMD,0.00,0.25\n   # Straight ahead, 25% forward throttle
CMD,-0.60,0.18\n  # 60% Left steering, 18% forward throttle
CMD,0.85,-0.20\n  # 85% Right steering, 20% reverse
CMD,0.00,0.00\n   # Center steering, motor brake / neutral
```

---

## Quick Actuator Testing (`teleop.py`)

You can verify steering range, motor directions, and real-time control over USB CDC using the included [`teleop.py`](teleop.py) tool:

```bash
# Automated calibration sweep (steering limits & motor pulses):
./teleop.py --test

# Live interactive keyboard driving (WASD):
./teleop.py
```

---

## Hardware Architecture & Pinout (ESP32-C3)

* **Steering Servo (`GPIO 3`)**: Standard 50 Hz PWM (0.5 ms – 2.5 ms pulse width).
* **Dual Motor H-Bridge**:
  * `GPIO 4`: Motor 1 Phase A (Mechanically inverted for Cyberbrick vehicle chassis)
  * `GPIO 5`: Motor 1 Phase B
  * `GPIO 6`: Motor 2 Phase A
  * `GPIO 7`: Motor 2 Phase B
* **Status NeoPixel (`GPIO 8`)**:
  * Dim White: Standby / Watchdog Failsafe
  * Green: Active Drive-by-Wire serial control

> [!IMPORTANT]
> **Dual-Rail Power Requirement**: The USB-C connection powers **only** the ESP32-C3 logic core. The steering servo and motor H-bridge require power from the CyberBrick battery pack. **The physical power switch on the chassis must be ON for the motors and steering to operate.**

---

## DonkeyCar Integration

A companion actuator driver is provided to integrate the Cyberbrick vehicle directly into the DonkeyCar vehicle loop at 20 Hz over USB CDC.

👉 See **[donkeycar-host/README.md](donkeycar-host/README.md)** for complete installation, configuration, and driving instructions.
