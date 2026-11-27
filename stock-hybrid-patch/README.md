# CyberBrick Stock Hybrid Patch (Remote + DBW)

This directory provides the instructions and patch files to enable **Drive-by-Wire (DBW)** on a CyberBrick vehicle while **retaining full functionality of the stock physical Cyberbrick remote controller**.

> [!NOTE]
> The included [`DFB-Custom-DBW.json`](DFB-Custom-DBW.json) is a user-authored custom project profile. All vendor binary modules are placed onto your ESP32-C3 by the official CyberBrick desktop application during the standard flashing process. This patch simply adds a local serial listener to your existing onboard files.


## How It Works: Priority Arbitration

When patched, your vehicle automatically arbitrates between manual and autonomous control:

```
┌────────────────────────────────────────────────────────┐
│ Priority 1: Handheld Physical Remote                   │
│ (Triggers immediately if remote stick deflection > 350)│
└──────────────────────────┬─────────────────────────────┘
                           │ If remote stick is neutral
┌──────────────────────────▼─────────────────────────────┐
│ Priority 2: Companion SBC Serial DBW                   │
│ (Active when valid CMD packets arrive within 500 ms)   │
└──────────────────────────┬─────────────────────────────┘
                           │ If no serial packets for 500 ms
┌──────────────────────────▼─────────────────────────────┐
│ Priority 3: Failsafe Idle                              │
│ (Motors stopped, steering centered, LED dim white)     │
└────────────────────────────────────────────────────────┘
```


## Step-by-Step Setup Guide

> [!IMPORTANT]
> **Dual-Rail Power Requirement**: The USB-C connection powers **only** the ESP32-C3 logic core. The steering servo and motor H-bridge require power from the CyberBrick battery pack. **The physical power switch on the chassis must be ON for the motors and steering to operate.**

### Step 1: Flash & Pair The Vehicle to the Remote Control Using the CyberBrick Desktop App

1. Assemble your CyberBrick vehicle and handheld remote controller.
2. Launch the official **CyberBrick Desktop App** on your computer. *(Note: You must use the desktop app to import custom project JSON files; mobile apps do not support local file imports).*
3. Import the custom project profile [`DFB-Custom-DBW.json`](DFB-Custom-DBW.json):
   * This custom profile pre-configures the vehicle geometry for the Cyberbrick vehicle (`MOTOR1` inverted, `MOTOR2` normal, `PWM1` steering centered at 90° with a 35°–160° remote envelope; DBW serial commands clamp symmetrically to 35°–145°).
   * It maps the wireless ESP-NOW channels for the remote controller (Left Stick: Throttle, Right Stick: Steering).
4. Flash the project to both the **remote controller** and the **vehicle** in the standard manner using the desktop app.
5. Turn on the battery power switch and verify that the physical remote controls steering and throttle.


### Step 2: Connect Vehicle to Laptop




1. Turn off the chassis battery switch.
2. Connect the vehicle ESP32-C3 to your computer using a USB-C data cable.
3. Open **Thonny IDE**.
4. In Thonny's bottom-right corner, select interpreter: **MicroPython (ESP32)** on the detected port.
5. Click **View** → **Files** to open the dual-pane file browser.
6. **Interrupt the Running Program to Load Files**: Because the factory firmware runs an active loop on boot, the "MicroPython device" pane may initially appear empty or busy. Click the red **Stop / Restart backend** toolbar button (or click in the Shell pane and press **`Ctrl + C`**) to interrupt the program. Once the `>>>` prompt appears, the files on the ESP32-C3 will load into the bottom pane.


### Step 3: Patch `/app/rc_main.py`

#### 1. Open `/app/rc_main.py`

In the bottom pane ("MicroPython device"), double-click the **`app`** folder, then double-click **`rc_main.py`** to open it in Thonny's editor.

#### 2. Add Actuator Controllers and Serial Poller in `slave_init()`

Scroll down to `async def slave_init():` (around line 170). Locate where `bbl_controller = BBL_Controller()` is created (around line 182):

```python
    data_parser = DataParser()
    bbl_controller = BBL_Controller()
```

Directly **below** that line, insert the DBW singletons and background task:

