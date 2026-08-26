# UVM form of the SPI VIP

**Not executed in this repository.** No open-source simulator elaborates
`uvm_pkg`, so this is the reviewable artifact and runs on VCS / Questa /
Xcelium. The **executed** VIP is the Python one in `../` — see the project
README for the full statement.

The class structure mirrors the Python VIP one-for-one, deliberately:

| UVM | Python |
|---|---|
| `spi_config` | `SpiConfig` |
| `spi_seq_item` | `SpiTransfer` |
| `spi_driver` | `SpiDriver` |
| `spi_monitor` | `SpiMonitor` |
| `spi_agent` | `SpiAgent` |
| `spi_coverage` | `SpiCoverage` |
| `spi_if` assertions | `SpiProtocolChecker` |
| `spi_base_seq` / `spi_burst_seq` / `spi_random_seq` | `SpiSequence` / `BurstSeq` / `RandomSeq` |

```bash
vcs -sverilog -ntb_opts uvm-1.2 +incdir+. spi_if.sv spi_pkg.sv <your tb_top.sv> -o simv
```
