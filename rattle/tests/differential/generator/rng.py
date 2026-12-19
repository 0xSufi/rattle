# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""A small random number generator of our own, so that a seed gives one program under every Python."""

M64 = (1 << 64) - 1


class Rng:
    """SplitMix64. A fork takes one number from its parent, whatever the fork then draws."""

    def __init__(self, seed):
        self.state = seed & M64

    def next(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & M64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        return z ^ (z >> 31)

    def below(self, bound):
        if bound <= 1:
            self.next()
            return 0
        if bound > M64:
            return ((self.next() << 64) | self.next()) % bound
        return self.next() % bound

    def between(self, low, high):
        return low + self.below(high - low + 1)

    def chance(self, percent):
        return self.below(100) < percent

    def pick(self, items):
        return items[self.below(len(items))]

    def weighted(self, pairs):
        """Picks the first part of one of the pairs, each of which ends with its weight."""
        total = sum(pair[-1] for pair in pairs)
        at = self.below(total)
        for pair in pairs:
            at -= pair[-1]
            if at < 0:
                return pair[0]
        raise AssertionError("no weights")

    def fork(self):
        return Rng(self.next() ^ 0x5851F42D4C957F2D)

    def shuffled(self, items):
        items = list(items)
        for at in range(len(items) - 1, 0, -1):
            other = self.below(at + 1)
            items[at], items[other] = items[other], items[at]
        return items

    def sample(self, items, count):
        return self.shuffled(items)[:count]


def forked(method):
    """Runs a method of a generator on a fork, so that what it draws doesn't shift what its caller draws next.

    Turning a feature off then changes only the part of the program that used it.
    """

    def wrapper(self, *arguments, **named):
        saved = self.r
        self.r = saved.fork()
        try:
            return method(self, *arguments, **named)
        finally:
            self.r = saved

    wrapper.__name__ = method.__name__
    wrapper.__doc__ = method.__doc__
    return wrapper
