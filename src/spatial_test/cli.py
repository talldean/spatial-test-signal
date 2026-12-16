"""spatial-test: send pink noise or sweeps to each speaker in turn."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from .layouts import LAYOUTS, make_layout
from .sequence import Settings, Step, build_steps, parse_channels, render
from .signals import rms_dbfs
from .wavfile import write_wav

MAX_LEVEL_DB = -6.0


def _band(text: str) -> tuple[float, float]:
    try:
        lo, hi = (float(x) for x in text.replace(":", "-").split("-", 1))
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected LOW-HIGH in Hz, got {text!r}") from None
    if not 0 <= lo < hi:
        raise argparse.ArgumentTypeError(f"bad range {text!r}")
    return lo, hi


def _add_signal_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("speakers")
    g.add_argument("--layout", "-l", choices=list(LAYOUTS), help="speaker layout (default 7.1)")
    g.add_argument("--labels", help="custom comma-separated labels instead of --layout, e.g. L,R,C,LFE,A,B")
    g.add_argument("--only", "-c", metavar="SPEC",
                   help="channels to test, in order: '1,3,5-8' or labels 'L,C,LFE' (default all)")
    s = p.add_argument_group("signal")
    s.add_argument("--signal", "-s", choices=["pink", "sweep", "both"], default="pink")
    s.add_argument("--duration", "-d", type=float, default=3.0, help="seconds per speaker (default 3)")
    s.add_argument("--gap", type=float, default=0.5, help="seconds of silence between speakers (default 0.5)")
    s.add_argument("--level", type=float, default=-20.0,
                   help=f"dBFS RMS (default -20; capped at {MAX_LEVEL_DB:g} unless --allow-loud)")
    s.add_argument("--allow-loud", action="store_true", help="permit --level above the cap")
    s.add_argument("--band", type=_band, metavar="LO-HI",
                   help="band-limit pink noise on full-range speakers, e.g. 500-2000 for SPL matching")
    s.add_argument("--sweep-range", type=_band, default=(20.0, 20000.0), metavar="LO-HI",
                   help="sweep range for full-range speakers (default 20-20000)")
    s.add_argument("--lfe-band", type=_band, default=(20.0, 120.0), metavar="LO-HI",
                   help="band used for any channel labelled LFE (default 20-120)")
    s.add_argument("--rate", type=int, default=48000, help="sample rate (default 48000)")


def _settings(args: argparse.Namespace) -> Settings:
    if args.level > MAX_LEVEL_DB and not args.allow_loud:
        sys.exit(f"--level {args.level:g} is above {MAX_LEVEL_DB:g} dBFS; add --allow-loud if you mean it")
    if args.duration <= 0.2 or args.gap < 0:
        sys.exit("--duration must be > 0.2 s and --gap >= 0")
    return Settings(signal=args.signal, duration=args.duration, gap=args.gap, level_db=args.level,
                    sample_rate=args.rate, band=args.band, sweep_range=args.sweep_range,
                    lfe_band=args.lfe_band)


def _layout_and_channels(args: argparse.Namespace, default_count: int | None = None):
    try:
        layout = make_layout(args.layout, args.labels, None if (args.layout or args.labels) else default_count)
        return layout, parse_channels(args.only, layout)
    except ValueError as e:
        sys.exit(str(e))


def _describe(step: Step, output: int) -> str:
    return f"out {output:>2}  {step.label:<5} {step.name:<18} {step.detail}"


# ---------------------------------------------------------------- commands

def cmd_layouts(_: argparse.Namespace) -> None:
    for layout in LAYOUTS.values():
        print(f"{layout.name:<8} {layout.channels}ch  {' '.join(layout.labels):<34} {layout.description}")


def _sd():
    try:
        import sounddevice as sd
    except OSError as e:  # PortAudio missing
        sys.exit(f"audio unavailable ({e}); 'export' still works")
    return sd


def cmd_devices(_: argparse.Namespace) -> None:
    sd = _sd()
    default_out = sd.default.device[1]
    for i, d in enumerate(sd.query_devices()):
        if d["max_output_channels"] > 0:
            mark = "*" if i == default_out else " "
            print(f"{mark}{i:>3}  {d['max_output_channels']:>2} out  {d['name']}"
                  f"  ({d['default_samplerate']:g} Hz)")
    print("\n* = system default. Pass --device with the number or part of the name.")


def cmd_play(args: argparse.Namespace) -> None:
    s = _settings(args)
    sd = None if args.dry_run else _sd()

    device_channels = None
    device_name = "default output"
    if sd is not None:
        try:
            info = sd.query_devices(args.device, "output")
        except (ValueError, sd.PortAudioError) as e:
            sys.exit(f"output device {args.device!r}: {e}\nRun 'spatial-test devices' to list them.")
        device_channels = int(info["max_output_channels"])
        device_name = info["name"]

    # No layout given: fit the device (stereo on a laptop, 7.1 on an 8-out interface).
    default_count = None
    if device_channels is not None and not (args.layout or args.labels):
        fit = device_channels - (args.first_output - 1)
        default_count = 8 if fit >= 8 else fit
    layout, channels = _layout_and_channels(args, default_count)

    width = args.first_output - 1 + layout.channels
    if device_channels is not None and width > device_channels:
        sys.exit(f"{device_name} has {device_channels} outputs; layout {layout.name} from output "
                 f"{args.first_output} needs {width}. Use --layout stereo, --labels, or a bigger interface.")

    steps = build_steps(layout, channels, s)
    print(f"{device_name}: {layout.name} ({' '.join(layout.labels)}), "
          f"{s.signal}, {s.duration:g}s each, {s.level_db:g} dBFS RMS")
    if args.step:
        print("Step mode: Enter = next, r = repeat, b = back, q = quit")

    offset = args.first_output - 1
    try:
        while True:
            i = 0
            while i < len(steps):
                step = steps[i]
                print(_describe(step, step.channel + 1 + offset), flush=True)
                if sd is not None:
                    buf = np.zeros((len(step.audio), width), dtype=np.float32)
                    buf[:, step.channel + offset] = step.audio
                    sd.play(buf, s.sample_rate, device=args.device, blocking=True)
                if args.step:
                    cmd = input("  > ").strip().lower()
                    if cmd == "q":
                        return
                    if cmd == "r":
                        continue
                    if cmd == "b":
                        i = max(0, i - 1)
                        continue
                elif sd is not None and s.gap and i < len(steps) - 1:
                    sd.sleep(int(s.gap * 1000))
                i += 1
            if not args.loop or args.dry_run:
                return
            if sd is not None and s.gap:
                sd.sleep(int(s.gap * 1000))
    except (KeyboardInterrupt, EOFError):
        print("\nstopped")
    finally:
        if sd is not None:
            sd.stop()


def cmd_export(args: argparse.Namespace) -> None:
    s = _settings(args)
    layout, channels = _layout_and_channels(args)
    steps = build_steps(layout, channels, s)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    mask = layout.channel_mask()

    seq = render(steps, layout.channels, s)
    seq_path = out / f"sequence_{layout.name}_{s.signal}.wav"
    write_wav(seq_path, seq, s.sample_rate, mask)
    print(f"{seq_path}  ({layout.channels}ch, {len(seq) / s.sample_rate:.1f}s)")
    t = 0.0
    for step in steps:
        print(f"  {t:6.2f}s  {_describe(step, step.channel + 1)}")
        t += len(step.audio) / s.sample_rate + s.gap

    if args.per_channel:
        for step in steps:
            path = out / f"{step.channel + 1:02d}_{step.label}_{step.kind}.wav"
            write_wav(path, step.audio, s.sample_rate)
            print(f"{path}  (mono, {rms_dbfs(step.audio):.1f} dBFS RMS incl. fades)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="spatial-test", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("devices", help="list audio output devices").set_defaults(func=cmd_devices)
    sub.add_parser("layouts", help="list built-in speaker layouts").set_defaults(func=cmd_layouts)

    play = sub.add_parser("play", help="play the test sequence through an audio device")
    play.add_argument("--device", "-o", help="output device number or name substring (default: system default)")
    play.add_argument("--first-output", type=int, default=1, metavar="N",
                      help="device output that channel 1 goes to, e.g. to start on an ADAT bank (default 1)")
    play.add_argument("--step", action="store_true", help="wait for Enter between speakers")
    play.add_argument("--loop", action="store_true", help="repeat until Ctrl-C")
    play.add_argument("--dry-run", "-n", action="store_true", help="print the sequence, play nothing")
    _add_signal_args(play)
    play.set_defaults(func=cmd_play)

    exp = sub.add_parser("export", help="write the sequence to WAV files (no audio device needed)")
    exp.add_argument("--out", default="out", help="output folder (default ./out)")
    exp.add_argument("--per-channel", action="store_true", help="also write one mono file per speaker")
    _add_signal_args(exp)
    exp.set_defaults(func=cmd_export)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    if getattr(args, "first_output", 1) < 1:
        sys.exit("--first-output starts at 1")
    args.func(args)


if __name__ == "__main__":
    main()
