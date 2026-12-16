"""Build the per-speaker test sequence: which channel gets what, and when."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .layouts import Layout
from .signals import apply_fade, log_sweep, pink_noise

LFE_BAND = (20.0, 120.0)


@dataclass(frozen=True)
class Settings:
    signal: str = "pink"          # "pink" | "sweep" | "both"
    duration: float = 3.0         # seconds of signal per speaker (per signal type)
    gap: float = 0.5              # silence between speakers
    level_db: float = -20.0       # dBFS RMS
    sample_rate: int = 48000
    band: tuple[float, float] | None = None   # pink-noise band for full-range speakers
    sweep_range: tuple[float, float] = (20.0, 20000.0)
    lfe_band: tuple[float, float] = LFE_BAND  # applied to LFE channels for both signal types
    seed: int | None = 0


@dataclass(frozen=True)
class Step:
    channel: int        # 0-based output index
    label: str
    name: str
    kind: str           # "pink" | "sweep"
    detail: str
    audio: np.ndarray   # mono


def signal_kinds(signal: str) -> list[str]:
    if signal == "both":
        return ["pink", "sweep"]
    if signal in ("pink", "sweep"):
        return [signal]
    raise ValueError(f"unknown signal {signal!r}")


def build_step(layout: Layout, channel: int, kind: str, s: Settings) -> Step:
    lfe = layout.is_lfe(channel)
    if kind == "pink":
        band = s.lfe_band if lfe else s.band
        audio = apply_fade(pink_noise(s.duration, s.sample_rate, s.level_db, band, s.seed), s.sample_rate)
        detail = "pink noise" + (f" {band[0]:g}-{band[1]:g} Hz" if band else " full band")
    else:
        lo, hi = s.lfe_band if lfe else s.sweep_range
        audio = log_sweep(s.duration, s.sample_rate, s.level_db, lo, hi)
        detail = f"log sweep {lo:g}-{hi:g} Hz"
    detail += f", {s.level_db:g} dBFS RMS"
    return Step(channel, layout.labels[channel], layout.long_name(channel), kind, detail, audio)


def build_steps(layout: Layout, channels: list[int], s: Settings) -> list[Step]:
    return [build_step(layout, ch, kind, s) for ch in channels for kind in signal_kinds(s.signal)]


def render(steps: list[Step], total_channels: int, s: Settings) -> np.ndarray:
    """Concatenate steps into one (frames x channels) buffer with gaps."""
    gap = np.zeros((int(s.gap * s.sample_rate), total_channels), dtype=np.float32)
    blocks = []
    for step in steps:
        block = np.zeros((len(step.audio), total_channels), dtype=np.float32)
        block[:, step.channel] = step.audio
        blocks += [block, gap]
    if not blocks:
        return np.zeros((0, total_channels), dtype=np.float32)
    return np.concatenate(blocks[:-1])


def parse_channels(spec: str | None, layout: Layout) -> list[int]:
    """'1,3,5-8' or labels 'L,C,LFE' -> 0-based indices, in the order given."""
    if not spec:
        return list(range(layout.channels))
    out: list[int] = []
    upper = [lab.upper() for lab in layout.labels]
    for part in (p.strip() for p in spec.split(",")):
        if not part:
            continue
        if part.upper() in upper:
            out.append(upper.index(part.upper()))
        elif "-" in part and all(x.strip().isdigit() for x in part.split("-", 1)):
            a, b = (int(x) for x in part.split("-", 1))
            step = 1 if b >= a else -1
            out += [i - 1 for i in range(a, b + step, step)]
        elif part.isdigit():
            out.append(int(part) - 1)
        else:
            raise ValueError(f"unknown channel {part!r}; use 1-based numbers or labels {layout.labels}")
    bad = [i + 1 for i in out if not 0 <= i < layout.channels]
    if bad:
        raise ValueError(f"channel(s) {bad} outside 1..{layout.channels}")
    return out
