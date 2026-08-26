"""
Sequence library.

`SpiSequence` is the extension point: users subclass it and get the driver, the
config and the agent handed to them. The shipped sequences are examples, not the
menu.
"""

import random


class SpiSequence:
    """Base class. Override `body`."""

    name = "spi_seq"

    def __init__(self, **kw):
        self.kw = kw
        self.rx = []

    async def body(self, agent):
        raise NotImplementedError

    async def start(self, agent):
        agent.log.info(f"  sequence {self.name} starting on {agent.name}")
        await self.body(agent)
        return self.rx


class SingleWordSeq(SpiSequence):
    name = "single_word"

    async def body(self, agent):
        self.rx.append(await agent.transfer([self.kw["word"]]))


class BurstSeq(SpiSequence):
    name = "burst"

    async def body(self, agent):
        self.rx.append(await agent.transfer(list(self.kw["words"])))


class RandomSeq(SpiSequence):
    name = "random"

    async def body(self, agent):
        rng = random.Random(self.kw.get("seed", 1))
        for _ in range(self.kw.get("n_transfers", 8)):
            n = rng.randint(1, self.kw.get("max_words", 4))
            words = [rng.getrandbits(agent.cfg.word_bits) for _ in range(n)]
            self.rx.append(await agent.transfer(words))


class WalkingOnesSeq(SpiSequence):
    """One bit set at a time - the classic way to catch a stuck or swapped bit."""
    name = "walking_ones"

    async def body(self, agent):
        for i in range(agent.cfg.word_bits):
            self.rx.append(await agent.transfer([1 << i]))
