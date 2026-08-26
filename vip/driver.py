"""SPI master driver. Drives SCLK / CS / MOSI and samples MISO."""

import cocotb
from cocotb.triggers import Timer

from .config import Role
from .transfer import SpiTransfer, SpiWord


def _safe(sig, default=0):
    try:
        return int(sig.value)
    except Exception:
        return default


class SpiDriver:
    """Only meaningful in Role.MASTER; a PASSIVE agent has no driver.

    Timing is generated from SpiConfig, so changing mode, word size, bit order
    or clock rate never touches this file.
    """

    def __init__(self, pins, cfg, log):
        self.pins, self.cfg, self.log = pins, cfg, log
        self.n_transfers = 0
        self.n_words = 0
        self._idle()

    def _idle(self):
        c = self.cfg
        self.pins.sclk.value = c.idle_sclk
        self.pins.cs_n.value = 1 if c.cs_active_low else 0
        self.pins.mosi.value = 0

    async def _half(self, factor=1.0):
        await Timer(int(self.cfg.sclk_period_ns * 500 * factor), units="ps")

    def _bit_of(self, word, i):
        c = self.cfg
        return (word >> (c.word_bits - 1 - i)) & 1 if c.msb_first \
            else (word >> i) & 1

    async def transfer(self, words, cs_gap_ns=None):
        """Drive one CS-active period carrying `words`; return what MISO gave back.

        Injection hooks used by the negative tests live in `self.inject_*`; they
        default to off so normal traffic is clean.
        """
        c = self.cfg
        p = self.pins
        act = c.cs_active_level
        inact = 1 - act

        await Timer(int((cs_gap_ns if cs_gap_ns is not None else c.cs_gap_ns)
                        * 1000), units="ps")

        p.sclk.value = c.idle_sclk
        p.cs_n.value = act
        # CPHA=0 needs the first MOSI bit valid before the first SCLK edge
        p.mosi.value = self._bit_of(words[0], 0)
        await Timer(int(c.cs_setup_ns * 1000), units="ps")

        rx = []
        for wi, w in enumerate(words):
            got = 0
            for i in range(c.word_bits):
                if c.cpha == 0:
                    p.mosi.value = self._bit_of(w, i)
                    await self._half()
                    p.sclk.value = 1 - c.idle_sclk          # sampling edge
                    b = _safe(p.miso)
                    await self._half()
                    p.sclk.value = c.idle_sclk              # shifting edge
                else:
                    await self._half()
                    p.sclk.value = 1 - c.idle_sclk          # shifting edge
                    p.mosi.value = self._bit_of(w, i)
                    await self._half()
                    p.sclk.value = c.idle_sclk              # sampling edge
                    b = _safe(p.miso)
                got = ((got << 1) | b) if c.msb_first else (got | (b << i))
            rx.append(got & c.mask)
            self.n_words += 1

        await Timer(int(c.cs_hold_ns * 1000), units="ps")
        p.cs_n.value = inact
        p.mosi.value = 0
        self.n_transfers += 1
        return rx

    # ---------------- deliberate protocol violations, for negative testing ----
    async def inject_cs_glitch(self, words):
        """Pulse CS inactive in the middle of a word."""
        c, p = self.cfg, self.pins
        act, inact = c.cs_active_level, 1 - c.cs_active_level
        await Timer(int(c.cs_gap_ns * 1000), units="ps")
        p.sclk.value = c.idle_sclk
        p.cs_n.value = act
        p.mosi.value = self._bit_of(words[0], 0)
        await Timer(int(c.cs_setup_ns * 1000), units="ps")
        for i in range(c.word_bits):
            if i == c.word_bits // 2:
                p.cs_n.value = inact                 # <-- the violation
                await self._half(0.5)
                p.cs_n.value = act
            p.mosi.value = self._bit_of(words[0], i)
            await self._half()
            p.sclk.value = 1 - c.idle_sclk
            await self._half()
            p.sclk.value = c.idle_sclk
        await Timer(int(c.cs_hold_ns * 1000), units="ps")
        p.cs_n.value = inact

    async def inject_sclk_while_idle(self):
        """Toggle SCLK with CS inactive."""
        c, p = self.cfg, self.pins
        p.cs_n.value = 1 - c.cs_active_level
        await Timer(int(c.cs_gap_ns * 1000), units="ps")
        for _ in range(3):
            await self._half()
            p.sclk.value = 1 - c.idle_sclk           # <-- the violation
            await self._half()
            p.sclk.value = c.idle_sclk
        await Timer(int(c.cs_gap_ns * 1000), units="ps")

    async def inject_short_gap(self, words):
        """Two transfers back to back with almost no CS-inactive time."""
        await self.transfer(words)
        await self.transfer(words, cs_gap_ns=1)      # <-- the violation
