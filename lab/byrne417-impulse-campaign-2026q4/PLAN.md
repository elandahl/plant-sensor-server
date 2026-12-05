# Byrne 417 impulse campaign — analysis and next-step plan

**Campaign data:** [DATASET.md](DATASET.md) · CSVs in [`data/`](data/)  
**Context:** Feature 3 (measurement integrity) in [`docs/ROADMAP.md`](../../docs/ROADMAP.md); PRBS notes in [`../byrne417_10/prbs-design-note.md`](../byrne417_10/prbs-design-note.md)

This plan turns a ~50-day, three-node, unattended staircase-impulse dataset into (1) a protocol assessment, (2) a fair comparison of integrity extractors against a held-out physical fault, (3) a PRBS/system-ID design informed by real room dynamics, and (4) a thermal-transport model useful for hardware and a physics thesis.

---

## 0. Framing problem

Each cycle measures temperature (and humidity) around a known heater pulse \(u(t)\). Write:

\[
y(t) = (h * u)(t) + d(t) + e(t)
\]

- \(h\): thermal impulse response (integrity-relevant plant)
- \(d\): room / HVAC drift (real climate; not a technique failure)
- \(e\): sensor and sampling noise

**Textbook approach** when the actuator is under our control: **system identification** with a persistently exciting \(u\) (classically PRBS) and **cross-correlation / coherence** \(r_{uy}\), \(\gamma^2_{uy}\), so disturbances uncorrelated with \(u\) are rejected. Short windows, detrending, and high-pass filters are **pre-processing**, not the estimator.

This campaign used **single impulses every ~30 min** with a staircase sampler. That is a valid Phase-1 transient protocol, but long ΔT-to-baseline curves conflate \(h*u\) with \(d\). Analysis must respect that.

**Blind constraint:** one known student intervention moved all three sensors at a time **not recorded in this document**. Detectors developed for that challenge must be fixed before the timestamp is revealed.

---

## 1. Data hygiene (do first)

Required before any science result:

1. Restrict to `firmware_version == pico-sensors-0.97` unless studying commissioning.
2. Drop or segregate 2026-10-12 / early 2026-10-13 commissioning.
3. **Deduplicate** on `(node_id, impulse_id, impulse_t_s)` (large duplicate POST volume).
4. Drop rows missing `temperature_F`.
5. Build a per-impulse table: baseline mean/std, peak ΔT and time in early window, optional humidity excursion, completeness flag (`tmax`, sample counts per phase), server time of heater-on.
6. Freeze a **train / threshold-setting** subset and a **holdout** calendar block for false-alarm rate (FAR) evaluation — without using knowledge of the fault day.

Deliverable: a cleaned Parquet/CSV impulse index + a short data-quality note (duplicate rate, completeness, per-node peak distributions).

---

## 2. Workstream A — Protocol assessment

**Goal:** Judge how well this hardware, placement, firmware, room, and acquisition protocol worked.

### Questions

- Uptime and cycle completeness per node.
- Coupling strength and stability (peak ΔT, peak lag, shape CV).
- Noise floor (baseline 5-sample std; AHT20 quantization is finer than noise).
- Room hostility (daily range, 30-min drift vs peak).
- Cross-node common-mode (baseline increment correlation).
- Failure modes: WiFi drain duplicates, missing fields, weak-coupling node.

### Already observed (guidance, re-verify on cleaned data)

| Observation | Implication |
|-------------|-------------|
| `_11` / `_12` median peak ~1.1–1.2 °F @ ~7–8 s; CV ~13–16% | Protocol works; detection floor ~that CV |
| `_10` median peak ~0.10 °F; CV huge; often drift > peak | Placement/coupling problem, not “need smarter filter” alone |
| ~0.19 °F median \|30-min drift\|; ~6.5 °F median daily range | Do not score integrity on full-staircase ΔT-to-baseline |
| Pairwise 30-min baseline Δ corr ~0.90+ | Common-mode rejection possible; all-node physical event will not appear as node-vs-node residual |
| `integrity_json` always discovery-green | Scoring must be offline / new firmware |

### Deliverables

- Protocol report: what to keep, what to change before PRBS rerun (especially `_10` mechanical coupling).
- Recommended field cadence and which samples are actually needed (see workstream E).

---

## 3. Workstream B — Integrity metrics bake-off (blind fault)

**Goal:** Implement ≥4 extractors, set thresholds without the fault time, then score detection of the held-out student event and FAR on quiet days.

### Methods to compare

| ID | Method | Sketch |
|----|--------|--------|
| M1 | **Short-window transient** | Baseline-subtract; features only on \(t \in [0, T_w]\) (e.g. 20–60 s): peak ΔT, \(t_{\mathrm{peak}}\), \(t_{63}\), early energy |
| M2 | **Detrend / high-pass then M1** | Linear or low-order poly detrend on analysis window; or 1-pole high-pass above room band before features |
| M3 | **Heater-locked / matched metrics** | Correlation of \(y\) with expected template \(\hat h * u\), or lag of peak vs `heater_on`; phase-conditioned scores |
| M4 | **Template / shape distance** | Running median impulse shape per node; Mahalanobis or RMSE to template on early samples |
| M5 | **Common-mode residual** (extra) | Subtract peer-node baseline or peer ΔT; **expect failure** on this all-node fault — include as negative control |
| M6 *(stretch)* | **Offline PRBS-style correlator on impulse train** | Treat many impulses as a sparse pulse train; estimate average \(h\) and per-cycle coherence with \(u\) |

