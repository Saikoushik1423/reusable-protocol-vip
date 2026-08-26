"""
Reference-model scoreboard.

The VIP cannot know what any particular DUT is supposed to return, so the model
is supplied by the user as a callable. The scoreboard owns the plumbing - pairing,
counting, reporting - and the user owns the protocol semantics. That split is
what lets the same scoreboard serve two completely different DUTs.
"""


class SpiScoreboard:
    def __init__(self, log, model=None, name="spi_sb"):
        """model(transfer) -> list of expected MISO words, or None to skip."""
        self.log, self.name = log, name
        self.model = model
        self.errors = []
        self.checks = 0
        self.transfers = 0

    def set_model(self, fn):
        self.model = fn

    def on_transfer(self, tr):
        self.transfers += 1
        if self.model is None:
            return
        exp = self.model(tr)
        if exp is None:
            return
        got = tr.miso_words
        for i, (e, g) in enumerate(zip(exp, got)):
            if e is None:                 # the model can decline any word
                continue
            self.checks += 1
            if e != g:
                msg = (f"word {i}: expected MISO 0x{e:0{(tr.word_bits+3)//4}x}, "
                       f"got 0x{g:0{(tr.word_bits+3)//4}x}  (mosi=0x{tr.mosi_words[i]:x})")
                self.errors.append(msg)
                self.log.error(f"{self.name}: {msg}")
        if len(exp) != len(got):
            msg = f"model expected {len(exp)} words, monitor saw {len(got)}"
            self.errors.append(msg)
            self.log.error(f"{self.name}: {msg}")

    def report(self):
        return (f"{self.name}: {self.transfers} transfer(s), {self.checks} word "
                f"comparison(s), {len(self.errors)} error(s)")
