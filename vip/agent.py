"""
SpiAgent - the single object a user instantiates.

    agent = SpiAgent(pins, cfg, role=Role.MASTER, log=dut._log)
    agent.monitor.subscribe(scoreboard.on_transfer)
    await agent.start()
    rx = await agent.transfer([0x1234])
"""

import cocotb

from .config import Role
from .driver import SpiDriver
from .monitor import SpiMonitor
from .checker import SpiProtocolChecker
from .scoreboard import SpiScoreboard
from .coverage import SpiCoverage


class SpiAgent:
    def __init__(self, pins, cfg, role=Role.MASTER, log=None, name="spi_agent",
                 enable_checker=True, enable_coverage=True):
        self.pins, self.cfg, self.role, self.log, self.name = pins, cfg, role, log, name

        self.monitor = SpiMonitor(pins, cfg, log, name=f"{name}.mon")
        self.driver = SpiDriver(pins, cfg, log) if role == Role.MASTER else None

        self.checker = SpiProtocolChecker(cfg, log, name=f"{name}.chk") \
            if enable_checker else None
        if self.checker:
            self.monitor.subscribe_edges(self.checker.on_edge)

        self.scoreboard = SpiScoreboard(log, name=f"{name}.sb")
        self.monitor.subscribe(self.scoreboard.on_transfer)

        self.coverage = SpiCoverage(cfg, role.value, name=f"{name}.cov") \
            if enable_coverage else None
        if self.coverage:
            self.monitor.subscribe(self.coverage.on_transfer)

        self._task = None

    async def start(self):
        self._task = cocotb.start_soon(self.monitor.run())
        if self.log:
            self.log.info(f"{self.name} started as {self.role.value}: "
                          f"{self.cfg.describe()}")

    async def transfer(self, words, **kw):
        if self.driver is None:
            raise RuntimeError(f"{self.name} is {self.role.value}; it cannot drive")
        return await self.driver.transfer(words, **kw)

    async def run(self, sequence):
        return await sequence.start(self)

    def set_model(self, fn):
        self.scoreboard.set_model(fn)

    @property
    def violations(self):
        return self.checker.violations if self.checker else []

    def report(self):
        parts = [f"{self.name} [{self.role.value}] {self.cfg.describe()}",
                 f"   monitor  : {self.monitor.n_transfers} transfer(s), "
                 f"{self.monitor.n_words} word(s)",
                 f"   {self.scoreboard.report()}"]
        if self.checker:
            parts.append(f"   {self.checker.report()}")
        return "\n".join(parts)