```python
    # --- Add DBW Imports and Controllers ---
    import select
    from bbl.motors import MotorsController
    from bbl.servos import ServosController

    motors = MotorsController()
    servos = ServosController()

    dbw_state = {
        "steer": 90,
        "speed": 0,
        "last_cmd_ms": 0
    }
    DBW_TIMEOUT_MS = 500

    poll = select.poll()
    poll.register(sys.stdin, select.POLLIN)

    async def dbw_serial_task():
        """Non-blocking reader consuming ASCII packets from USB CDC."""
        buf = ""
        while True:
            try:
                while poll.poll(0):
                    char = sys.stdin.read(1)
                    if not char:
                        break
                    if char == "\n":
                        line = buf.strip()
                        buf = ""
                        if line.startswith("CMD,"):
                            parts = line.split(",")
                            steer_norm = max(-1.0, min(1.0, float(parts[1])))
                            speed_norm = max(-1.0, min(1.0, float(parts[2])))

                            dbw_state["steer"] = int(90 + (steer_norm * 55))
                            dbw_state["speed"] = int(speed_norm * 1500)
                            dbw_state["last_cmd_ms"] = time.ticks_ms()
                    elif char != "\r":
                        buf += char
            except Exception:
                buf = ""
            await uasyncio.sleep(0.01)
```

#### 3. Replace Actuator Section with DBW Priority Logic in `control_task()`

Inside `control_task()`, locate the stock actuator execution block:

```python
                rc_data = rc_module.rc_slave_data()
                if rc_data and setting and rc_data != EMPTY_DATA:
                    bbl_controller.handler(setting, rc_index, rc_data)
                else:
                    bbl_controller.stop('BEHAVIOR')
```

**Replace** that entire block with the DBW priority arbitration logic:

```python
                now = time.ticks_ms()
                rc_data = rc_module.rc_slave_data()

                # Manual override detection (deadzone threshold 350)
                human_active = False
                if rc_data and rc_data != EMPTY_DATA:
                    throttle_deflection = abs(rc_data[2] - 2020)
                    steer_deflection = abs(rc_data[4] - 2048)
                    if throttle_deflection > 350 or steer_deflection > 350:
                        human_active = True

                # Priority 1: Handheld remote takes full control
                if human_active and setting:
                    bbl_controller.handler(setting, rc_index, rc_data)

                # Priority 2: Autonomous serial drive-by-wire
                elif time.ticks_diff(now, dbw_state["last_cmd_ms"]) < DBW_TIMEOUT_MS:
                    servos.set_angle(1, dbw_state["steer"])
                    motors.set_speed(1, -dbw_state["speed"])  # Invert Motor 1 for opposing axle gearing
                    motors.set_speed(2, dbw_state["speed"])

                # Priority 3: Neutral failsafe
                else:
                    motors.stop(1)
                    motors.stop(2)
                    servos.set_angle(1, 90)
                    bbl_controller.stop('BEHAVIOR')
```

> [!TIP]
> **Indentation Check**: Ensure the replaced block is indented at the same level as `rc_data = ...` (16 spaces / 4 indents inside `slave_init` → `control_task` → `while True` → `try`).

#### 4. Add `dbw_serial_task()` to `uasyncio.gather`

At the very end of `slave_init()`, locate the stock event loop gather:

```python
    await uasyncio.gather(
        control_task(),
        period_task(),
        simulation_task(),
        bbl_controller.executor_handle()
    )
```

**Replace** it with (adding `dbw_serial_task()`):

```python
    await uasyncio.gather(
        control_task(),
        period_task(),
        simulation_task(),
        dbw_serial_task(),
        bbl_controller.executor_handle()
    )
```


### Step 4: Save & Test

1. Press **Ctrl + S** in Thonny to save `/app/rc_main.py` directly back to the ESP32-C3.
2. Turn the physical battery switch **ON**.
3. Click into Thonny's Shell pane and press **Ctrl + D** to soft-reboot the board.
4. **Verify Shell Output**: Confirm the Shell prints `[MAIN]SLAVE_INIT.` without any red `IndentationError` or traceback messages.
5. **Close Thonny** to free up the serial COM port.
6. **Test Manual Remote Control**: Move the remote joysticks — verify manual steering and throttle drive normally.
7. **Test DBW Serial Control**: Connect via USB CDC and test using [`teleop.py`](../teleop.py):

   ```bash
   # Run automated steering and motor test sweep:
   ./teleop.py --test
   
   # Or drive via interactive keyboard (WASD):
   ./teleop.py
   ```

   *(Or send `CMD,<angle>,<throttle>\n` commands from DonkeyCar / ROS 2 companion SBC).*
8. **Test Priority Arbitration Override**: While the vehicle is executing autonomous DBW motion, deflect the physical remote control joystick. The vehicle should immediately yield control to the handheld remote. When the stick returns to neutral, DBW resumes.


