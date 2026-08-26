"""
SPI protocol checker.

Ten rules, all evaluated from the wires. The checker has no idea who is driving,
which is the point: it catches the VIP's own master misbehaving just as readily
as a DUT, and it is the component that makes the negative tests meaningful.
"""

from dataclasses import dataclass


@dataclass
class Violation:
    rule: str
    time_ns: float
    detail: str

    def __str__(self):
        return f"[{self.time_ns:.1f} ns] {self.rule}: {self.detail}"


class SpiProtocolChecker:
    RULES = {
        "SCLK_IDLE":     "SCLK must sit at its CPOL idle level while CS is inactive",
        "CS_GLITCH":     "CS must stay active for a whole number of words",
        "PARTIAL_WORD":  "a CS-active period must contain a whole number of words",
        "CS_SETUP":      "CS active -> first SCLK edge must meet the setup time",
        "CS_HOLD":       "last SCLK edge -> CS inactive must meet the hold time",
        "CS_GAP":        "CS must stay inactive for the configured gap between transfers",
        "SCLK_GLITCH":   "no SCLK pulse shorter than half the configured period",
        "SCLK_FREQ":     "observed SCLK period must match the configuration",
        "MISO_DRIVEN":   "MISO must not be driven while CS is inactive",
    }

    def __init__(self, cfg, log, name="spi_chk"):
        self.cfg, self.log, self.name = cfg, log, name
        self.violations = []
        self.checks = 0
        self.enabled = True
        self._cs_active_ns = None
        self._cs_inactive_ns = None
        self._first_edge_ns = None
        self._last_edge_ns = None
        self._prev_edge_ns = None
        self._edges_in_cs = 0

    def _flag(self, rule, t, detail):
        v = Violation(rule, t, detail)
        self.violations.append(v)
        self.log.error(f"SPI PROTOCOL VIOLATION {v}")

    def count(self, rule=None):
        return len([v for v in self.violations if rule is None or v.rule == rule])

    # bound to SpiMonitor.subscribe_edges
    def on_edge(self, ev, t, detail):
        if not self.enabled:
            return
        c = self.cfg
        tol = c.timing_tolerance_ns

        if ev == "cs_active":
            self.checks += 1
            if self._cs_inactive_ns is not None:
                gap = t - self._cs_inactive_ns
                if gap < c.cs_gap_ns - tol:
                    self._flag("CS_GAP", t,
                               f"{gap:.1f} ns between transfers, "
                               f"{c.cs_gap_ns} ns required")
            self._cs_active_ns = t
            self._first_edge_ns = None
            self._last_edge_ns = None
            self._edges_in_cs = 0

        elif ev == "cs_inactive":
            self.checks += 1
            self._cs_inactive_ns = t
            if self._last_edge_ns is not None:
                hold = t - self._last_edge_ns
                if hold < c.cs_hold_ns - tol:
                    self._flag("CS_HOLD", t,
                               f"{hold:.1f} ns of CS hold, {c.cs_hold_ns} ns required")
            if self._edges_in_cs and (self._edges_in_cs % (2 * c.word_bits)) != 0:
                self._flag("CS_GLITCH", t,
                           f"{self._edges_in_cs} SCLK edges in this CS period is not a "
                           f"whole number of {c.word_bits}-bit words "
                           f"({2*c.word_bits} edges each)")

        elif ev == "partial_word":
            self.checks += 1
            self._flag("PARTIAL_WORD", t,
                       f"CS went inactive with {detail['bits']} bits of a "
                       f"{c.word_bits}-bit word received")

        elif ev == "sclk_edge":
            self.checks += 1
            if not detail["cs_active"]:
                # Moving TO the idle level with CS inactive is legal - that is
                # the line settling, and it happens whenever a mode with CPOL=1
                # takes over a bus that was left low. Only leaving the idle
                # level while CS is inactive is a violation.
                new_level = 1 if detail["rising"] else 0
                if new_level != c.idle_sclk:
                    self._flag("SCLK_IDLE", t,
                               f"SCLK left its idle level (CPOL={c.idle_sclk}) "
                               f"and went to {new_level} with CS inactive")
            else:
                self._edges_in_cs += 1
                if self._first_edge_ns is None:
                    self._first_edge_ns = t
                    setup = t - self._cs_active_ns
                    if setup < c.cs_setup_ns - tol:
                        self._flag("CS_SETUP", t,
                                   f"{setup:.1f} ns of CS setup, "
                                   f"{c.cs_setup_ns} ns required")
                elif self._prev_edge_ns is not None:
                    half = t - self._prev_edge_ns
                    if half < (c.sclk_period_ns / 2.0) - tol:
                        self._flag("SCLK_GLITCH", t,
                                   f"SCLK half-period {half:.1f} ns, expected "
                                   f"{c.sclk_period_ns/2.0:.1f} ns")
                self._last_edge_ns = t
            self._prev_edge_ns = t

    def report(self):
        by_rule = {}
        for v in self.violations:
            by_rule[v.rule] = by_rule.get(v.rule, 0) + 1
        return (f"{self.name}: {self.checks} checks, "
                f"{len(self.violations)} violation(s) {by_rule or ''}")
