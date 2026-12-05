from machine import Pin, reset
import time
import urequests
import json
import secrets
import update
import i2c_bus
import discovery
import schedule
import wifi_link
import ble.scan as ble_scan
import integrity_impulse

FIRMWARE_VERSION = "pico-sensors-0.97"

SERVER_URL = secrets.SERVER_URL
SERVER_BASE = SERVER_URL.rsplit("/api/", 1)[0]
NODE_ID = secrets.NODE_ID

# Lab CO2 / FIR calibration: SCD4x updates ~5 s; 10 s keeps fresh samples without
# hammering WiFi. Revert with normal fleet release after calibration.
READ_INTERVAL_S = 10

led = Pin("LED", Pin.OUT)
impulse = integrity_impulse.Impulse()
i2c = i2c_bus.create_bus()

attached_sensors = []
last_scan_at = 0
last_inventory_sig = ""


def maybe_ble_scan(wifi_rssi=None):
    now = time.time()
    if not schedule.should_ble_scan(now):
        return None, None

    if not wifi_link.rssi_ok_for_ble(wifi_rssi):
        print("BLE skip weak WiFi rssi", wifi_rssi)
        return None, None

    led.on()
    try:
        wifi_link.disconnect()
        result = ble_scan.run(schedule.ble_scan_duration_s())
        readings = result.get("readings", {})
        meta = result.get("meta")
        print("BLE scan:", readings)
        return readings, meta
    except Exception as e:
        print("BLE scan failed:", e)
        return None, None
    finally:
        led.off()
        wifi_link.wlan().active(True)


def maybe_rescan():
    global attached_sensors, last_scan_at, last_inventory_sig

    now = time.time()
    if attached_sensors and (now - last_scan_at) < discovery.RESCAN_INTERVAL_S:
        return []

    attached_sensors, scan_errors = discovery.discover(i2c)
    last_scan_at = now

    sig = discovery.inventory_signature(attached_sensors)
    change_errors = []
    if last_inventory_sig and sig != last_inventory_sig:
        print("Inventory changed:", last_inventory_sig, "->", sig)
        change_errors.append({
            "code": "inventory_changed",
            "detail": last_inventory_sig + " -> " + sig,
        })
    last_inventory_sig = sig

    print("Attached sensors:", attached_sensors)
    return discovery.merge_sensor_errors(scan_errors, change_errors)


def build_payload(readings, sensor_errors, ble_readings=None, ble_scan_meta=None, wifi_info=None):
    merged = dict(readings)
    if ble_readings:
        merged.update(ble_readings)
    if wifi_info:
        if wifi_info.get("rssi") is not None:
            merged["wifi_rssi"] = wifi_info["rssi"]
        if wifi_info.get("bssid"):
            merged["wifi_bssid"] = wifi_info["bssid"]

    integrity = discovery.integrity_from_errors(sensor_errors)
    payload = {
        "node_id": NODE_ID,
        "firmware_version": FIRMWARE_VERSION,
        "timestamp_node": "",
        "attached_sensors": attached_sensors,
        "readings": merged,
        "integrity": integrity,
    }
    if ble_scan_meta:
        payload["ble_scan"] = ble_scan_meta
    return payload


def post_payload(payload, max_attempts=2):
    led.on()
    try:
        for attempt in range(1, max_attempts + 1):
            try:
                response = urequests.post(
                    SERVER_URL,
                    headers={"Content-Type": "application/json"},
                    data=json.dumps(payload),
                )

                status = response.status_code
                text = response.text
                response.close()

                print("POST", status, text)

                if 200 <= status < 300:
                    return True

            except Exception as e:
                print("POST failed:", e)

            integrity_impulse.pause(impulse, 1)

        return False
    finally:
        led.off()


def take_sample(t_s, phase):
    """Read the sensors and stamp impulse time at the reading, not at post."""
    impulse.service()
    try:
        readings, read_errors = discovery.read_all(i2c, attached_sensors)
    except Exception as e:
        print("read failed", e)
        readings = {}
        read_errors = [{"code": "read_failed", "detail": str(e)}]
    impulse.service()
    readings.update(impulse.sample_mark(t_s, phase))
    print("T:", readings.get("temperature_F"), "H:", readings.get("humidity_percent"),
          "phase:", phase, "t:", readings.get("impulse_t_s"),
          "id:", readings.get("impulse_id"))
    return {"readings": readings, "errors": read_errors}


