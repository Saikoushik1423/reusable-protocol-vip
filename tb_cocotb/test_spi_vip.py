"""
Regression for the reusable SPI VIP.

Two things are being demonstrated at once:
  * the VIP works (it drives, monitors, checks and covers SPI correctly)
  * the VIP is REUSABLE (the same unmodified source drives two different DUTs
    across seven configurations) - which test 6 asserts by hashing the VIP
    sources at the start and end of the run.
"""

import hashlib
import os
import random
import sys

import cocotb
from cocotb.triggers import Timer, ClockCycles

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from vip import (SpiAgent, SpiConfig, SpiPins, Role, SpiCoverage,
                 BurstSeq, RandomSeq, WalkingOnesSeq)

RESULTS = os.environ.get("RESULTS_DIR", "../results")
VIP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "vip"))


def vip_fingerprint():
    """Hash every VIP source file; used to prove nothing was edited mid-run."""
    h = hashlib.sha256()
    for f in sorted(os.listdir(VIP_DIR)):
        if f.endswith(".py"):
            h.update(f.encode())
            h.update(open(os.path.join(VIP_DIR, f), "rb").read())
    return h.hexdigest()


FINGERPRINT_START = vip_fingerprint()
SUMMARY = []


async def settle(ns=400):
    """Let the monitor process the trailing CS edge before stats are read.

    transfer() returns the instant it drives CS inactive; the monitor's Edge
    trigger fires at the same simulation time but its coroutine has not run yet,
    so reading n_transfers immediately reports the previous value.
    """
    await Timer(ns, units="ns")


def pins_for(dut, name):
    return SpiPins(sclk=getattr(dut, f"sclk_{name}"),
                   cs_n=getattr(dut, f"cs_n_{name}"),
                   mosi=getattr(dut, f"mosi_{name}"),
                   miso=getattr(dut, f"miso_{name}"))


async def reset(dut):
    dut.rst_n.value = 0
    for n in ("d1m0", "d1m1", "d1m2", "d1m3", "d1w32", "d2", "d2lsb"):
        getattr(dut, f"cs_n_{n}").value = 1
        getattr(dut, f"mosi_{n}").value = 0
        getattr(dut, f"sclk_{n}").value = 0
    await Timer(200, units="ns")
    dut.rst_n.value = 1
    await Timer(200, units="ns")


# ---------------------------------------------------------------------------
# reference models - supplied by the USER of the VIP, not by the VIP
# ---------------------------------------------------------------------------
class Dut1Model:
    """DUT #1: pipelined register file. MISO word N is the result of word N-1."""

    def __init__(self, word_bits, nreg=8):
        self.wb, self.nreg = word_bits, nreg
        self.regs = [0] * nreg
        self.aw = (nreg - 1).bit_length()

    def __call__(self, tr):
        exp, prev = [], None
        for w in tr.mosi_words:
            exp.append(0 if prev is None else prev)
            is_wr = (w >> (self.wb - 1)) & 1
            addr = (w >> (self.wb - 1 - self.aw)) & ((1 << self.aw) - 1)
            data = w & 0xFF
            if is_wr:
                self.regs[addr] = data
                prev = (0xA5 << 8) | data
            else:
                prev = self.regs[addr]
        return exp


class Dut2Model:
    """DUT #2: echoes each word back one word later."""

    def __call__(self, tr):
        exp, prev = [], None
        for w in tr.mosi_words:
            exp.append(0 if prev is None else prev)
            prev = w
        return exp


def cmd(word_bits, write, addr, data):
    return ((1 if write else 0) << (word_bits - 1)) | (addr << (word_bits - 4)) \
        | (data & 0xFF)


# ---------------------------------------------------------------------------
@cocotb.test(timeout_time=50, timeout_unit="ms")
async def test_01_vip_selftest_modes(dut):
    """All four CPOL/CPHA modes drive the edges the spec requires.

    Checked by the VIP's own protocol checker against the VIP's own master -
    no DUT involved, so this tests the VIP rather than anything else.
    """
    await reset(dut)
    rows = []
    for mode, bus in ((0, "d1m0"), (1, "d1m1"), (2, "d1m2"), (3, "d1m3")):
        cfg = SpiConfig(mode=mode, word_bits=16, sclk_period_ns=100)
        ag = SpiAgent(pins_for(dut, bus), cfg, Role.MASTER, dut._log,
                      name=f"selftest_m{mode}")
        await ag.start()
        await ag.transfer([0x1234, 0x5678])
        await Timer(500, units="ns")
        v = len(ag.violations)
        rows.append((mode, cfg.cpol, cfg.cpha, cfg.sample_on_rising, v))
        dut._log.info(f"[test_01] mode {mode} CPOL={cfg.cpol} CPHA={cfg.cpha} "
                      f"sample_on_rising={cfg.sample_on_rising} -> {v} violation(s)")
        assert v == 0, [str(x) for x in ag.violations[:3]]
    # the four modes must not all sample on the same edge
    assert len({r[3] for r in rows}) == 2, \
        "all four modes claimed the same sampling edge, which cannot be right"


