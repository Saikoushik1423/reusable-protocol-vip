"""
Passive SPI monitor.

It reconstructs transfers from the wires alone - it never looks at the driver's
intent - so the same monitor works against the VIP's own master, a third-party
master, or a DUT acting as master. That independence is what lets it be used as
a checker rather than an echo of the stimulus.
"""

import cocotb
from cocotb.triggers import Edge, First, Timer
from cocotb.utils import get_sim_time

from .transfer import SpiTransfer, SpiWord


def _safe(sig, default=0):
    try:
        return int(sig.value)
    except Exception:
        return default


class SpiMonitor:
    def __init__(self, pins, cfg, log, name="spi_mon"):
        self.pins, self.cfg, self.log, self.name = pins, cfg, log, name
        self._subs = []
        self._edge_subs = []
        self.transfers = []
        self.n_transfers = 0
        self.n_words = 0

    # ---- the plug-in point: anyone can listen ----
    def subscribe(self, fn):
        """fn(SpiTransfer) is called for every completed CS-active period."""
        self._subs.append(fn)
        return fn

    def subscribe_edges(self, fn):
        """fn(event, time_ns, detail) for the protocol checker."""
        self._edge_subs.append(fn)
        return fn

    def _emit_edge(self, ev, detail=None):
        t = get_sim_time("ns")
        for f in self._edge_subs:
            f(ev, t, detail)

    async def run(self):
        c, p = self.cfg, self.pins
        act = c.cs_active_level
        prev_sclk = _safe(p.sclk, c.idle_sclk)
        prev_cs = _safe(p.cs_n, 1 - act)
        cur = None
        bits_mosi = bits_miso = 0
        nbits = 0

        # Event driven, not polled. Polling at picosecond granularity across
        # microsecond-scale SPI traffic is millions of wakeups per transfer and
        # makes the regression take minutes per test; waiting on the two signals
        # that matter costs one wakeup per edge.
        while True:
            await First(Edge(p.sclk), Edge(p.cs_n))
            sclk = _safe(p.sclk, prev_sclk)
            cs = _safe(p.cs_n, prev_cs)

            # ---- CS edges ----
            if cs != prev_cs:
                if cs == act:
                    cur = SpiTransfer(start_ns=get_sim_time("ns"), mode=c.mode,
                                      word_bits=c.word_bits,
                                      msb_first=c.msb_first)
                    bits_mosi = bits_miso = nbits = 0
                    self._emit_edge("cs_active")
                else:
                    self._emit_edge("cs_inactive",
                                    {"partial_bits": nbits, "words": len(cur.words)
                                     if cur else 0})
                    if cur is not None:
                        cur.end_ns = get_sim_time("ns")
                        if nbits:
                            self._emit_edge("partial_word", {"bits": nbits})
                        self.transfers.append(cur)
                        self.n_transfers += 1
                        for f in self._subs:
                            f(cur)
                        cur = None
                prev_cs = cs

            # ---- SCLK edges ----
            if sclk != prev_sclk:
                rising = (sclk == 1)
                self._emit_edge("sclk_edge",
                                {"rising": rising, "cs_active": cs == act})
                if cs == act and cur is not None and rising == c.sample_on_rising:
                    mb = _safe(p.mosi)
                    sb = _safe(p.miso)
                    if c.msb_first:
                        bits_mosi = (bits_mosi << 1) | mb
                        bits_miso = (bits_miso << 1) | sb
                    else:
                        bits_mosi |= mb << nbits
                        bits_miso |= sb << nbits
                    nbits += 1
                    if nbits == c.word_bits:
                        cur.words.append(SpiWord(mosi=bits_mosi & c.mask,
                                                 miso=bits_miso & c.mask,
                                                 index=len(cur.words)))
                        self.n_words += 1
                        bits_mosi = bits_miso = nbits = 0
                prev_sclk = sclk
