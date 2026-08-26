"""The transaction objects the VIP produces and consumes."""

from dataclasses import dataclass, field
from typing import List


@dataclass
class SpiWord:
    """One word on the wire, both directions."""
    mosi: int = 0
    miso: int = 0
    index: int = 0

    def __str__(self):
        return f"w{self.index}: mosi=0x{self.mosi:x} miso=0x{self.miso:x}"


@dataclass
class SpiTransfer:
    """One CS-active period, containing one or more words."""
    words: List[SpiWord] = field(default_factory=list)
    start_ns: float = 0.0
    end_ns: float = 0.0
    mode: int = 0
    word_bits: int = 16
    msb_first: bool = True

    @property
    def mosi_words(self):
        return [w.mosi for w in self.words]

    @property
    def miso_words(self):
        return [w.miso for w in self.words]

    def __str__(self):
        return (f"SpiTransfer(mode={self.mode}, {self.word_bits}b, "
                f"{len(self.words)} word(s), "
                f"mosi={[hex(w.mosi) for w in self.words]}, "
                f"miso={[hex(w.miso) for w in self.words]})")
