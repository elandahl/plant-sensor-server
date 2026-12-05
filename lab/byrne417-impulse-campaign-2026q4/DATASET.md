# Byrne 417 impulse campaign dataset (2026 Q4)

## Summary

Unattended staircase **heater-impulse** logging on three Pico W + AHT20 + heater-board nodes in Byrne Hall room 417 (DePaul). Pulses every ~30 minutes with dense early sampling, then a mid/slow tail. Pulled from the lab Pi (`pi08` / `140.192.162.49`) on 2026-12-04.

| Property | Value |
|----------|--------|
| Location | Byrne 417, campus lab Pi |
| Nodes | `Byrne417_10`, `Byrne417_11`, `Byrne417_12` |
| Calendar span | 2026-10-12 → 2026-12-04 (54 daily CSV files) |
| Primary firmware | `pico-sensors-0.97` (from ~Oct 14 onward) |
| Host path on Pi | `~/plant-sensor-server/data/YYYY-MM-DD.csv` |
| Local archive | `lab/byrne417-impulse-campaign-2026q4/data/` |
| Volume | ~613 MB, ~1.49 M submit rows |

## Acquisition protocol (firmware)

Lab firmware lives under `lab/byrne417_10/` (`main.py`, `integrity_impulse.py`). Cycle when the heater board is detected:

1. **Baseline** — 5 samples @ 0.5 s, heater off (`impulse_t_s` = −2.0 … 0.0).
2. **Heat** — GP12 heater on for **5 s** (`ON_MS = 5000`); samples continue @ 0.5 s.
3. **Recover** — heater off; @ 0.5 s through **60 s**, @ 10 s through **300 s**, @ 30 s through **1800 s**.

Next cycle baselines follow the last point (~1802 s between heater starts). WiFi is dropped during the fast burst, then reconnected to drain queued posts.

Design intent and PRBS follow-on notes: [`../byrne417_10/prbs-design-note.md`](../byrne417_10/prbs-design-note.md).

## CSV schema

Every daily file uses the same six columns:

| Column | Content |
|--------|---------|
| `server_timestamp` | Pi receive time (ISO-8601, UTC) |
| `node_id` | e.g. `Byrne417_10` |
| `firmware_version` | e.g. `pico-sensors-0.97` |
| `readings_json` | Sensor + impulse fields (see below) |
| `integrity_json` | Discovery health only in this campaign |
| `attached_sensors_json` | Usually `[{"driver":"aht20","address":"0x38","label":"AHT20"}]` |

### `readings_json` (typical)

```json
{
  "temperature_F": 70.5,
  "humidity_percent": 54.0,
  "wifi_rssi": -42,
  "wifi_bssid": "...",
  "heater_on": 0,
  "impulse_id": 93,
  "impulse_t_s": 11.0,
  "impulse_phase": "recover"
}
```

Phases: `baseline` | `heat` | `recover`.

### `integrity_json` (this campaign)

Always discovery placeholder in the pulled set, e.g.:

```json
{"state": "green", "score": 1.0, "mode": "sensor-discovery", "sensor_errors": []}
```

**Thermal integrity is not scored in this column.** Use `readings_json` impulse tags + temperature/humidity traces.

## Inventory notes

### Coverage

- **Oct 12:** `Byrne417_10` only (commissioning / thin day).
- **Oct 13:** `_10` full day; `_11` / `_12` appear late.
- **Oct 14 → Dec 4:** three-node logging; no missing calendar days in the archive.
- Prefer analyses on **`pico-sensors-0.97`** only (stable staircase). Treat Oct 12–13 as commissioning unless comparing firmware eras.

### Completeness (0.97 era, aggregate)

Roughly **~2 000 complete 30‑minute impulses per node** (tmax ≥ 1800 s, full baseline). Partial cycles exist but are a small fraction after Oct 13.

### Known data-quality issues

1. **Duplicate submits** — On the order of ~10⁵ duplicate `(node, impulse_id, impulse_t_s)` rows per node (retried POSTs while draining the burst queue). **Deduplicate** before analysis (keep first or last server timestamp consistently).
2. **Missing temperature** — A few hundred rows lack `temperature_F` in `readings_json`; skip or impute carefully.
3. **`integrity_json` unused** for thermal scoring — do not treat `green` as a heater-test pass.
4. **Node coupling asymmetry** — Median early peak ΔT (0–20 s vs pre-pulse baseline) is ~**0.10 °F** on `_10` vs ~**1.1–1.2 °F** on `_11` / `_12`. `_10` is weakly coupled relative to the other two; treat as a placement/hardware factor, not a processing quirk.
5. **Room drift dominates long windows** — Median |ΔT at ~30 min vs baseline| ≈ **0.19 °F**; p90 ≈ **0.7 °F**. On `_10`, |30‑min drift| exceeds the early peak on most cycles. Baseline T swings ~**64–87 °F** over the campaign; median daily range ~**6.5 °F**.
6. **Common-mode room** — 30‑minute baseline increments correlate **~0.90–0.92** across node pairs. Good for common-mode rejection experiments; a simultaneous physical disturbance on all three nodes will **not** show up as a node-vs-node residual.

### Blind integrity fault

There is **one known unscheduled physical integrity fault** during this campaign: a student entered and moved the apparatus affecting **all three sensors** at a specific time. That timestamp is **held out** for a blind detection challenge (see [PLAN.md](PLAN.md)). Do not mine the timeline looking for it when developing detectors intended for that test.

## Related lab artifacts (same commit / tree)

| Path | Role |
|------|------|
| `lab/byrne417_10/integrity_impulse.py` | Heater staircase timing constants |
| `lab/byrne417_10/main.py` | Lab main loop (burst + drain) |
| `lab/byrne417_10/prbs-design-note.md` | PRBS / coherence design notes |
| `lab/byrne417_10/data/` | Pre-staircase archive excerpt + README |
| `lab/byrne417_10/*.png` | Early characterization plots |
| `lab/byrne417_11/`, `lab/byrne417_12/` | Per-node exploratory figures |

## Provenance

- Server: Byrne 417 plant Pi, hostname `pi08`, LAN `140.192.162.49` (docs still mention old `.150`, which was offline during the 2026-12-04 pull).
- HTTP `/check` and `/api/latest` reachable off-campus on `:5000`; SSH requires campus or Tailscale (`plant-server` Tailscale node was offline ~32 d at pull time).
- Local pull command pattern: `rsync` of `~/plant-sensor-server/data/2026-1{0,1,2}-*.csv` → this archive.
