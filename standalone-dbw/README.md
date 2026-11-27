# Standalone CyberBrick MicroPython DBW Controller

A standalone MicroPython Drive-by-Wire (DBW) controller for the CyberBrick (ESP32-C3) chassis, built specifically for companion computers (Raspberry Pi, Jetson) running DonkeyCar, ROS 2, or custom autonomy pipelines.

## Hardware Pinout Reference (ESP32-C3)

| Component | Pin | Signal | Description |
|:---|:---|:---|:---|
| **Steering Servo** | `GPIO 3` | PWM (50 Hz) | 35° (Max Left) to 145° (Max Right), 90° (Center) |
| **Motor 1 IN1** | `GPIO 4` | PWM | Motor 1 phase A (Inverted for Cyberbrick vehicle chassis geometry) |
| **Motor 1 IN2** | `GPIO 5` | PWM | Motor 1 phase B |
| **Motor 2 IN1** | `GPIO 6` | PWM | Motor 2 phase A |
| **Motor 2 IN2** | `GPIO 7` | PWM | Motor 2 phase B |
| **Status LED** | `GPIO 8` | NeoPixel WS2812 | White = Idle/Watchdog Failsafe, Green = Live DBW Active |


## Flashing Instructions (Quick Start)

### Prerequisites

* [Thonny IDE](https://thonny.org/)
* USB-C Data Cable
* CyberBrick vehicle chassis with charged battery pack

---

### Step-by-Step Flashing Guide (Thonny IDE)

1. Plug the CyberBrick board into your computer via USB-C.
2. Open **Thonny IDE**.
3. In the bottom-right corner, select interpreter: **MicroPython (ESP32)** on your detected port (e.g. `/dev/cu.usbmodem*` on macOS, `/dev/ttyACM*` on Linux, `COM*` on Windows).
4. Go to top menu: **View** → **Files** to open the dual-pane file explorer.
5. In the bottom pane ("MicroPython device"):
   * **Delete `boot.py`**: Right-click `boot.py` and select **Delete** (the factory `boot.py` launches a vendor loop that blocks `main.py` from running).
   * *(Recommended Clean Slate)*: Also right-click and delete `app/`, `bbl/`, and `log/`.
6. In the top pane ("This computer"), navigate into `standalone-dbw/`.
7. Right-click [`main.py`](main.py) and click **Upload to /**.
8. Turn the physical battery switch on the vehicle chassis **ON**.
9. Click in Thonny's Shell pane and press **`Ctrl + D`** to soft-reboot the board.
10. The Shell will print:

    ```text
    [CyberBrick DBW] Initializing MicroPython DBW Controller...
    [CyberBrick DBW] Ready. Listening on USB CDC at 115200 baud.
    ```

    The onboard status LED will turn dim white, and the steering servo will snap to center (90°).
11. **Close or disconnect Thonny** so the serial port is unlocked and ready for your companion computer or testing tools.

---

### Testing with `teleop.py` (Verification)

Once flashed and with Thonny closed, you can test and drive the vehicle directly from your terminal using the included [`teleop.py`](../teleop.py) script:

#### 1. Automated Actuator Self-Test

Run the automated test sweep to verify steering limits and motor polarities:

```bash
./teleop.py --test
```

The vehicle will execute a calibration sequence: steering center (90°) → full left (35°) → center (90°) → full right (145°) → 20% forward throttle pulse → 20% reverse throttle pulse → neutral stop.

#### 2. Live Interactive Keyboard Drive (WASD)

Control steering and throttle in real-time:

```bash
./teleop.py
```

* **W / ↑**: Increase forward throttle (`+0.10`)
* **S / ↓**: Increase reverse throttle (`-0.10`)
* **A / ←**: Steer left (`-0.25`)
* **D / →**: Steer right (`+0.25`)
* **C**: Re-center steering (`0.00`)
* **SPACE**: Instant emergency brake (zero throttle & center steering)
* **Q**: Quit session


---

## Serial Command Interface

The controller listens on the virtual USB CDC COM port at **115200 baud (8-N-1)**:

```text
CMD,<angle>,<throttle>\n
```

* `<angle>`: Float in `[-1.0, 1.0]` (-1.0 = Max Left, 0.0 = Center, 1.0 = Max Right)
* `<throttle>`: Float in `[-1.0, 1.0]` (-1.0 = Full Reverse, 0.0 = Neutral/Brake, 1.0 = Full Forward)

### Watchdog Failsafe

A non-blocking background watchdog monitors incoming packets:

* If no valid `CMD` string is received within **500 ms**, the controller automatically sets throttle to `0.0`, centers steering to `0.0`, and returns the status LED to idle (dim white).


