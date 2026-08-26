"""
Minimal third-party integration — copy this file to start.

Everything a user of the VIP has to write is here: bind the pins, describe the
protocol, supply a reference model. Nothing else.
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import cocotb
from cocotb.triggers import Timer

from vip import SpiAgent, SpiConfig, SpiPins, Role, RandomSeq


def my_reference_model(tr):
    """Return the MISO words this DUT should have produced for `tr`.

    Return None to skip the transfer entirely, or put None in any slot to
    decline that one word.
    """
    return [None] * len(tr.words)


@cocotb.test()
async def example(dut):
    # 1. bind the four wires - the VIP never names them itself
    pins = SpiPins(sclk=dut.sclk_d1m0, cs_n=dut.cs_n_d1m0,
                   mosi=dut.mosi_d1m0, miso=dut.miso_d1m0)

    # 2. describe the protocol
    cfg = SpiConfig(mode=0, word_bits=16, msb_first=True, sclk_period_ns=100)

    # 3. instantiate and go
    agent = SpiAgent(pins, cfg, Role.MASTER, dut._log, name="my_spi")
    agent.set_model(my_reference_model)
    await agent.start()

    dut.rst_n.value = 0
    await Timer(200, units="ns")
    dut.rst_n.value = 1
    await Timer(200, units="ns")

    miso = await agent.transfer([0x8102, 0x0000])
    dut._log.info(f"got back {[hex(w) for w in miso]}")

    await agent.run(RandomSeq(n_transfers=5, max_words=3, seed=42))

    await Timer(500, units="ns")
    dut._log.info(agent.report())
    assert not agent.violations, [str(v) for v in agent.violations]
    assert not agent.scoreboard.errors, agent.scoreboard.errors
