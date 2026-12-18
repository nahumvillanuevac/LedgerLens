import itertools
import json
import math
import random
import subprocess
import sys
import unittest
from pathlib import Path
from ledger import reconcile


def amount(n):
    return "%d.%02d" % divmod(n, 100)


def packet(target, prices):
    return json.dumps(dict(currency="MXN", deposit=amount(target),
                           invoices={str(i): amount(v) for i, v in enumerate(prices)})).encode()


class Checks(unittest.TestCase):
    def compare(self, target, prices):
        # Independent exhaustive oracle, no bit masks or grouping.
        matches, totals = [], set()
        for size in range(1, len(prices) + 1):
            for indices in itertools.combinations(range(len(prices)), size):
                total = sum(prices[i] for i in indices)
                totals.add(total)
                if total == target:
                    matches.append(set(map(str, indices)))
        out = reconcile(packet(target, prices))
        self.assertEqual(out['matches'], len(matches))
        if not matches:
            self.assertEqual(out['status'], 'unmatched')
            for field, options in [('nearest_lower', [v for v in totals if v < target]),
                                   ('nearest_higher', [v for v in totals if v > target])]:
                expected = min(options, key=lambda v: abs(v - target)) if options else None
                self.assertEqual(out[field], amount(expected) if expected else None)
            return
        self.assertEqual(out['status'], 'unique' if len(matches) == 1 else 'ambiguous')
        common, possible = set.intersection(*matches), set.union(*matches)
        self.assertEqual(out['required'], sorted(common))
        self.assertEqual(out['possible_only'], sorted(possible - common))
        self.assertEqual(out['excluded'], sorted(set(map(str, range(len(prices)))) - possible))
        self.assertEqual(len(set(map(tuple, out['examples']))), min(2, len(matches)))
        for ex in out['examples']:
            self.assertIn(set(ex), matches)
            self.assertEqual(len(ex), len(set(ex)))

    def test_exhaustive_small_ledgers(self):
        for size in range(1, 5):
            for prices in itertools.product(range(1, 5), repeat=size):
                for target in range(1, sum(prices) + 2):
                    self.compare(target, prices)

    def test_seeded_ledgers(self):
        rng = random.Random(20261218)
        for _ in range(500):
            prices = rng.choices(range(1, 16), k=rng.randint(1, 11))
            self.compare(rng.randint(1, sum(prices) + 4), prices)

    def test_decimal_exactness_and_no_reuse(self):
        self.compare(30, [10, 20])
        self.compare(20, [10])
        self.compare(1, [2, 3])
        self.compare(99999999999999, [99999999999998, 1])

    def test_over_half_a_billion_matches(self):
        out = reconcile(packet(16, [1] * 32))
        self.assertEqual(out['matches'], math.comb(32, 16))
        self.assertEqual(out['required'], [])
        self.assertEqual(len(out['possible_only']), 32)

    def test_all_distinct_subset_sums(self):
        prices = [2**i for i in range(32)]
        out = reconcile(packet(sum(prices) - 1, prices))
        self.assertEqual(out['excluded'], ['0'])
        self.assertEqual(out['matches'], 1)

    def test_order_independence(self):
        a = json.loads(packet(7, [1, 2, 5, 6, 8]))
        before = reconcile(json.dumps(a).encode())
        a['invoices'] = dict(reversed(a['invoices'].items()))
        self.assertEqual(before, reconcile(json.dumps(a).encode()))

    def test_reject_malformed(self):
        valid = packet(10, [1])
        for v in [None, True, 1, 0.1, [], {}, '0.00', '01.20', ' 1.20', '1.00\n',
                  '1e2', '-0.10', '１.00', '1.999', '1000000000000.00', 'NaN']:
            with self.assertRaises(ValueError):
                reconcile(valid.replace(b'"0.10"', json.dumps(v).encode()))
        for bad in [b'\xff', b'{}', b'[]', b'[' * 5000, b' ' * 32769, packet(1, []),
                    packet(1, [1] * 33), valid.replace(b'MXN', b'BTC'),
                    valid.replace(b'"0":', b'"0":"1.00","0":'),
                    valid.replace(b'"0":', b'"bad id":'), valid + b'{}',
                    valid.replace(b'"MXN"', b'"MXN", "fee":0')]:
            with self.assertRaises(ValueError):
                reconcile(bad)

    def test_error_protocol(self):
        p = subprocess.run([sys.executable, str(Path(__file__).with_name('ledger.py'))],
                           input=b'not JSON', capture_output=True)
        self.assertEqual(p.returncode, 2)
        self.assertFalse(p.stdout)
        self.assertIn('error', json.loads(p.stderr))
