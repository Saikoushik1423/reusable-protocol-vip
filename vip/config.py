"""Configuration objects. Everything a user tunes lives here."""

from dataclasses import dataclass, field
from enum import Enum


class Role(Enum):
    """What the agent does with the pins."""
    MASTER = "master"     # drives SCLK, CS and MOSI; samples MISO
    PASSIVE = "passive"   # drives nothing; observes and checks


# mode -> (CPOL, CPHA). Present as a table because "mode 3" is far more common
# in a datasheet than "CPOL=1, CPHA=1", and users should be able to write either.
MODE_TABLE = {0: (0, 0), 1: (0, 1), 2: (1, 0), 3: (1, 1)}


@dataclass
class SpiPins:
    """The four wires. Handles are passed in, so the VIP never names a DUT signal."""
    sclk: object
    cs_n: object
    mosi: object
    miso: object


@dataclass
class SpiConfig:
    mode: int = 0                 # 0..3, or set cpol/cpha directly
    cpol: int = None
    cpha: int = None
    word_bits: int = 16           # 4..32
    msb_first: bool = True
    cs_active_low: bool = True

    sclk_period_ns: int = 100     # one full SCLK period
    cs_setup_ns: int = 100        # CS active -> first SCLK edge
    cs_hold_ns: int = 100         # last SCLK edge -> CS inactive
    cs_gap_ns: int = 200          # CS inactive between transfers

    # checker tolerances
    timing_tolerance_ns: int = 2

    def __post_init__(self):
        if self.cpol is None or self.cpha is None:
            if self.mode not in MODE_TABLE:
                raise ValueError(f"SPI mode must be 0..3, got {self.mode}")
            self.cpol, self.cpha = MODE_TABLE[self.mode]
        else:
            for m, (p, h) in MODE_TABLE.items():
                if (p, h) == (self.cpol, self.cpha):
                    self.mode = m
        if not 4 <= self.word_bits <= 32:
            raise ValueError(f"word_bits must be 4..32, got {self.word_bits}")

    @property
    def sample_on_rising(self):
        """SPI samples on the rising edge when CPOL == CPHA, falling otherwise."""
        return self.cpol == self.cpha

    @property
    def idle_sclk(self):
        return self.cpol

    @property
    def cs_active_level(self):
        return 0 if self.cs_active_low else 1

    @property
    def mask(self):
        return (1 << self.word_bits) - 1

    def describe(self):
        return (f"mode {self.mode} (CPOL={self.cpol} CPHA={self.cpha}), "
                f"{self.word_bits}-bit, "
                f"{'MSB' if self.msb_first else 'LSB'}-first, "
                f"SCLK {self.sclk_period_ns} ns")
