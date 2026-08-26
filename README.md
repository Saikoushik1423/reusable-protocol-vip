# reusable-protocol-vip

A **reusable SPI Verification IP** — configurable driver, passive monitor,
protocol checker, scoreboard and coverage — packaged as a component with a
documented API, and proven reusable by running the *same unmodified source*
against **two different DUTs across seven configurations**.

---

## 1. Result summary

| | |
|---|---|
| Lint | Icarus **0 errors**; Verilator `-Wall` **0 warnings** on both DUTs |
| Regression | **TESTS=10 PASS=10 FAIL=0** |
| Coverage | **33/33 bins = 100%** — all 4 modes × 3 word sizes × both bit orders × 3 burst lengths × both roles |
| Configurations exercised | 7 (16-bit modes 0–3, 32-bit mode 0, 8-bit MSB mode 0, 8-bit LSB mode 3) |
| DUTs | 2, structurally unrelated |
| Reuse proof | VIP sources SHA-256 hashed at start and end of the run — **identical** |
| Negative tests | 3 injected violations, each flagged under the right rule |

```bash
./run.sh
```

`make sim` **fails the build** if the fingerprint check does not appear, so the
reuse claim cannot silently stop being true.

---

## 2. What makes this VIP rather than a testbench

| Requirement | How it is met |
|---|---|
| Configurable, not edited | `SpiConfig`: all 4 CPOL/CPHA modes, 4–32 bit words, MSB/LSB first, CS polarity, four independent timing parameters |
| Both roles from one component | `Role.MASTER` drives; `Role.PASSIVE` only observes — same class, same monitor, same checker |
| No DUT knowledge | binds to a `SpiPins` bundle; **nothing in `vip/` names a DUT signal, register or protocol** |
| Independent checking | the monitor reconstructs from the wires only, so the checker catches the VIP's *own* master misbehaving |
| Replaceable stimulus | `SpiSequence` base class + a shipped library |
| User-owned semantics | the scoreboard takes a **user-supplied reference model**; the VIP owns the plumbing, the user owns the protocol |
| Documented contract | [`vip/API.md`](vip/API.md) — every public class, method and field |
| Proven, not asserted | two DUTs, seven configurations, hashed sources |

### The reuse proof

Anything can be made to work once, so DUT #2 is deliberately unrelated to DUT #1:

| | DUT #1 `spi_slave_regs` | DUT #2 `spi_slave_loopback` |
|---|---|---|
| word size | 16 and 32 bit | 8 bit |
| structure | register file, 8 registers | pure shift-through echo |
| protocol | `{rw, addr, data}` command encoding | none at all |
| response | pipelined register read / write echo | word echoed one word later |
| bit order | MSB first | MSB **and** LSB first |
| modes | 0, 1, 2, 3 | 0 and 3 |

and the run hashes every file in `vip/` before the first test and again in
test 6:

```
[test_06] VIP fingerprint unchanged: 89b3d2dd0da5e876...
```

`results/vip_summary.txt` lists every scenario, its configuration, and the
transfer and comparison counts, under that one fingerprint.

---

## 3. Architecture

```
   ┌──────────────────── SpiAgent (the VIP) ─────────────────────┐
   │                                                              │
   │   SpiSequencer ──► SpiDriver ──┐                             │
   │        ▲                        │  drives (MASTER role only) │
   │   SpiSequence                   ▼                            │
   │   library / user         ┌────────────┐                      │
   │                          │  SpiPins   │ sclk cs_n mosi miso  │◄──► DUT
   │                          └─────┬──────┘                      │
   │                                │ observes (always)           │
   │                          ┌─────▼──────┐                      │
   │                          │ SpiMonitor │  wires only, never   │
   │                          └─────┬──────┘  the driver's intent │
   │            ┌───────────────────┼───────────────────┐         │
   │            ▼                   ▼                   ▼         │
   │   SpiProtocolChecker     SpiScoreboard       SpiCoverage     │
   │   (9 rules)              (YOUR model)        (5 points,      │
   │                                               2 crosses)     │
   └──────────────────────────────────────────────────────────────┘
```

Integration is four lines — the whole of `examples/minimal_integration.py`
beyond the model:

```python
pins  = SpiPins(sclk=dut.sclk, cs_n=dut.cs_n, mosi=dut.mosi, miso=dut.miso)
cfg   = SpiConfig(mode=0, word_bits=16, sclk_period_ns=100)
agent = SpiAgent(pins, cfg, Role.MASTER, dut._log)
agent.set_model(my_reference_model)
await agent.start()
```

---

## 4. The checker, and proving it works