@cocotb.test(timeout_time=50, timeout_unit="ms")
async def test_02_dut1_register_rw(dut):
    """VIP master against DUT #1: write and read back every register."""
    await reset(dut)
    cfg = SpiConfig(mode=0, word_bits=16, sclk_period_ns=100)
    ag = SpiAgent(pins_for(dut, "d1m0"), cfg, Role.MASTER, dut._log, name="d1_rw")
    ag.set_model(Dut1Model(16))
    await ag.start()
    rng = random.Random(0x11)
    vals = {a: rng.randrange(256) for a in range(8)}
    for a, v in vals.items():
        await ag.transfer([cmd(16, True, a, v), 0x0000])
    for a, v in vals.items():
        rx = await ag.transfer([cmd(16, False, a, 0), 0x0000])
        assert (rx[1] & 0xFF) == v, \
            f"reg {a}: wrote 0x{v:02x}, read back 0x{rx[1] & 0xFF:02x}"
    await settle()
    dut._log.info(f"[test_02] 8 registers written and read back\n{ag.report()}")
    assert not ag.violations and not ag.scoreboard.errors
    SUMMARY.append(("dut1 register R/W", "16-bit mode 0", ag.monitor.n_transfers, 0))


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_03_dut1_word_sizes(dut):
    """The same VIP at a different word size - configuration change only."""
    await reset(dut)
    for bus, wb in (("d1m0", 16), ("d1w32", 32)):
        cfg = SpiConfig(mode=0, word_bits=wb, sclk_period_ns=100)
        ag = SpiAgent(pins_for(dut, bus), cfg, Role.MASTER, dut._log,
                      name=f"d1_w{wb}")
        ag.set_model(Dut1Model(wb))
        await ag.start()
        await ag.transfer([cmd(wb, True, 3, 0x5A), 0x0])
        rx = await ag.transfer([cmd(wb, False, 3, 0), 0x0])
        dut._log.info(f"[test_03] {wb}-bit words: read back 0x{rx[1] & 0xFF:02x}")
        assert (rx[1] & 0xFF) == 0x5A, f"{wb}-bit round trip failed"
        await settle()
        assert not ag.violations, [str(v) for v in ag.violations[:3]]
        SUMMARY.append((f"dut1 {wb}-bit", "mode 0", ag.monitor.n_transfers, 0))


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_04_dut1_all_modes(dut):
    """All four SPI modes against DUT #1, same VIP, config only."""
    await reset(dut)
    for mode, bus in ((0, "d1m0"), (1, "d1m1"), (2, "d1m2"), (3, "d1m3")):
        cfg = SpiConfig(mode=mode, word_bits=16, sclk_period_ns=100)
        ag = SpiAgent(pins_for(dut, bus), cfg, Role.MASTER, dut._log,
                      name=f"d1_m{mode}")
        ag.set_model(Dut1Model(16))
        await ag.start()
        # every mode is exercised at all three burst lengths, so the
        # mode x burst-length cross closes rather than only covering whatever
        # length this particular check happened to need
        await ag.transfer([cmd(16, True, 5, 0xC3)])                     # single
        await ag.transfer([cmd(16, True, 6, 0x11), cmd(16, True, 7, 0x22)])
        await ag.transfer([cmd(16, False, 5, 0)] + [0x0] * 5)           # 5+
        rx = await ag.transfer([cmd(16, False, 5, 0), 0x0])
        ok = (rx[1] & 0xFF) == 0xC3
        dut._log.info(f"[test_04] mode {mode}: read back 0x{rx[1] & 0xFF:02x} "
                      f"({'ok' if ok else 'WRONG'}), "
                      f"{len(ag.violations)} protocol violation(s), "
                      f"{len(ag.scoreboard.errors)} scoreboard error(s)")
        assert ok, f"mode {mode} round trip failed"
        await settle()
        assert not ag.violations and not ag.scoreboard.errors
        SUMMARY.append(("dut1 all modes", f"mode {mode}", ag.monitor.n_transfers,
                        ag.scoreboard.checks))


