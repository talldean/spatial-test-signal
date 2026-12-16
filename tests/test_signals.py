import numpy as np
import pytest

from spatial_test.signals import log_sweep, pink_noise, rms_dbfs, sweep_frequency_at

SR = 48000


def band_power(x, lo, hi):
    spec = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return spec[(f >= lo) & (f < hi)].sum()


def test_pink_noise_level_is_exact():
    x = pink_noise(2.0, SR, level_db=-20, seed=1)
    assert rms_dbfs(x) == pytest.approx(-20, abs=0.05)
    assert np.abs(x).max() <= 1.0


def test_pink_noise_has_equal_power_per_octave():
    x = pink_noise(4.0, SR, seed=2)
    octaves = [band_power(x, f, 2 * f) for f in (125, 250, 500, 1000, 2000, 4000)]
    db = 10 * np.log10(np.array(octaves) / octaves[0])
    assert np.all(np.abs(db) < 1.0), db  # flat per octave == -3 dB/oct per Hz


def test_pink_noise_band_limit():
    x = pink_noise(2.0, SR, band=(20, 120), seed=3)
    assert rms_dbfs(x) == pytest.approx(-20, abs=0.05)
    assert band_power(x, 200, SR / 2) < 1e-9 * band_power(x, 20, 120)


def test_pink_noise_is_deterministic_with_seed():
    assert np.array_equal(pink_noise(0.5, SR, seed=7), pink_noise(0.5, SR, seed=7))


def test_sweep_level_and_frequency():
    dur = 2.0
    x = log_sweep(dur, SR, level_db=-20, f_start=100, f_end=10000)
    # RMS ignoring the 50 ms fades
    core = x[int(0.1 * SR):-int(0.1 * SR)]
    assert rms_dbfs(core) == pytest.approx(-20, abs=0.1)
    # count zero crossings around the midpoint: should be ~1 kHz there
    mid = int(dur / 2 * SR)
    win = x[mid - 480:mid + 480]
    crossings = np.count_nonzero(np.diff(np.signbit(win)))
    measured = crossings / 2 / (len(win) / SR)
    assert measured == pytest.approx(sweep_frequency_at(dur / 2, dur, 100, 10000), rel=0.1)


def test_sweep_starts_and_ends_silent():
    x = log_sweep(1.0, SR)
    assert x[0] == 0 and abs(x[-1]) < 1e-6


def test_sweep_end_clamped_below_nyquist():
    x = log_sweep(0.5, 8000, f_end=20000)
    assert np.isfinite(x).all()
