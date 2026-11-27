# DonkeyCar Host SBC Integration

This directory contains the companion host driver for running **DonkeyCar** on a single-board computer (such as a Raspberry Pi 4/5 or Jetson Nano) connected to the CyberBrick via USB-C.

It communicates over USB CDC at 115200 baud and is compatible with both the [Standalone MicroPython DBW Controller](../standalone-dbw/README.md) and the [Stock Hybrid Patch](../stock-hybrid-patch/README.md).


---

## 1. Installation on Host SBC

Copy [`cyberbrick_part.py`](cyberbrick_part.py) into your local DonkeyCar application directory (usually `~/mycar/`):

```bash
cp donkeycar-host/cyberbrick_part.py ~/mycar/
```

Ensure `pyserial` is installed in your DonkeyCar Python environment:

```bash
pip install pyserial
```

### Linux USB Permissions

Grant non-root users access to the USB serial device node (`/dev/ttyACM0`):

```bash
sudo usermod -a -G dialout $USER
```

*(Log out and log back in for changes to take effect).*


---

## 2. Registering in `manage.py`

In `~/mycar/manage.py`, import the `CyberBrickActuator` and register it into the vehicle loop.

Replace or update your drive actuator section:

```python
# Import the CyberBrick DBW Part
from cyberbrick_part import CyberBrickActuator

def drive(cfg, model_path=None, use_joystick=False):
    V = dk.vehicle.Vehicle()

    # ... [Camera, Joystick, and Controller inputs initialization] ...

    # Add CyberBrick Actuator Part
    cyberbrick = CyberBrickActuator(
        port='/dev/ttyACM0',       # /dev/ttyACM0 on Linux, or /dev/cu.usbmodem* on macOS
        baudrate=115200,
        steering_trim=0.0,         # Fine-tune center alignment (-1.0 to 1.0)
        steering_scale=1.0,        # Invert with -1.0 if steering is flipped
        throttle_scale=0.8         # Cap maximum forward/reverse power (e.g. 80%)
    )
    
    # Connect DonkeyCar steering and throttle channels to the CyberBrick
    V.add(cyberbrick, inputs=['steering', 'throttle'])

    # Start the vehicle loop
    V.start(rate_hz=cfg.DRIVE_LOOP_HZ, max_loop_count=cfg.MAX_LOOPS)
```


---

## 3. Launching DonkeyCar

Drive the car using a connected joystick (PS4, Xbox, or DonkeyCar web UI):

```bash
cd ~/mycar
python manage.py drive --js
```

Drive in autonomous mode with a trained model:

```bash
python manage.py drive --model models/mypilot.h5 --type linear
```