def collect_burst():
    """Radio stays down. Five baselines, heater, then 0.5 s samples to 60 s."""
    samples = []
    origin = time.ticks_ms()
    for i in range(integrity_impulse.BASELINE_N):
        integrity_impulse.wait_until(impulse, time.ticks_add(origin, i * integrity_impulse.FAST_DT_MS))
        t_s = (i - (integrity_impulse.BASELINE_N - 1)) * (integrity_impulse.FAST_DT_MS / 1000)
        samples.append(take_sample(t_s, "baseline"))

    impulse.start()
    heat_at = impulse.on_at
    steps = int(integrity_impulse.FAST_UNTIL_S * 1000 / integrity_impulse.FAST_DT_MS)
    for k in range(1, steps + 1):
        integrity_impulse.wait_until(
            impulse, time.ticks_add(heat_at, k * integrity_impulse.FAST_DT_MS)
        )
        phase = "heat" if impulse.heater.value() else "recover"
        samples.append(take_sample(k * (integrity_impulse.FAST_DT_MS / 1000), phase))
    return samples


def radio_kick():
    """Start association without blocking through the tail schedule."""
    radio = wifi_link.wlan()
    if radio.isconnected():
        return
    try:
        if radio.active() and radio.status() == 1:
            return
    except Exception:
        pass
    radio.active(True)
    time.sleep_ms(200)
    try:
        radio.connect(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)
    except Exception as e:
        print("wifi kick", e)


def post_sample(sample, wifi_info, sensor_errors):
    if not wifi_link.wlan().isconnected():
        return False
    merged_errors = discovery.merge_sensor_errors(sensor_errors, sample["errors"])
    payload = build_payload(sample["readings"], merged_errors, wifi_info=wifi_info)
    return post_payload(payload)


def wait_and_post(queued, index, t_target, wifi_info, sensor_errors):
    """Post queued rows until the next scheduled sample is due."""
    while index < len(queued):
        impulse.service()
        elapsed = time.time() - impulse.last_start_s
        if elapsed >= t_target - 0.15:
            break
        if wifi_link.wlan().isconnected():
            if post_sample(queued[index], wifi_info, sensor_errors):
                index += 1
                continue
        remain_ms = int((t_target - elapsed) * 1000)
        if remain_ms <= 0:
            break
        time.sleep_ms(50 if remain_ms > 50 else remain_ms)
    while impulse.last_start_s is not None and (time.time() - impulse.last_start_s) < t_target:
        impulse.service()
        remain_ms = int((t_target - (time.time() - impulse.last_start_s)) * 1000)
        if remain_ms <= 0:
            break
        time.sleep_ms(20 if remain_ms > 20 else remain_ms)
    return index


def run_staircase(wifi_info, sensor_errors):
    wifi_link.disconnect()
    try:
        queued = collect_burst()
    finally:
        impulse.force_off()

    radio_kick()
    index = 0
    for t_tail in integrity_impulse.iter_tail_times():
        if not wifi_link.wlan().isconnected():
            radio_kick()
        else:
            wifi_info = wifi_link.link_info()
        index = wait_and_post(queued, index, t_tail, wifi_info, sensor_errors)
        queued.append(take_sample(t_tail, "recover"))

    # Drain what is left before the next baselines. Give up rather than
    # holding the heater schedule if the network stays down.
    idle_since = time.time()
    while index < len(queued):
        impulse.service()
        if not wifi_link.wlan().isconnected():
            if time.time() - idle_since > 20:
                print("unsent", len(queued) - index)
                break
            wifi_link.connect()
            wifi_info = wifi_link.link_info()
            idle_since = time.time()
            continue
        if post_sample(queued[index], wifi_info, sensor_errors):
            index += 1
            idle_since = time.time()
        else:
            time.sleep(1)


while True:
    led.off()
    wifi_info = {}
    rescan_errors = []

    if wifi_link.connect():
        wifi_info = wifi_link.link_info()
        if update.check_and_apply(SERVER_BASE, FIRMWARE_VERSION):
            reset()
        try:
            rescan_errors = maybe_rescan()
        except Exception as e:
            print("rescan failed", e)
    else:
        print("WiFi down, sampling anyway")

    try:
        if impulse.present:
            run_staircase(wifi_info, rescan_errors)
        else:
            readings, read_errors = discovery.read_all(i2c, attached_sensors)
            sensor_errors = discovery.merge_sensor_errors(rescan_errors, read_errors)
            print("T:", readings.get("temperature_F"), "H:", readings.get("humidity_percent"),
                  "no heater")
            payload = build_payload(readings, sensor_errors, wifi_info=wifi_info)
            if not post_payload(payload):
                wifi_link.force_reset()
            integrity_impulse.pause(impulse, READ_INTERVAL_S)
    except Exception as e:
        impulse.force_off()
        print("Sensor or payload error:", e)
        integrity_impulse.pause(impulse, READ_INTERVAL_S)
