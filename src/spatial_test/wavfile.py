"""Minimal multichannel WAV writer (24-bit PCM, WAVE_FORMAT_EXTENSIBLE).

The stdlib ``wave`` module writes plain PCM headers with no channel mask,
so players can't tell 7.1 from 8 unrelated channels. This writes the
extensible header with the speaker mask when the layout has one.
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

WAVE_FORMAT_EXTENSIBLE = 0xFFFE
KSDATAFORMAT_SUBTYPE_PCM = bytes.fromhex("0100000000001000800000aa00389b71")


def to_pcm24(frames: np.ndarray) -> bytes:
    """float [-1, 1] (frames x channels) -> interleaved little-endian 24-bit bytes."""
    ints = np.round(np.clip(frames, -1.0, 1.0) * 8388607.0).astype("<i4")
    as_bytes = ints.reshape(-1).view(np.uint8).reshape(-1, 4)
    return as_bytes[:, :3].tobytes()


def write_wav(path: str | Path, frames: np.ndarray, sample_rate: int, channel_mask: int = 0) -> None:
    if frames.ndim == 1:
        frames = frames[:, None]
    n_frames, channels = frames.shape
    bits = 24
    block_align = channels * bits // 8
    data = to_pcm24(frames)
    fmt = struct.pack(
        "<HHIIHHHHI16s",
        WAVE_FORMAT_EXTENSIBLE, channels, sample_rate, sample_rate * block_align,
        block_align, bits, 22, bits, channel_mask, KSDATAFORMAT_SUBTYPE_PCM,
    )
    pad = b"\x00" if len(data) % 2 else b""
    riff_size = 4 + (8 + len(fmt)) + (8 + len(data) + len(pad))
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", riff_size) + b"WAVE")
        f.write(b"fmt " + struct.pack("<I", len(fmt)) + fmt)
        f.write(b"data" + struct.pack("<I", len(data)) + data + pad)
