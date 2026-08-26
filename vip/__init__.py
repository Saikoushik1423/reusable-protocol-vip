"""
spi_vip - a reusable SPI Verification IP for cocotb.

    from vip import SpiAgent, SpiConfig, SpiPins, SpiTransfer, Role

    agent = SpiAgent(SpiPins(sclk=dut.sclk, cs_n=dut.cs_n,
                             mosi=dut.mosi, miso=dut.miso),
                     SpiConfig(mode=0, word_bits=16, sclk_period_ns=100),
                     role=Role.MASTER, log=dut._log)
    agent.monitor.subscribe(my_scoreboard.on_transfer)
    await agent.start()
    rx = await agent.transfer([0x8102, 0x0100])

Nothing in this package names a DUT signal, a register map or a testbench.
See API.md for the full contract.
"""

from .config import SpiConfig, SpiPins, Role, MODE_TABLE
from .transfer import SpiTransfer, SpiWord
from .driver import SpiDriver
from .monitor import SpiMonitor
from .checker import SpiProtocolChecker, Violation
from .scoreboard import SpiScoreboard
from .coverage import SpiCoverage
from .agent import SpiAgent
from .sequences import (SpiSequence, SingleWordSeq, BurstSeq, RandomSeq,
                        WalkingOnesSeq)

__version__ = "1.0.0"
__all__ = ["SpiConfig", "SpiPins", "Role", "MODE_TABLE", "SpiTransfer",
           "SpiWord", "SpiDriver", "SpiMonitor", "SpiProtocolChecker",
           "Violation", "SpiScoreboard", "SpiCoverage", "SpiAgent",
           "SpiSequence", "SingleWordSeq", "BurstSeq", "RandomSeq",
           "WalkingOnesSeq"]
