# PLAN — Project 8: `reusable-protocol-vip`

A **reusable SPI Verification IP** — driver, monitor, sequencer, protocol
checker, coverage — packaged as a component with a documented API that plugs into
*other people's* testbenches, not a one-off testbench welded to one DUT.

---

## 1. What makes it VIP rather than a testbench

The brief for this project is reusability, so that is what the design is
organised around:

| Requirement | How it is met |
|---|---|
| **Configurable, not edited** | `SpiConfig` object: all four SPI modes (CPOL/CPHA), clock frequency, word size 4–32 bits, MSB/LSB first, CS polarity, inter-word gap, per-transfer overrides |
| **Both roles from one component** | the same VIP is a **master** (drives SCLK/CS/MOSI) or a **passive monitor**, selected by configuration |
| **No DUT knowledge** | the VIP binds to a `SpiPins` bundle; nothing in it names a DUT signal |
| **Independent checking** | the protocol checker watches the wires and flags violations regardless of who drove them — it works against the VIP's own master too |
| **Layered, replaceable stimulus** | `SpiSequence` base class; the VIP ships a library and users add their own |
| **Reusable analysis** | monitor publishes to any number of subscribers (scoreboard, coverage, user callbacks) |
| **Documented contract** | `vip/API.md` — every public class, method and configuration field |
| **Proven reusable** | demonstrated against **two different DUTs** with **zero VIP changes** |

A second, deliberately different DUT is the actual test of reusability: anything
can be made to work once.

---

## 2. Scope

### In scope
- `vip/` — the Python VIP: `SpiConfig`, `SpiPins`, `SpiTransfer`, `SpiDriver`,
  `SpiMonitor`, `SpiSequencer`, `SpiProtocolChecker`, `SpiScoreboard`,
  `SpiCoverage`, `SpiAgent`, plus a sequence library.
- `vip/sv/` — the equivalent **UVM** VIP (agent, driver, monitor, sequencer,
  config object, `spi_if` with SVA protocol assertions, sequence library),
  shipped as the reviewable artifact. Not executed — see §3.
- `dut/spi_slave_regs.sv` — DUT #1: an SPI slave with a register file.
- `dut/spi_slave_loopback.sv` — DUT #2: a deliberately different SPI slave
  (echo/shift, different word size, different mode) to prove reuse.
- Negative testing: protocol violations injected on purpose, which the checker
  must flag.

### Out of scope
- Quad/dual SPI, DDR SPI, XIP.
- SPI *slave* driver role (the VIP is master or passive monitor).

---

## 3. Tool decision

Same constraint as Projects 1 and 3: no open-source simulator elaborates
`uvm_pkg`. So the UVM VIP under `vip/sv/` is written and documented but **not
run**, and the executed VIP is the Python one, driving real RTL through Icarus.
Both are labelled everywhere they appear.

---

## 4. Block diagram

```
   ┌──────────────────── SpiAgent (the VIP) ─────────────────────┐
   │                                                              │
   │   SpiSequencer ──► SpiDriver ──┐                             │
   │        ▲                        │  drives (ACTIVE role only) │
   │        │                        ▼                            │
   │   SpiSequence            ┌────────────┐                      │
   │   library / user         │  SpiPins   │ sclk cs_n mosi miso  │◄──► DUT
   │                          └─────┬──────┘                      │
   │                                │ observes (always)           │
   │                          ┌─────▼──────┐                      │
   │                          │ SpiMonitor │                      │
   │                          └─────┬──────┘                      │
   │            ┌───────────────────┼───────────────────┐         │
   │            ▼                   ▼                   ▼         │
   │   SpiProtocolChecker     SpiScoreboard       SpiCoverage     │
   │   (10 rules, works on    (user-supplied      (mode x width   │
   │    anyone's traffic)      reference model)    x direction)   │
   └──────────────────────────────────────────────────────────────┘

   plug-in contract:  agent = SpiAgent(SpiPins(...), SpiConfig(...), role)
                      agent.monitor.subscribe(my_callback)
                      await agent.start();  await agent.run(my_sequence)
```

---

## 5. The protocol checker's rules

| # | Rule |
|---|---|
| 1 | SCLK must be at its CPOL idle level whenever CS is inactive |
| 2 | CS must be stable for the whole transfer (no glitch mid-word) |
| 3 | MOSI must be stable across the sampling edge |
| 4 | the number of SCLK edges per CS-active period must be a whole number of words |
| 5 | CS setup time before the first SCLK edge ≥ configured minimum |
| 6 | CS hold time after the last SCLK edge ≥ configured minimum |
| 7 | inter-transfer CS-inactive gap ≥ configured minimum |
| 8 | SCLK must not glitch (no pulse shorter than half a configured period) |
| 9 | MISO must not be driven while CS is inactive |
| 10 | the observed SCLK frequency must match the configuration |

## 6. Test list

| # | Test | What it proves |
|---|---|---|
| 1 | `vip_selftest_modes` | all four CPOL/CPHA modes produce the sampling/driving edges the spec requires — checked against the checker, not against a DUT |
| 2 | `dut1_register_rw` | VIP master ↔ DUT #1: write and read back every register |
| 3 | `dut1_word_sizes` | 8/16/32-bit words against the same DUT, config change only |
| 4 | `dut1_all_modes` | all four SPI modes against DUT #1 |
| 5 | `dut1_random_stress` | randomised transfers, scoreboarded |
| 6 | `dut2_loopback` | **the same VIP, unmodified, against a different DUT** |
| 7 | `passive_monitor` | a second VIP instance in monitor-only role observes traffic it does not drive and reconstructs it identically |
| 8 | `violation_cs_glitch` | CS glitched mid-word → checker **must** flag it |
| 9 | `violation_sclk_idle` | SCLK moved while CS inactive → checker **must** flag it |
| 10 | `violation_short_gap` | inter-transfer gap violated → checker **must** flag it |

## 7. Pass / fail criteria (exact)

1. Icarus 0 errors, Verilator `-Wall` 0 warnings on both DUTs.
2. `TESTS=10 PASS=10 FAIL=0`.
3. Tests 8–10 must each produce a **non-zero** violation count naming the right
   rule, and tests 2–7 must produce **zero** violations. A checker that never
   fires and a checker that always fires are equally useless.
4. Test 6 must run with the **VIP source unmodified** between DUT #1 and DUT #2 —
   asserted by hashing the VIP files at the start and end of the run.
5. Coverage: all four modes, all three word sizes, both directions, both roles.
6. `vip/API.md` documents every public entry point, and `examples/` contains a
   minimal working integration a third party could copy.
