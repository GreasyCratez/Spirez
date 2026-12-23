# Spirez: design notes

Requested on the GreasyCratez Discord, 2026-12-21: a stereo reverberant filter in the style of a boutique pedal, for
micro-loop reverb soundscapes with few controls.

## Sources

No numbers are published for such a pedal (delay times, reverb time range, filter range, LFO range, Stretch glide
time). **Every value in the code is our own**, chosen by ear and kept inside safe ranges. No code, firmware, capture or
artwork of any pedal is used.

## What a pedal of this kind does, and how Spirez does it

| Idea | Spirez |
|---|---|
| Micro echoes feed a cathedral reverb | 3 feedback delays per side (23 to 63 ms at full clock, cross-leaking), then 3 allpasses and an 8-line Householder feedback delay network |
| Resonant low-pass filter at several points | One state-variable low-pass after the micro loops, one after the reverb, a gentle low-pass inside two reverb lines |
| Length | Reverb time 0.6 to 45 s (0.6 x 75^x); micro-loop decay follows at 0.6 times |
| Frequency + Mode Man | Cutoff 70 Hz to 13.6 kHz; the right side is mirrored, so the two sides move in opposite directions |
| Mode Env | An envelope follower opens both filters; Frequency is the sensitivity |
| Mode LFO | A sine sweeps the two sides in antiphase, 0.03 to 3 Hz: a slow pan of the tone |
| Filter | Crossfade between the unfiltered and the filtered path |
| Stretch | The wet engine runs on its own clock; Stretch halves it (linear-interpolated resampling). Length doubles, pitch drops an octave, the top goes dark, as on a real variable-clock reverb chip |
| Tap = jump, hold = morph | Morph knob, Instant to 10 s (ours) |
| Presets store the knobs | Preset: Live or 8 fixed scenes |
| Trails bypass | Tails switch |

Ours: Reso, Width, Lo Cut, Level, Morph, Tails, and a level governor (the wet is held at or under the level of the
input that fed it over the last 8 s, so long tails with resonance cannot run away), and a soft limiter at the output
(knee 0.85, ceiling 0.95).

## BENT (GC-100, moss mask, a rook in the copper)

Xtal (clock pulled down to an octave more), Addr (micro-loop read taps shifted), Jitter (random clock wobble), Rot
(low bits cut off inside the loops, by truncation toward zero so the loops still die away), Squeal (extra filter
resonance and feedback), Starve (the wet sags with the input level), Matrix (Stock / Cross / Invert the reverb's
feedback), Bend (master switch). Bend off is bit-for-bit the stock sound (tested).

## Traps met while building

* A rounding quantiser inside a feedback loop makes a limit cycle: the tail never dies. Truncate toward zero instead.
* Measured reverb time ran about 20 % short of the nominal value with the in-loop filters; the engine multiplies the
  nominal time by 1.22 so the display matches what is heard.
