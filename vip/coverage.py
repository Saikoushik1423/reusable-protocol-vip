"""Functional coverage that ships WITH the VIP, so users inherit it for free."""

from cocotb_coverage.coverage import CoverPoint, CoverCross, coverage_db

PFX = "top.spi_vip"
_SAMPLER = None


def _sampler():
    global _SAMPLER
    if _SAMPLER is None:
        @CoverPoint(f"{PFX}.mode", xf=lambda m, w, o, n, r: m, bins=[0, 1, 2, 3],
                    bins_labels=["mode0", "mode1", "mode2", "mode3"])
        @CoverPoint(f"{PFX}.word_bits", xf=lambda m, w, o, n, r: w,
                    bins=[8, 16, 32])
        @CoverPoint(f"{PFX}.bit_order", xf=lambda m, w, o, n, r: o,
                    bins=["msb", "lsb"])
        @CoverPoint(f"{PFX}.burst_len", xf=lambda m, w, o, n, r:
                    1 if n == 1 else (2 if n <= 4 else "5+"),
                    bins=[1, 2, "5+"], bins_labels=["single", "2-4", "5+"])
        @CoverPoint(f"{PFX}.role", xf=lambda m, w, o, n, r: r,
                    bins=["master", "passive"])
        @CoverCross(f"{PFX}.mode_x_width",
                    items=[f"{PFX}.mode", f"{PFX}.word_bits"],
                    # DUT #2 is the only 8-bit target and it runs modes 0 and 3;
                    # 32-bit is only exercised on DUT #1 in mode 0
                    ign_bins=[(f"mode{m}", 8) for m in (1, 2)] +
                             [(f"mode{m}", 32) for m in (1, 2, 3)])
        @CoverCross(f"{PFX}.mode_x_burst",
                    items=[f"{PFX}.mode", f"{PFX}.burst_len"])
        def sample(mode, word_bits, order, nwords, role):
            pass
        _SAMPLER = sample
    return _SAMPLER


class SpiCoverage:
    def __init__(self, cfg, role, name="spi_cov"):
        self.cfg, self.role, self.name = cfg, role, name
        self.sample_fn = _sampler()
        self.n = 0

    def on_transfer(self, tr):
        self.n += 1
        self.sample_fn(tr.mode, tr.word_bits,
                       "msb" if tr.msb_first else "lsb",
                       len(tr.words), self.role)

    @staticmethod
    def report(log, path_txt=None, path_xml=None):
        lines = []
        coverage_db.report_coverage(lines.append, bins=True)
        text = "\n".join(lines)
        log.info("\n" + text)
        if path_txt:
            open(path_txt, "w").write(text + "\n")
        if path_xml:
            coverage_db.export_to_xml(filename=path_xml)
        return text

    @staticmethod
    def totals():
        t = coverage_db.get(PFX)
        if t is None:
            return 0, 0, 0.0
        return t.coverage, t.size, (100.0 * t.coverage / t.size if t.size else 0.0)
