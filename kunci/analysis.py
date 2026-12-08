"""Hitung penutupan, seluruh kunci kandidat, dan saksi pelanggaran."""

from itertools import combinations

from .model import Dependency, Schema


class Analyzer:
    def __init__(self, schema: Schema):
        self.schema = schema
        self.bits = {name: 1 << index for index, name in enumerate(schema.attributes)}
        self.full = (1 << len(schema.attributes)) - 1
        self.rules = tuple(
            (dep, self.mask(dep.left), self.bits[dep.right]) for dep in schema.dependencies
        )
        self._closed = {}

    def mask(self, names):
        return sum(self.bits[name] for name in names)

    def names(self, mask):
        return [name for name, bit in self.bits.items() if mask & bit]

    def _changes(self, closed):
        while True:
            previous = closed
            for dep, left, right in self.rules:
                if (closed & left) == left and not (closed & right):
                    closed |= right
                    yield dep, closed
            if previous == closed:
                return

    def closure_mask(self, seed):
        if seed not in self._closed:
            closed = seed
            for _, expanded in self._changes(seed):
                closed = expanded
            self._closed[seed] = closed
        return self._closed[seed]

    def trace(self, seed):
        initial = self.mask(seed)
        steps = []
        closed = initial
        for dep, closed in self._changes(initial):
            steps.append({
                "rule": dep.as_text(),
                "added": dep.right,
                "attributes": self.names(closed),
            })
        self._closed[initial] = closed
        return {
            "seed": self.names(initial),
            "attributes": self.names(closed),
            "superkey": closed == self.full,
            "steps": steps,
        }

    def key_masks(self):
        produced = 0
        for _, _, right in self.rules:
            produced |= right
        mandatory = self.full & ~produced
        optional = [bit for bit in self.bits.values() if not (mandatory & bit)]
        minimal = []
        # Ukuran meningkat, sehingga subset kunci yang sudah ditemukan cukup
        # untuk menolak superset. Atribut wajib tidak muncul sebagai hasil FD.
        for size in range(len(optional) + 1):
            for extra in combinations(optional, size):
                mask = mandatory | sum(extra)
                if any((mask & key) == key for key in minimal):
                    continue
                if self.closure_mask(mask) == self.full:
                    minimal.append(mask)
        return minimal

    def _witness(self, dep: Dependency, closed, prime):
        return {
            "left": list(dep.left),
            "right": dep.right,
            "closure": self.names(closed),
            "missing": self.names(self.full & ~closed),
            "violates_3nf": not bool(prime & self.bits[dep.right]),
        }

    def analyze(self):
        keys = self.key_masks()
        prime = 0
        for key in keys:
            prime |= key
        witnesses = []
        for dep, left, _ in self.rules:
            closed = self.closure_mask(left)
            if closed != self.full:
                witnesses.append(self._witness(dep, closed, prime))
        return {
            "schema": self.schema.editor_data(),
            "keys": [self.names(key) for key in keys],
            "prime": self.names(prime),
            "is_3nf": all(not witness["violates_3nf"] for witness in witnesses),
            "is_bcnf": not witnesses,
            "witnesses": witnesses,
        }
