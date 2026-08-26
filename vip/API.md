# SPI VIP — API contract

Version 1.0.0. Everything below is public and stable; anything not listed here is
internal and may change.

```python
import sys; sys.path.insert(0, "/path/to/reusable-protocol-vip")
from vip import SpiAgent, SpiConfig, SpiPins, Role
```

---

## `SpiPins(sclk, cs_n, mosi, miso)`

The four wires, as cocotb handles. **The VIP never names a DUT signal** — you
bind it. Any of the four may belong to any module at any level of hierarchy.

---

## `SpiConfig(...)`

| field | default | meaning |
|---|---|---|
| `mode` | `0` | 0–3. Sets `cpol`/`cpha` from the standard table |
| `cpol`, `cpha` | derived | set these instead of `mode` if you prefer |
| `word_bits` | `16` | 4–32 |
| `msb_first` | `True` | bit order |
| `cs_active_low` | `True` | CS polarity |
| `sclk_period_ns` | `100` | one full SCLK period |
| `cs_setup_ns` | `100` | CS active → first SCLK edge |
| `cs_hold_ns` | `100` | last SCLK edge → CS inactive |
| `cs_gap_ns` | `200` | CS inactive between transfers |
| `timing_tolerance_ns` | `2` | slack the checker allows on the timings above |

Read-only properties: `sample_on_rising`, `idle_sclk`, `cs_active_level`,
`mask`, `describe()`.

Invalid values raise at construction: `mode` outside 0–3, `word_bits` outside 4–32.

---

## `Role`

`Role.MASTER` — drives SCLK/CS/MOSI, samples MISO.
`Role.PASSIVE` — drives nothing; monitors, checks and covers. A passive agent has
`driver is None` and raises `RuntimeError` if asked to transfer.

---

## `SpiAgent(pins, cfg, role=Role.MASTER, log=None, name="spi_agent", enable_checker=True, enable_coverage=True)`

The one object you instantiate.

| member | type | purpose |
|---|---|---|
| `.monitor` | `SpiMonitor` | passive reconstruction; the plug-in point |
| `.driver` | `SpiDriver` or `None` | stimulus (MASTER only) |
| `.checker` | `SpiProtocolChecker` | the 9 protocol rules |
| `.scoreboard` | `SpiScoreboard` | pairs traffic against **your** model |
| `.coverage` | `SpiCoverage` | mode × width × order × burst × role |
| `.violations` | `list[Violation]` | shorthand for `checker.violations` |

| method | |
|---|---|
| `await start()` | launches the monitor. Call once. |
| `await transfer(words, cs_gap_ns=None) -> list[int]` | one CS-active period; returns the MISO words |
| `await run(sequence) -> list` | runs a `SpiSequence` |
| `set_model(fn)` | installs your reference model on the scoreboard |
| `report() -> str` | one-shot text summary |

---

## `SpiMonitor`

| method | |
|---|---|
| `subscribe(fn)` | `fn(SpiTransfer)` for every completed CS-active period |
| `subscribe_edges(fn)` | `fn(event, time_ns, detail)` — the raw stream the checker uses |
| `.transfers` | every `SpiTransfer` seen |
| `.n_transfers`, `.n_words` | counters |

The monitor reconstructs from the **wires only**. It has no access to the
driver's intent, which is what allows it to check the VIP's own master.

> The monitor publishes on the CS-inactive edge. `transfer()` returns the moment
> it drives CS inactive, so reading `n_transfers` on the very next line reports
> the previous value — wait a few ns first.

---

## `SpiTransfer` / `SpiWord`

`SpiTransfer`: `.words`, `.mosi_words`, `.miso_words`, `.start_ns`, `.end_ns`,
`.mode`, `.word_bits`, `.msb_first`.
`SpiWord`: `.mosi`, `.miso`, `.index`.

---

## `SpiScoreboard`

You supply the semantics; the VIP supplies the plumbing:

```python
def my_model(tr):
    """Return the MISO words this DUT should have produced, or None to skip.
       Any individual entry may be None to decline that word."""
    return [...]

agent.set_model(my_model)
```

`.errors`, `.checks`, `.transfers`, `.report()`.

---

## `SpiProtocolChecker`

Nine rules, evaluated from the wires: `SCLK_IDLE`, `CS_GLITCH`, `PARTIAL_WORD`,
`CS_SETUP`, `CS_HOLD`, `CS_GAP`, `SCLK_GLITCH`, `SCLK_FREQ`, `MISO_DRIVEN`.

`.violations` (list of `Violation(rule, time_ns, detail)`), `.count(rule=None)`,
`.checks`, `.enabled`, `.report()`.

---

## `SpiSequence` and the shipped library

```python
class MySeq(SpiSequence):
    name = "my_seq"
    async def body(self, agent):
        self.rx.append(await agent.transfer([0x1234]))

await agent.run(MySeq())
```

Shipped: `SingleWordSeq(word=)`, `BurstSeq(words=)`,
`RandomSeq(n_transfers=, max_words=, seed=)`, `WalkingOnesSeq()`.

---

## Deliberate-violation hooks (negative testing)

On `agent.driver`, for testing *your* checker or *your* DUT's tolerance:

- `await inject_cs_glitch(words)` — CS pulses inactive mid-word
- `await inject_sclk_while_idle()` — SCLK toggles with CS inactive
- `await inject_short_gap(words)` — two transfers with no CS-inactive gap

They are on the driver, not the agent, so they cannot be reached by accident.