Nine rules evaluated from the wires: `SCLK_IDLE`, `CS_GLITCH`, `PARTIAL_WORD`,
`CS_SETUP`, `CS_HOLD`, `CS_GAP`, `SCLK_GLITCH`, `SCLK_FREQ`, `MISO_DRIVEN`.

A checker that never fires is worth nothing, so the driver ships **deliberate
violation hooks** and three tests require them to be caught:

| Test | Injected | Flagged |
|---|---|---|
| 8 | CS pulsed inactive mid-word | 7 violations — `PARTIAL_WORD`, `CS_GLITCH`, `CS_GAP` |
| 9 | SCLK toggled with CS inactive | 3 × `SCLK_IDLE` |
| 10 | two transfers with no CS-inactive gap | 1 × `CS_GAP` |

and tests 2–7 require **zero** violations, so the checker is pinned from both
sides.

### A false positive the self-test caught

The first run flagged `SCLK_IDLE` in mode 2 only. The cause was the checker, not
the stimulus: when a CPOL=1 agent takes over a bus left low, SCLK moving *up to*
its idle level is a legal settle, not a violation. The rule now flags only a
transition *away from* idle:

```python
new_level = 1 if detail["rising"] else 0
if new_level != c.idle_sclk:
    self._flag("SCLK_IDLE", t, ...)
```

Test 1 — the VIP checking its own master with no DUT involved — is what exposed
it, which is the argument for a self-test that does not need a DUT to be
meaningful.

---

## 5. Two other things worth recording

**The DUTs needed CS as an asynchronous frame reset.** Framing state cleared
inside a clocked branch never clears, because with CS inactive there are no SCLK
edges at all — so the next burst inherited the previous one's bit count and
pending response. `wire frame_rst_n = rst_n & ~cs_n;` fixes it and is what a real
slave does. Writing it as `posedge cs_n` in the sensitivity list instead would
have worked too, but trips `SYNCASYNCNET`; forming a proper reset term keeps the
lint clean without a waiver.

**The monitor was 1000× too slow.** It originally polled at `Timer(1, units="ps")`,
which is millions of wakeups per transfer. Waiting on the two signals that matter
instead —

```python
await First(Edge(p.sclk), Edge(p.cs_n))
```

— took the regression from minutes to **0.5 s**. Worth recording because a VIP
that is slow is a VIP nobody uses, and the fix is invisible from the outside.

---

## 6. UVM form

[`vip/sv/`](vip/sv/) contains the same VIP as UVM — `spi_config`, `spi_seq_item`,
`spi_driver`, `spi_monitor`, `spi_agent`, `spi_coverage`, a sequence library, and
`spi_if` with always-on SVA (`a_sclk_idle`, `a_miso_hiz`, `a_mosi_stable`) so the
assertions bind wherever the VIP binds.

**It is not executed here.** No open-source simulator elaborates `uvm_pkg`; it
runs on VCS / Questa / Xcelium. The class structure mirrors the Python VIP
one-for-one so the two read side by side. All results in this README come from
the Python VIP.

---

## 7. Layout & how to run

```
reusable-protocol-vip/
├── PLAN.md  README.md  Makefile  run.sh  requirements.txt
├── vip/                     THE PRODUCT
│   ├── API.md               the documented contract
│   ├── config.py            SpiConfig, SpiPins, Role
│   ├── transfer.py          SpiTransfer, SpiWord
│   ├── driver.py            master driver + violation-injection hooks
│   ├── monitor.py           passive, wire-only reconstruction
│   ├── checker.py           the 9 protocol rules
│   ├── scoreboard.py        plumbing; the model is the user's
│   ├── coverage.py          ships with the VIP
│   ├── sequences.py         base class + library
│   ├── agent.py             the one object a user instantiates
│   └── sv/                  the UVM form (not executed)
├── dut/                     two deliberately unrelated SPI slaves
├── examples/                minimal third-party integration
├── tb_cocotb/               the 10 tests
└── results/                 logs, vip_summary.txt, coverage, VCD
```

```bash
./run.sh
make lint ; make sim ; make waves
cd tb_cocotb && make TESTCASE=test_06_dut2_reuse
```

---

## 8. What this demonstrates

- **VIP design, not testbench design.** Configuration objects instead of edits,
  a monitor that reconstructs from wires so it can check its own driver, a
  scoreboard that takes the user's model rather than assuming a protocol, a
  documented API, and a copy-and-go example.
- **Reuse proven mechanically.** Two structurally unrelated DUTs across seven
  configurations under one SHA-256 fingerprint, with the build failing if the
  proof stops appearing.
- **A checker pinned from both sides.** Three injected violations that must be
  caught, zero tolerated everywhere else — plus a false positive the VIP's own
  DUT-free self-test found and the fix that followed from reading the rule
  properly rather than loosening it.
