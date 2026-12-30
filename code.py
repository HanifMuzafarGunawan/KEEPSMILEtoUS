# pico-vault -- code.py
# Fresh main entry point. The DuckyScript engine lives in duckyinpython.py.
# Lab use only, on your own computer.

import asyncio
import time

import board
import digitalio
import pwmio
import supervisor

import duckyinpython as ducky
from pins import button1

# Let the USB host finish enumerating before anything else.
time.sleep(0.5)
supervisor.runtime.autoreload = False

# Onboard LED: PWM on a plain Pico, plain GPIO on a Pico W.
if board.board_id in ("raspberry_pi_pico", "raspberry_pi_pico2"):
    led = pwmio.PWMOut(board.LED, frequency=5000, duty_cycle=0)
else:
    led = digitalio.DigitalInOut(board.LED)
    led.switch_to_output()

# Make LED commands (LED, LED_ON, LED_OFF) work inside payloads.
ducky.setLed(led)


def led_set(on):
    if board.board_id in ("raspberry_pi_pico", "raspberry_pi_pico2"):
        led.duty_cycle = 65535 if on else 0
    else:
        led.value = 1 if on else 0


# Boot confirmation: three short blinks.
for _ in range(3):
    led_set(True)
    time.sleep(0.15)
    led_set(False)
    time.sleep(0.15)


async def run_payload_on_startup():
    if ducky.getProgrammingStatus():
        # GP0 tied to GND: skip auto-run and show the programming pattern.
        ducky.programmingMode = True
        print("pico-vault: programming mode (auto-run skipped)")
        return

    payload = ducky.selectPayload()
    print("pico-vault: running", payload)
    await asyncio.sleep(0.1)
    await ducky.runScript(payload)


async def main_loop():
    tasks = [
        asyncio.create_task(ducky.monitor_buttons(button1)),
        asyncio.create_task(run_payload_on_startup()),
        asyncio.create_task(ducky.monitor_led_changes()),
    ]

    if board.board_id in ("raspberry_pi_pico", "raspberry_pi_pico2"):
        tasks.append(asyncio.create_task(ducky.blink_pico_led(led)))
    else:
        # Pico W / Pico 2 W use a plain DigitalInOut LED, not PWMOut.
        tasks.append(asyncio.create_task(ducky.blink_pico_w_led(led)))

    await asyncio.gather(*tasks)


asyncio.run(main_loop())