@cocotb.test(timeout_time=120, timeout_unit="ms")
async def test_05_dut1_random_stress(dut):
    """Randomised traffic, checked by the user-supplied model."""
    await reset(dut)
    cfg = SpiConfig(mode=0, word_bits=16, sclk_period_ns=100)
    ag = SpiAgent(pins_for(dut, "d1m0"), cfg, Role.MASTER, dut._log, name="d1_rand")
    ag.set_model(Dut1Model(16))
    await ag.start()
    rng = random.Random(0xC0DE)
    for _ in range(14):
        n = rng.randint(1, 5)
        words = [cmd(16, rng.random() < 0.5, rng.randrange(8), rng.randrange(256))
                 for _ in range(n)]
        await ag.transfer(words)
    await settle()
    dut._log.info(f"[test_05]\n{ag.report()}")
    assert not ag.violations, [str(v) for v in ag.violations[:3]]
    assert not ag.scoreboard.errors, ag.scoreboard.errors[:3]
    assert ag.scoreboard.checks > 20, "too few comparisons to mean anything"
    SUMMARY.append(("dut1 random stress", "16-bit mode 0",
                    ag.monitor.n_transfers, ag.scoreboard.checks))


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_06_dut2_reuse(dut):
    """THE reuse test: the same VIP, unmodified, against a completely different DUT.

    DUT #2 has a different word size, no register file, no command encoding, and
    one configuration is LSB-first in mode 3. If anything about DUT #1 had leaked
    into the VIP, this is where it would show.
    """
    await reset(dut)
    for bus, mode, lsb in (("d2", 0, False), ("d2lsb", 3, True)):
        cfg = SpiConfig(mode=mode, word_bits=8, msb_first=not lsb,
                        sclk_period_ns=100)
        ag = SpiAgent(pins_for(dut, bus), cfg, Role.MASTER, dut._log,
                      name=f"d2_{bus}")
        ag.set_model(Dut2Model())
        await ag.start()
        await ag.transfer([0x5A])                       # single-word burst
        rx = await ag.run(BurstSeq(words=[0xA5, 0x3C, 0xFF, 0x00, 0x81]))
        await settle()
        got = rx[0]
        dut._log.info(f"[test_06] {bus}: mode {mode}, "
                      f"{'LSB' if lsb else 'MSB'}-first, miso={[hex(x) for x in got]}")
        # the echo is one word delayed
        assert got[1:] == [0xA5, 0x3C, 0xFF, 0x00], \
            f"loopback echo wrong on {bus}: {[hex(x) for x in got]}"
        assert not ag.violations, [str(v) for v in ag.violations[:3]]
        await settle()
        assert not ag.scoreboard.errors, ag.scoreboard.errors[:3]
        SUMMARY.append(("dut2 loopback (REUSE)",
                        f"8-bit mode {mode} {'LSB' if lsb else 'MSB'}",
                        ag.monitor.n_transfers, ag.scoreboard.checks))

    assert vip_fingerprint() == FINGERPRINT_START, \
        "the VIP sources changed during the run - the reuse claim is void"
    dut._log.info(f"[test_06] VIP fingerprint unchanged: {FINGERPRINT_START[:16]}...")


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_07_passive_monitor(dut):
    """A second VIP instance in PASSIVE role observes traffic it does not drive."""
    await reset(dut)
    cfg = SpiConfig(mode=0, word_bits=16, sclk_period_ns=100)
    master = SpiAgent(pins_for(dut, "d1m0"), cfg, Role.MASTER, dut._log,
                      name="active")
    passive = SpiAgent(pins_for(dut, "d1m0"), cfg, Role.PASSIVE, dut._log,
                       name="passive", enable_coverage=True)
    await master.start()
    await passive.start()

    words = [cmd(16, True, 2, 0x77), 0x0000, cmd(16, False, 2, 0), 0x0000]
    await master.transfer(words)
    await Timer(1000, units="ns")

    a = master.monitor.transfers[-1]
    b = passive.monitor.transfers[-1]
    dut._log.info(f"[test_07] active  saw {[hex(x) for x in a.mosi_words]} / "
                  f"{[hex(x) for x in a.miso_words]}")
    dut._log.info(f"[test_07] passive saw {[hex(x) for x in b.mosi_words]} / "
                  f"{[hex(x) for x in b.miso_words]}")
    assert a.mosi_words == b.mosi_words and a.miso_words == b.miso_words, \
        "the passive monitor did not reconstruct the same transfer"
    assert passive.driver is None, "a passive agent must not have a driver"
    try:
        await passive.transfer([0x1234])
        raise AssertionError("a passive agent accepted a drive request")
    except RuntimeError:
        pass
    SUMMARY.append(("passive monitor", "16-bit mode 0",
                    passive.monitor.n_transfers, 0))


