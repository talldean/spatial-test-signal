# spatial-test-signal

A small command-line app that sends pink noise or sweeps to each speaker in turn, for checking a multichannel or spatial audio rig. It was built for a Behringer UMC1820 (8 line outs) but works with any interface macOS, Windows or Linux can see.

Use it to:

- **Check wiring.** Each speaker should play when the app says it does, and no other speaker should.
- **Match levels.** Play band-limited pink noise at a fixed dBFS and read an SPL meter at the listening spot.
- **Check frequency range.** Sweep each speaker and listen for rattles, dropouts or a crossover that is set wrong.

## Install

You need [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/talldean/spatial-test-signal.git
cd spatial-test-signal
uv sync
```

Then run commands with `uv run spatial-test ...`, or run `uv tool install .` to put `spatial-test` on your PATH.

## Try it on any Mac (no interface needed)

Run these from the repo folder, in order, to check the app on a laptop or desktop's built-in speakers. Turn the volume down first.

```bash
# What can it see?
uv run spatial-test devices
uv run spatial-test layouts

# Print the sequence without playing anything
uv run spatial-test play --layout stereo -s both --dry-run

# Pink noise on left, then right, 3 s each
uv run spatial-test play --layout stereo

# Noise then a sweep on each side, 10 dB quieter
uv run spatial-test play --layout stereo -s both --level -30

# Step mode: Enter = next, r = repeat, b = back, q = quit
uv run spatial-test play --layout stereo --step -d 5

# The level-matching band, looping until Ctrl-C
uv run spatial-test play --layout stereo --band 500-2000 --loop

# Only the right speaker, sweep only
uv run spatial-test play --layout stereo --only R -s sweep

# Through another output, such as a monitor's speakers (part of its name from `devices`)
uv run spatial-test play -o DELL --layout stereo

# Asking for 7.1 on a 2-output device gives a clear error
uv run spatial-test play --layout 7.1

# Export a 7.1 file, check its channel layout, and open it
uv run spatial-test export --layout 7.1 -s both --out out
afinfo out/sequence_7.1_both.wav | grep -i layout
open out/sequence_7.1_both.wav
```

Built-in speakers can't reproduce much below about 150 Hz, so the first second or so of each sweep may sound silent. That's the speakers, not the app.

## Day one with the UMC1820

```bash
uv run spatial-test devices                  # find the interface's number or name
uv run spatial-test play -o UMC1820 --step   # 7.1 pink noise, press Enter to step through speakers
```

If you don't give a layout, the app picks one from the device: 7.1 when it has 8 or more outputs, stereo when it has 2.

## Commands

| Command | What it does |
|---|---|
| `devices` | Lists output devices and how many channels each has. |
| `layouts` | Lists the built-in layouts and their channel order. |
| `play` | Plays the sequence through a device. |
| `export` | Writes the sequence to WAV files, so you don't need a device. |

### Common options (`play` and `export`)

| Option | Default | Notes |
|---|---|---|
| `--layout`, `-l` | 7.1 | `stereo`, `quad`, `5.1`, `7.1`, `5.1.2` or `octagon` |
| `--labels` | | Your own channel names instead of a layout, e.g. `L,R,C,LFE,Ls,Rs,Ltf,Rtf`. A channel named `LFE` gets the low band. |
| `--only`, `-c` | all | Which channels to test, in the order you give: `1,3,5-8`, `8-1` or `L,C,LFE` |
| `--signal`, `-s` | pink | `pink`, `sweep` or `both` |
| `--duration`, `-d` | 3 | Seconds per speaker |
| `--gap` | 0.5 | Seconds of silence between speakers |
| `--level` | -20 | dBFS RMS. Levels above -6 are refused unless you add `--allow-loud`. |
| `--band LO-HI` | full | Band-limits the pink noise on full-range speakers. `500-2000` is the usual band for SPL matching. |
| `--sweep-range LO-HI` | 20-20000 | Sweep range on full-range speakers |
| `--lfe-band LO-HI` | 20-120 | The band used for both signals on any channel named `LFE` |
| `--rate` | 48000 | Sample rate |

### `play` options

| Option | Notes |
|---|---|
| `--device`, `-o` | A device number or part of its name. The default is the system output. |
| `--step` | Waits after each speaker. Press Enter for the next speaker, `r` to repeat, `b` to go back or `q` to quit. |
| `--loop` | Repeats until you press Ctrl-C. |
| `--first-output N` | Sends channel 1 to device output N. Use it to start on a later output, such as an ADAT bank. Check the interface manual for its output numbering. |
| `--dry-run`, `-n` | Prints the sequence and plays nothing. |

### `export` options

| Option | Notes |
|---|---|
| `--out DIR` | The output folder. The default is `./out`. |
| `--per-channel` | Also writes one mono WAV for each speaker. |

The sequence file is 24-bit WAVE_FORMAT_EXTENSIBLE with the speaker mask set, so a DAW or `afinfo` sees it as 7.1 (or 5.1, and so on), not as 8 unnamed channels.

## Examples

```bash
# Before the interface arrives: test with the speakers you have
uv run spatial-test play --layout stereo -s both

# Match levels: 500 Hz to 2 kHz pink noise, 10 s per speaker, wait between speakers
uv run spatial-test play -o UMC1820 --band 500-2000 -d 10 --step

# Sweep only the surrounds, and repeat until Ctrl-C
uv run spatial-test play -o UMC1820 -s sweep --only Lrs,Rrs,Lss,Rss --loop

# 5.1.2 with heights, written to files you can play from a DAW
uv run spatial-test export --layout 5.1.2 -s both --per-channel --out signals/
```

## About the signals

- **Pink noise** is made in the frequency domain with power proportional to 1/f, which is -3 dB per octave. It is scaled to the exact RMS you ask for after any band-limiting is applied. It loops without a seam.
- **The sweep** is an exponential (Farina) sine sweep. Its RMS matches `--level`, so it is as loud as the noise.
- Each burst has a 50 ms fade in and out, so moving from one speaker to the next does not click.
- -20 dBFS RMS pink noise peaks at about -7 dBFS. Turn the monitor volume down before the first run.

## Development

```bash
uv run pytest
```
