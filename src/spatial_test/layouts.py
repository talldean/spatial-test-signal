"""Speaker layouts: channel order and labels.

Orders follow the SMPTE / WAVE_FORMAT_EXTENSIBLE convention
(L R C LFE ...), which is also what most interfaces and DAWs assume.
"""

from __future__ import annotations

from dataclasses import dataclass

# WAVE_FORMAT_EXTENSIBLE speaker-position bits.
SPEAKER_BITS = {
    "L": 0x1, "R": 0x2, "C": 0x4, "LFE": 0x8,
    "Lrs": 0x10, "Rrs": 0x20,        # back left / right
    "Lss": 0x200, "Rss": 0x400,      # side left / right
    "Ltf": 0x1000, "Rtf": 0x4000,    # top front left / right
    "Ltr": 0x8000, "Rtr": 0x20000,   # top back left / right
}

LONG_NAMES = {
    "L": "Front Left", "R": "Front Right", "C": "Center", "LFE": "Subwoofer (LFE)",
    "Lss": "Side Left", "Rss": "Side Right", "Lrs": "Rear Left", "Rrs": "Rear Right",
    "Ltf": "Top Front Left", "Rtf": "Top Front Right",
    "Ltr": "Top Rear Left", "Rtr": "Top Rear Right",
}


@dataclass(frozen=True)
class Layout:
    name: str
    labels: tuple[str, ...]
    description: str

    @property
    def channels(self) -> int:
        return len(self.labels)

    def long_name(self, index: int) -> str:
        label = self.labels[index]
        return LONG_NAMES.get(label, label)

    def is_lfe(self, index: int) -> bool:
        return self.labels[index] == "LFE"

    def channel_mask(self) -> int:
        """WAVE channel mask, or 0 if any label has no standard position."""
        bits = [SPEAKER_BITS.get(label) for label in self.labels]
        if None in bits or len(set(bits)) != len(bits):
            return 0
        mask = 0
        for b in bits:
            mask |= b
        # The mask only describes order if positions are ascending bit order.
        return mask if bits == sorted(bits) else 0


LAYOUTS: dict[str, Layout] = {
    layout.name: layout
    for layout in (
        Layout("stereo", ("L", "R"), "2.0, what a laptop has today"),
        Layout("quad", ("L", "R", "Lrs", "Rrs"), "4.0 quadraphonic"),
        Layout("5.1", ("L", "R", "C", "LFE", "Lss", "Rss"), "5.1 (side surrounds)"),
        Layout("7.1", ("L", "R", "C", "LFE", "Lrs", "Rrs", "Lss", "Rss"),
               "7.1, SMPTE/WAV order; 8 outs, fits the UMC1820 lines 1-8"),
        Layout("5.1.2", ("L", "R", "C", "LFE", "Lss", "Rss", "Ltf", "Rtf"),
               "5.1.2 with top-front heights; also 8 outs"),
        Layout("octagon", tuple(f"Ring{i}" for i in range(1, 9)),
               "8 equal speakers in a ring, no LFE (ambisonic-style rigs)"),
    )
}


def make_layout(name: str | None = None, labels: str | None = None,
                channels: int | None = None) -> Layout:
    """Resolve a layout from --layout, --labels or a bare channel count."""
    if labels:
        parts = tuple(p.strip() for p in labels.split(",") if p.strip())
        if not parts:
            raise ValueError("--labels is empty")
        return Layout("custom", parts, "custom labels")
    if name:
        try:
            return LAYOUTS[name]
        except KeyError:
            raise ValueError(f"unknown layout {name!r}; try one of: {', '.join(LAYOUTS)}") from None
    if channels:
        standard = {2: "stereo", 4: "quad", 6: "5.1", 8: "7.1"}
        if channels in standard:
            return LAYOUTS[standard[channels]]
        return Layout(f"{channels}ch", tuple(f"Ch{i}" for i in range(1, channels + 1)),
                      f"{channels} unnamed channels")
    return LAYOUTS["7.1"]