Humidity channel (ΔRH locked to heater) should be tried as a companion feature: harder to spoof than temperature alone.

### Blind protocol

1. Analysts may use all CSVs but **must not** search for the intervention time (no peeking at “odd days” for labeling).
2. Fix method code + thresholds on a declared train window (or use unsupervised limits from train quantiles).
3. User reveals fault timestamp.
4. Score: detected? lead/lag? FAR (alarms / day) on holdout non-fault days; per-node and any-node OR/AND rules.

### Deliverables

- Metric definitions + reference implementation notebook/script under this campaign folder (later commit OK).
- ROC-style or threshold-sweep table on synthetic faults (workstream E) plus single real-event outcome.
- Recommendation: which metric ships in firmware `integrity` JSON for Phase-1.

---

## 4. Workstream C — Thermal transport model (thesis + hardware)

**Goal:** Lumped (or simple continuum) model of heater → air/board → AHT20; fit to `_11`/`_12` (and diagnose `_10`); bound ultimate sensitivity.

### Model targets

- Reproduce two observed corners (~tens of seconds air path; ~few minutes board/mount path) from design note / early fits.
- Predict peak ΔT vs pulse energy; effect of duty cycle / average power (humidity and room offset constraints).
- Explain pulse-to-pulse CV via convection / airflow variability if possible.
- Map geometry/placement changes → coupling (inform `_10` fix and future boards).

### Checks against data

- Fit per node on median shapes and on random held-out impulses.
- Residual analysis vs room T, RH, time of day, WiFi RSSI (as occupancy/proxy).
- Parameter uncertainty → minimum detectable coupling change (links to workstream B floors).

### Deliverables

- Model writeup + fit notebook; parameters table per node.
- Hardware recommendations (resistor placement, thermal shorts, sense link).
- Thesis-ready figures: overlay data vs model on linear and log-time axes.

---

## 5. Workstream D — PRBS / system-ID protocol, then rerun

**Goal:** Design a PRBS (or equivalent) integrity drive using campaign physics + room stats; validate in simulation on **real recorded drift**; then rerun in Byrne 417 under similar conditions.

### Design inputs from this dataset

- Plant bandwidth / corners (from workstream C and early notes).
- Allowable average power (avoid ~10 °F continuous offsets; keep integrity runs out of the climate log).
- Bit duration: slow enough to excite both corners, not faster than useful (~few seconds; design note suggests ~5 s class).
- Sequence length: longer than slow thermal memory (hour-scale period starting point).
- Uniform sample clock at bit rate (staircase sampler is **wrong** for PRBS — see design note).

### Simulation before hardware

1. Take multi-day recorded \(d(t)\) (and noise) from this archive.
2. Inject \(h * u_{\mathrm{PRBS}}\) using fitted \(h\) per node.
3. Recover \(r_{uy}\) / coherence; measure bias from real drift.
4. Sweep bit time, length, duty, PWM amplitude; pick operating point.

### Rerun checklist

- Fix `_10` coupling (or redeploy) so all nodes are in the high-SNR regime if possible.
- Separate integrity posts from room log (already intended).
- Log raw aligned \(u\) and \(y\) at bit clock (or store compact correlation summaries + occasional raw dumps).
- Same room, comparable season/HVAC if claiming paired comparison to staircase campaign.

### Deliverables

- PRBS protocol spec (timing, power, logging, safety limits).
- Simulation report.
- New campaign folder + data after rerun.

---

## 6. Workstream E — Extra analyses this dataset uniquely enables

Do these on the existing archive (no new lab time):

1. **Protocol thinning** — Subsample dense early traces to emulate cheaper cadences; re-run bake-off metrics; publish “minimum samples for detection.”
2. **Synthetic fault injection** — Scale/delay/zero \(h\) on random days; build detection curves so conclusions do not rest on one real event.
3. **Humidity integrity channel** — Quantify ΔRH vs heater; joint T+RH score.
4. **Slow aging / shape drift** — Track template distance over 50 days (excludes known fault day until reveal).
5. **Correct earlier “typical impulse” narrative** — Median `_10` response is ~0.1 °F, not ~0.5 °F; `_11`/`_12` are the clear exemplars. Update canvases/docs accordingly when editing figures.

---

## 7. Suggested order of work

```text
1. Hygiene + impulse index          (days)
2. Protocol assessment report       (uses index)
3. Thermal model fit (C)            (parallel with 2)
4. Metric bake-off + synthetic FAR  (blind)
5. Reveal fault time; score B
6. PRBS simulation on real drift    (D)
7. Hardware fix (_10) + PRBS rerun
```

Workstreams B and C inform D; do not redesign PRBS until coupling asymmetry and detection floors are quantified.

---

## 8. Success criteria (campaign closure)

- Written protocol verdict: what worked, what must change.
- At least one integrity metric with documented FAR that **detects the blind event** (or a clear negative result with explanation).
- Fitted thermal model with residuals understood at the level needed for thesis + hardware changes.
- PRBS protocol spec + simulation showing recovery of \(h\) under Byrne 417-like \(d(t)\).
- Dataset and notes archived in-repo (this folder) for reproducibility.

---

## 9. Non-goals (for this phase)

- Shipping scored `integrity` JSON in production firmware before bake-off completes.
- Treating full 30-minute ΔT-to-baseline as an integrity score.
- Using node-vs-node residuals as the primary detector for an all-node disturbance.
- Mining the timeline for the student event while tuning detectors.
