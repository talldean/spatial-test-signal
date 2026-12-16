import struct
import wave

import numpy as np
import pytest

from spatial_test.cli import main
from spatial_test.layouts import LAYOUTS, make_layout
from spatial_test.sequence import Settings, build_steps, parse_channels, render
from spatial_test.wavfile import write_wav

SR = 48000


def test_layout_defaults_and_masks():
    assert make_layout().name == "7.1"
    assert make_layout(channels=2).name == "stereo"
    assert make_layout(channels=8).labels == LAYOUTS["7.1"].labels
    assert make_layout(channels=3).labels == ("Ch1", "Ch2", "Ch3")
    assert LAYOUTS["7.1"].channel_mask() == 0x63F
    assert LAYOUTS["5.1"].channel_mask() == 0x60F
    assert LAYOUTS["octagon"].channel_mask() == 0
    assert make_layout(labels="A, B ,C").labels == ("A", "B", "C")


def test_parse_channels():
    lay = LAYOUTS["7.1"]
    assert parse_channels(None, lay) == list(range(8))
    assert parse_channels("1,3,5-6", lay) == [0, 2, 4, 5]
    assert parse_channels("8-6", lay) == [7, 6, 5]
    assert parse_channels("l,C,lfe", lay) == [0, 2, 3]
    with pytest.raises(ValueError):
        parse_channels("9", lay)
    with pytest.raises(ValueError):
        parse_channels("Top", lay)


def test_render_puts_each_signal_on_its_own_channel_only():
    lay = LAYOUTS["5.1"]
    s = Settings(duration=0.5, gap=0.25, sample_rate=SR)
    steps = build_steps(lay, list(range(6)), s)
    buf = render(steps, lay.channels, s)
    seg = int(0.5 * SR)
    gap = int(0.25 * SR)
    assert buf.shape == (6 * seg + 5 * gap, 6)
    for i in range(6):
        block = buf[i * (seg + gap): i * (seg + gap) + seg]
        active = np.abs(block).max(axis=0) > 0
        assert active.tolist() == [c == i for c in range(6)]


def test_lfe_gets_low_band_for_both_signals():
    lay = LAYOUTS["7.1"]
    s = Settings(signal="both", duration=1.0, sample_rate=SR)
    steps = build_steps(lay, [3], s)
    assert [st.kind for st in steps] == ["pink", "sweep"]
    for st in steps:
        assert "20-120 Hz" in st.detail
        spec = np.abs(np.fft.rfft(st.audio)) ** 2
        f = np.fft.rfftfreq(len(st.audio), 1 / SR)
        assert spec[f > 1000].sum() < 0.01 * spec.sum()


def test_wav_roundtrip(tmp_path):
    frames = np.zeros((100, 8), dtype=np.float32)
    frames[:, 2] = 0.5
    frames[0, 7] = -1.0
    path = tmp_path / "x.wav"
    write_wav(path, frames, SR, LAYOUTS["7.1"].channel_mask())
    raw = path.read_bytes()
    assert raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"
    fmt_tag, ch, rate = struct.unpack("<HHI", raw[20:28])
    assert (fmt_tag, ch, rate) == (0xFFFE, 8, SR)
    assert struct.unpack("<I", raw[40:44])[0] == 0x63F
    with wave.open(str(path)) as w:  # stdlib reads WAVE_FORMAT_EXTENSIBLE on 3.12+
        assert (w.getnchannels(), w.getsampwidth(), w.getnframes()) == (8, 3, 100)
        data = w.readframes(1)
    samples = [int.from_bytes(data[i:i + 3], "little", signed=True) for i in range(0, 24, 3)]
    assert samples[2] == round(0.5 * 8388607) and samples[7] == -8388607


def test_export_cli(tmp_path, capsys):
    main(["export", "--out", str(tmp_path), "--layout", "stereo", "-d", "0.5", "--per-channel"])
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == ["01_L_pink.wav", "02_R_pink.wav", "sequence_stereo_pink.wav"]


def test_dry_run_needs_no_audio_device(capsys):
    main(["play", "--dry-run", "--only", "C,LFE", "-d", "0.5"])
    out = capsys.readouterr().out
    assert "Center" in out and "Subwoofer" in out and "20-120 Hz" in out


def test_loud_level_refused():
    with pytest.raises(SystemExit):
        main(["play", "--dry-run", "--level", "-3"])
