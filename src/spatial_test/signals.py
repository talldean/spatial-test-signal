"""Test-signal generation: pink noise and exponential sine sweeps.

All generators return mono float32 arrays in [-1, 1]. Levels are given as
RMS in dBFS, where 0 dBFS RMS is a full-scale square wave (the usual
convention for speaker-level calibration with pink noise).
"""

from __future__ import annotations

import numpy as np

FADE_SECONDS = 0.05


def db_to_gain(db: float) -> float:
    return float(10.0 ** (db / 20.0))


def rms_dbfs(x: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
    return -np.inf if rms == 0 else 20.0 * np.log10(rms)


def apply_fade(x: np.ndarray, sample_rate: int, seconds: float = FADE_SECONDS) -> np.ndarray:
    """Raised-cosine fade in and out, so channel switches don't click."""
    n = min(int(seconds * sample_rate), len(x) // 2)
    if n <= 0:
        return x
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, n, dtype=np.float64))
    y = x.copy()
    y[:n] *= ramp
    y[-n:] *= ramp[::-1]
    return y


def pink_noise(
    duration: float,
    sample_rate: int,
    level_db: float = -20.0,
    band: tuple[float, float] | None = None,
    seed: int | None = None,
) -> np.ndarray:
    """Pink (1/f power, -3 dB/octave) noise at ``level_db`` dBFS RMS.

    Generated in the frequency domain, so the result is periodic: it loops
    seamlessly. ``band`` optionally limits it to (low_hz, high_hz), e.g.
    (500, 2000) for SPL matching of mains or (20, 120) for an LFE channel.
    The RMS level is measured after band-limiting, so a band-limited signal
    still reads ``level_db``.
    """
    n = int(round(duration * sample_rate))
    if n < 2:
        raise ValueError("duration too short")
    rng = np.random.default_rng(seed)
    spectrum = rng.standard_normal(n // 2 + 1) + 1j * rng.standard_normal(n // 2 + 1)
    freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate)
    shape = np.zeros_like(freqs)
    nz = freqs > 0
    shape[nz] = 1.0 / np.sqrt(freqs[nz])  # amplitude ~ 1/sqrt(f) -> power ~ 1/f
    if band is not None:
        lo, hi = band
        if not 0 <= lo < hi:
            raise ValueError(f"bad band {band!r}")
        shape[(freqs < lo) | (freqs > hi)] = 0.0
    x = np.fft.irfft(spectrum * shape, n=n)
    x *= db_to_gain(level_db) / np.sqrt(np.mean(x * x))
    return np.clip(x, -1.0, 1.0).astype(np.float32)


def log_sweep(
    duration: float,
    sample_rate: int,
    level_db: float = -20.0,
    f_start: float = 20.0,
    f_end: float = 20000.0,
) -> np.ndarray:
    """Exponential (Farina) sine sweep at ``level_db`` dBFS RMS, faded at both ends."""
    nyquist = sample_rate / 2
    f_end = min(f_end, nyquist * 0.95)
    if not 0 < f_start < f_end:
        raise ValueError(f"bad sweep range {f_start}..{f_end} Hz")
    n = int(round(duration * sample_rate))
    t = np.arange(n, dtype=np.float64) / sample_rate
    k = np.log(f_end / f_start)
    phase = 2 * np.pi * f_start * duration / k * (np.exp(t * k / duration) - 1.0)
    amplitude = db_to_gain(level_db) * np.sqrt(2.0)  # sine peak = RMS * sqrt(2)
    x = amplitude * np.sin(phase)
    return np.clip(apply_fade(x, sample_rate), -1.0, 1.0).astype(np.float32)


def sweep_frequency_at(t: float, duration: float, f_start: float, f_end: float) -> float:
    """Instantaneous frequency of ``log_sweep`` at time ``t``."""
    return f_start * (f_end / f_start) ** (t / duration)
