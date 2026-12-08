from itertools import combinations
import random
import unittest

from kunci.analysis import Analyzer
from kunci.model import InputError, parse_schema, parse_seed
from tests.support import EXAMPLE


def reference(attributes, dependencies):
    """Rujukan independen dengan penutupan set dan semua subset."""
    names = frozenset(attributes)
    implied = {}
    minimal = []
    for size in range(len(attributes) + 1):
        for subset in combinations(attributes, size):
            seed = frozenset(subset)
            covered = seed
            while True:
                new = covered | {right for left, right in dependencies if left <= covered}
                if new == covered:
                    break
                covered = new
            implied[seed] = covered
            if covered == names and not any(frozenset(key) <= seed for key in minimal):
                minimal.append(subset)
    prime = frozenset(name for key in minimal for name in key)
    bcnf = all(covered == seed for seed, covered in implied.items() if covered != names)
    nf3 = all((covered - seed) <= prime for seed, covered in implied.items() if covered != names)
    return minimal, prime, nf3, bcnf


class AnalysisTest(unittest.TestCase):
    def test_demo_has_two_candidate_keys_and_3nf_without_bcnf(self):
        schema = parse_schema(EXAMPLE["attributes"], EXAMPLE["dependencies"])
        actual = Analyzer(schema).analyze()
        self.assertEqual(actual["keys"], [["MODUL", "SISWA"], ["SISWA", "TUTOR"]])
        self.assertEqual(actual["prime"], ["MODUL", "SISWA", "TUTOR"])
        self.assertTrue(actual["is_3nf"])
        self.assertFalse(actual["is_bcnf"])
        self.assertEqual(actual["witnesses"], [{
            "left": ["TUTOR"], "right": "MODUL", "closure": ["MODUL", "TUTOR"],
            "missing": ["SISWA"], "violates_3nf": False,
        }])

    def test_nonprime_violation_has_a_witness(self):
        actual = Analyzer(parse_schema("ID,NAMA,PRODI", "ID -> NAMA\nNAMA -> PRODI")).analyze()
        self.assertFalse(actual["is_3nf"])
        self.assertFalse(actual["is_bcnf"])
        self.assertTrue(actual["witnesses"][0]["violates_3nf"])
        self.assertEqual(actual["keys"], [["ID"]])

    def test_empty_determinant_and_relation_with_no_rules(self):
        empty_key = Analyzer(parse_schema("A,B", "∅ -> B\nB -> A"))
        actual = empty_key.analyze()
        self.assertEqual(actual["keys"], [[]])
        self.assertEqual(actual["prime"], [])
        self.assertTrue(actual["is_bcnf"])
        self.assertEqual([step["added"] for step in empty_key.trace(())["steps"]], ["B", "A"])
        no_rules = Analyzer(parse_schema("B A", "A -> A")).analyze()
        self.assertEqual(no_rules["keys"], [["A", "B"]])
        self.assertTrue(no_rules["is_3nf"])
        self.assertTrue(no_rules["is_bcnf"])

    def test_reordering_and_duplicate_rules_does_not_change_output(self):
        first = parse_schema("C, A, B", "c -> a\nA -> B, C\nC -> C")
        second = parse_schema("a b c", "A→C\nc→a\nA→b\nc→a")
        self.assertEqual(first, second)
        self.assertEqual(Analyzer(first).analyze(), Analyzer(second).analyze())
        self.assertEqual(Analyzer(first).trace(("C",)), Analyzer(second).trace(("C",)))
        self.assertEqual(parse_schema(**first.editor_data()), first)

    def test_trace_revisits_an_earlier_rule_when_a_new_attribute_appears(self):
        model = parse_schema("A,B,Z", "A -> B\nZ -> A\nB -> Z")
        trace = Analyzer(model).trace(parse_seed(" z ", model))
        self.assertTrue(trace["superkey"])
        self.assertEqual([step["rule"] for step in trace["steps"]], ["Z → A", "A → B"])
        self.assertEqual(trace["attributes"], ["A", "B", "Z"])

    def test_edges_and_limits_are_validated(self):
        invalid = [
            ("A,a", "", "attributes", "rangkap"),
            ("1A", "", "attributes", "huruf ASCII"),
            ("A, B,", "", "attributes", "nama kosong"),
            ("A,B", "A -> B\nB -> Q", "dependencies", "Baris 2"),
            ("A,B", " -> B", "dependencies", "masih kosong"),
            ("A,B", "B -> ∅", "dependencies", "karakter"),
            ("A,B", "A -> B\n" * 81, "dependencies", "paling banyak 80"),
            (",".join("A" + str(i) for i in range(13)), "", "attributes", "paling banyak 12"),
        ]
        for names, rules, field, message in invalid:
            with self.subTest(input=names, message=message):
                with self.assertRaisesRegex(InputError, message) as error:
                    parse_schema(names, rules)
                self.assertEqual(error.exception.field, field)
        with self.assertRaisesRegex(InputError, "tidak ditemukan"):
            parse_seed("Z", parse_schema("A,B", ""))

    def test_canonical_storage_round_trip_at_rule_limit(self):
        choices = [
            list(group)
            for count in range(1, 8)
            for group in combinations("ABCDEFG", count)
        ][:80]
        multi = "\n".join(",".join(lhs) + " -> H,I" for lhs in choices)
        schema = parse_schema("A B C D E F G H I", multi)
        self.assertEqual(len(schema.dependencies), 160)
        self.assertEqual(parse_schema(**schema.editor_data()), schema)

    def test_all_candidate_keys_match_exhaustive_reference_on_72_cases(self):
        generator = random.Random(4029)
        for case in range(72):
            names = tuple("ABCDEF"[:generator.randrange(1, 7)])
            rules = []
            for _ in range(generator.randrange(12)):
                left = frozenset(name for name in names if generator.random() < 0.32)
                rules.append((left, generator.choice(names)))
            text = "\n".join((",".join(sorted(left)) or "∅") + " -> " + right for left, right in rules)
            actual = Analyzer(parse_schema(",".join(names), text)).analyze()
            keys, prime, nf3, bcnf = reference(names, rules)
            with self.subTest(case=case):
                self.assertEqual(actual["keys"], [list(key) for key in keys])
                self.assertEqual(actual["prime"], sorted(prime))
                self.assertEqual(actual["is_3nf"], nf3)
                self.assertEqual(actual["is_bcnf"], bcnf)

    def test_twelve_attributes_with_multiple_candidate_keys(self):
        names = "ABCDEFGHIJKL"
        rules = []
        for group in ("ABCDEF", "GHIJKL"):
            rules.extend(f"{left} -> {right}" for left, right in zip(group, group[1:] + group[:1]))
        actual = Analyzer(parse_schema(",".join(names), "\n".join(rules))).analyze()
        self.assertEqual(actual["keys"], [[a, b] for a in "ABCDEF" for b in "GHIJKL"])
