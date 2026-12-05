# Later: PRBS (or PWM pseudo-analog) integrity drive

Written 2026-10-13, before the 24-hour staircase impulse run on Byrne417_10. Do not start this until that run has measured the two corners and the degrees per joule.

The heater MOSFET is on/off. A pseudorandom binary sequence matches the pin. Fast PWM inside each bit is the way to get pseudo-analog amplitude if we need it. Smooth Gaussian noise is not available on this gate.

What the impulse fits already fixed:

- Two poles. Fast about 13 s (air gap under R1), slow about 195 s (peninsula, heater board, AHT20 board, M2.5 standoffs). Corners near 0.012 Hz and 0.0008 Hz.
- A 5 s rectangular pulse is short enough that its sinc is essentially flat across both corners. The measured spectrum there is the plant spectrum.
- The plant has rolled off by about 0.05 Hz. Bit clocks faster than a few seconds add heat and samples without new information. A 5 s bit still excites both corners.
- The sequence period has to be longer than the thermal memory. The slow tail is still moving at 10 minutes. A shorter repeat folds the board path onto the air path. An hour-scale period is the starting point (for example a 5 s bit and length 1023, about 85 minutes).
- Cross-correlation wants uniform samples at about the bit clock for the whole sequence. The staircase (half-second burst, then 10 s, then 30 s) is for a single impulse and is the wrong sampler for PRBS.

Heat budget, from the impulse-10 fit (slow jump 0.52 °F after a 5 s pulse at about 0.53 W):

- Continuous 0.53 W on the slow path would level near 20 °F. A sequence that is on half the time sits near 10 °F for the whole run.
- The fast path does not integrate; it sheds heat too quickly.
- That offset would move humidity as well as temperature, so the window cannot be the room log. "On" bits have to be short, or PWM-reduced, until the average power keeps the excursion near a degree.

Room drift sits on the slow corner. Correlation should get the air-path band cleanly. The board-path band stays mixed with the room. Coherence is the check a room event fails: temperature change that is not correlated with the heater drops low-frequency coherence while the fast band stays high.

Logging and integrity stay separate posts. A PRBS phase is rare, flagged, and left out of the room log. The 24-hour staircase run is what sets the period, the bit length, and the allowable duty.
