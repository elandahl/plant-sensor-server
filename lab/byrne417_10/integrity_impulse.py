"""Heater impulse for a Pico with the cowbell 100 kΩ sense link.

GP12 is the heater output. GP13 is an input used only to see the 100 kΩ
cowbell link. GP13 is never an output.

One cycle, timed from heater-on:
  five readings at 0.5 s before the heater (t = -2.0 ... 0.0)
  heater on for 5 s
  readings every 0.5 s through t = 60 s
  readings every 10 s through t = 300 s
  readings every 30 s through t = 1800 s
The next cycle's baselines follow that last point, so heater starts are
about 1802 s apart.
"""

import time
from machine import Pin

HEATER_PIN = 12
SENSE_PIN = 13
PERIOD_S = 1800
ON_MS = 5000
DETECT_MS = 20
FAST_DT_MS = 500
BASELINE_N = 5
FAST_UNTIL_S = 60
MID_UNTIL_S = 300
MID_DT_S = 10
SLOW_DT_S = 30


class Impulse:
    def __init__(self):
        self.heater = Pin(HEATER_PIN, Pin.OUT, value=0)
        self.sense = Pin(SENSE_PIN, Pin.IN)
        self.present = False
        self.on_at = None
        self.last_start_s = None
        self.impulse_id = 0
        try:
            self.present = self._detect()
        finally:
            self.heater.value(0)
        print("heater board", self.present)

    def _detect(self):
        self.heater.value(0)
        time.sleep_ms(5)
        low = self.sense.value()
        self.heater.value(1)
        time.sleep_ms(DETECT_MS)
        high = self.sense.value()
        self.heater.value(0)
        return low == 0 and high == 1

    def service(self):
        if self.on_at is None:
            return
        if time.ticks_diff(time.ticks_ms(), self.on_at) >= ON_MS:
            self.heater.value(0)
            self.on_at = None
            print("heater off", self.impulse_id)

    def force_off(self):
        self.heater.value(0)
        self.on_at = None

    def start(self):
        self.impulse_id += 1
        self.heater.value(1)
        self.on_at = time.ticks_ms()
        self.last_start_s = time.time()
        print("heater on", self.impulse_id)

    def sample_mark(self, t_s, phase):
        self.service()
        if phase == "baseline":
            impulse_id = self.impulse_id + 1
        else:
            impulse_id = self.impulse_id
        return {
            "heater_on": 1 if self.heater.value() else 0,
            "impulse_id": impulse_id,
            "impulse_t_s": round(t_s, 2),
            "impulse_phase": phase,
        }


def iter_tail_times():
    t = FAST_UNTIL_S + MID_DT_S
    while t <= MID_UNTIL_S:
        yield t
        t += MID_DT_S
    t = MID_UNTIL_S + SLOW_DT_S
    while t <= PERIOD_S:
        yield t
        t += SLOW_DT_S


def wait_until(impulse, deadline_ms):
    while True:
        impulse.service()
        remain = time.ticks_diff(deadline_ms, time.ticks_ms())
        if remain <= 0:
            return
        time.sleep_ms(20 if remain > 20 else remain)


def pause(impulse, seconds):
    end = time.ticks_add(time.ticks_ms(), int(seconds * 1000))
    wait_until(impulse, end)