# ---------------------------------------------------------------------------
# negative tests: the checker must fire
# ---------------------------------------------------------------------------
@cocotb.test(timeout_time=50, timeout_unit="ms")
async def test_08_violation_cs_glitch(dut):
    """CS pulsed inactive mid-word must be flagged."""
    await reset(dut)
    cfg = SpiConfig(mode=0, word_bits=16, sclk_period_ns=100)
    ag = SpiAgent(pins_for(dut, "d1m0"), cfg, Role.MASTER, dut._log, name="viol_cs")
    await ag.start()
    await ag.driver.inject_cs_glitch([0x1234])
    await Timer(1000, units="ns")
    rules = {v.rule for v in ag.violations}
    dut._log.info(f"[test_08] {len(ag.violations)} violation(s), rules={sorted(rules)}")
    for v in ag.violations[:4]:
        dut._log.info(f"[test_08]   {v}")
    assert ag.violations, "the checker did not notice CS glitching mid-word"
    assert {"PARTIAL_WORD", "CS_GLITCH", "CS_GAP"} & rules, \
        f"flagged, but under the wrong rules: {rules}"
    SUMMARY.append(("VIOLATION cs glitch", "must fail", 0, len(ag.violations)))


@cocotb.test(timeout_time=50, timeout_unit="ms")
async def test_09_violation_sclk_idle(dut):
    """SCLK moving while CS is inactive must be flagged."""
    await reset(dut)
    cfg = SpiConfig(mode=0, word_bits=16, sclk_period_ns=100)
    ag = SpiAgent(pins_for(dut, "d1m1"), cfg, Role.MASTER, dut._log, name="viol_sclk")
    await ag.start()
    await ag.driver.inject_sclk_while_idle()
    await Timer(500, units="ns")
    n = ag.checker.count("SCLK_IDLE")
    dut._log.info(f"[test_09] SCLK_IDLE violations = {n}")
    for v in ag.violations[:3]:
        dut._log.info(f"[test_09]   {v}")
    assert n > 0, "the checker did not notice SCLK toggling with CS inactive"
    SUMMARY.append(("VIOLATION sclk while idle", "must fail", 0, n))


@cocotb.test(timeout_time=50, timeout_unit="ms")
async def test_10_violation_short_gap(dut):
    """Back-to-back transfers with no CS-inactive gap must be flagged."""
    await reset(dut)
    cfg = SpiConfig(mode=0, word_bits=16, sclk_period_ns=100, cs_gap_ns=200)
    ag = SpiAgent(pins_for(dut, "d1m2"), cfg, Role.MASTER, dut._log, name="viol_gap")
    await ag.start()
    await ag.driver.inject_short_gap([0x1234])
    await Timer(1000, units="ns")
    n = ag.checker.count("CS_GAP")
    dut._log.info(f"[test_10] CS_GAP violations = {n}")
    for v in ag.violations[:3]:
        dut._log.info(f"[test_10]   {v}")
    assert n > 0, "the checker did not notice the missing inter-transfer gap"
    SUMMARY.append(("VIOLATION short gap", "must fail", 0, n))

    # ---------------- artefacts ----------------
    os.makedirs(RESULTS, exist_ok=True)
    sfx = os.environ.get("RUN_TAG", "")
    with open(os.path.join(RESULTS, f"vip_summary{sfx}.txt"), "w") as f:
        f.write("SPI VIP - what ran against what\n")
        f.write("=" * 72 + "\n\n")
        f.write(f"VIP source fingerprint (sha256, all of vip/*.py):\n  "
                f"{FINGERPRINT_START}\n")
        f.write("unchanged for the whole run, so every configuration below was\n"
                "driven by the same VIP source.\n\n")
        f.write(f"{'scenario':<26}{'configuration':<26}{'transfers':>10}{'checks':>9}\n")
        f.write("-" * 72 + "\n")
        for a, b, c, d in SUMMARY:
            f.write(f"{a:<26}{b:<26}{c:>10}{d:>9}\n")

    SpiCoverage.report(dut._log,
                       path_txt=os.path.join(RESULTS, f"coverage{sfx}.txt"),
                       path_xml=os.path.join(RESULTS, f"coverage{sfx}.xml"))
    cov, size, p = SpiCoverage.totals()
    dut._log.info(f"COVERAGE_TOTAL {cov}/{size} bins = {p:.1f}%")
    with open(os.path.join(RESULTS, f"coverage_summary{sfx}.txt"), "w") as f:
        f.write(f"total_bins_covered={cov}\ntotal_bins={size}\noverall_pct={p:.2f}\n")
