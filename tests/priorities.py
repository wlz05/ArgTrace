# -*- coding: utf-8 -*-
# ArgTrace: What Must Agents Remember for Stable Argument Binding Across Tool Calls?

'Check changed-menu identification against an independent permutation oracle.'
from itertools import combinations, permutations, product
import json
import unittest
from control import evidence, priority
def oracle(rows, live):
    versions = set(live).union(*rows)
    ids = sorted({ids[0] for row in rows for ids in row.values() if len(ids) == 1})
    orders = list(permutations(sorted(versions)))
    possible = {}
    for bit, deleted in enumerate([None, *ids]):
        for order in orders:
            for row in rows:
                head = next(v for v in order if v in row)
                if any(q != deleted for q in row[head]):
                    break
            else:
                winner = next(v for v in order if v in live)
                possible[winner] = possible.get(winner, 0) | (1 << bit)
        if bit == 0 and not possible:
            return {}
    return possible
class PriorityTests(unittest.TestCase):
    def test_order_folding_preserves_deletions_and_exact_audit(self):
        a, b, target, q, r = [ch*64 for ch in 'abcde']
        pool = {}
        memory = evidence.new_operands(contrast=True)
        for versions, base, mask in [([b, a], q, 2), ([a, b], q, 1), ([b, a], r, 2)]:
            family = [target, '/price', 'x', 'int', versions]
            evidence.record_exclusions(pool, evidence.canonical_hash(family), family, base, mask)
            banks, stats = priority.fit(memory, pool, 1)
            stored = banks['priority']['priorities'][target][0][-1]
            model = json.loads(json.dumps(stored, sort_keys=True))
            if base == q:
                self.assertEqual(priority.decide(model, {b: 1, a: 2}), (None, 'ambiguous'))
        self.assertEqual((stats['folded_groups'], stats['retained_groups']), (1, 1))
        self.assertEqual(priority.decide(model, {a: 1, b: 2}), (a, 'transfer'))
        self.assertEqual(priority.decide(model, {b: 1, a: 2}), (a, 'exact'))
        self.assertFalse(priority.needs_outside(model, [a, b], a))
        rows, exact = priority.fold([dict(A=[], B=['q']), dict(B=['r'], A=[])])
        self.assertFalse(exact)
        self.assertEqual(rows, [dict(A=[], B=['q', 'r'])])
        bad, _ = priority.fold([dict(A=[], B=['q']), dict(B=[], A=['r'])])
        self.assertIsNone(priority.compile_menus(bad))
    def test_outside_evidence_can_be_necessary_even_with_a_shared_group(self):
        # A and D co-occur, but the first comparison permits B ahead of both.
        both = ['q', 'r']
        rows = [dict(A=[], B=[], D=both), dict(A=[], C=both), dict(C=[], B=both)]
        model = priority.compile_menus(rows)
        self.assertEqual(priority.decide(model, dict(A=1, D=2)), ('A', 'transfer'))
        self.assertTrue(priority.needs_outside(model, 'AD', 'A'))
        self.assertFalse(priority.needs_outside(model, 'AC', 'A'))
        self.assertEqual(set(oracle(rows[:2], 'AD')), {'A', 'D'})
    def test_width_three_single_exclusions_readable_by_an_unseen_pair(self):
        keys = list(product('AB', combinations('CDE', 2)))
        for ids in product('pq', repeat=len(keys)):
            prefix = [{u: [q], x: [], y: []} for (u, (x, y)), q in zip(keys, ids)]
            frozen = priority.freeze(priority.compile_menus(prefix))
            self.assertTrue(all(not row[1] for row in frozen['index'].values()))
            for (u, group), actual in zip(keys, ids):
                suffix = []
                for pair in (group, 'UV'):
                    for v in pair:
                        for base in 'pq':
                            suffix.append({w: [base] if w == v else [] for w in (*pair, 'T')})
                for trial in 'pq':
                    rows = prefix+suffix+[{u: [trial], 'U': [], 'V': []}]
                    self.assertTrue(all(len(row) == 3 and sum(map(bool, row.values())) == 1 for row in rows))
                    folded, _ = priority.fold(rows)
                    possible = priority.first(priority.compile_menus(folded), [u, 'T'])
                    self.assertEqual(set(possible), {u, 'T'} if trial == actual else {'T'})
                    updated = priority.freeze(priority.compile_menus(folded))
                    chosen, _ = priority.decide(updated, {u: 1, 'T': 2})
                    self.assertEqual(chosen, None if trial == actual else 'T')
    def test_projected_correction_matches_refitting_after_each_deletion(self):
        for readings in product([(1, 1), (1, -1), (.5, .2), (0, 0)], repeat=4):
            for semantic in [-.7, 0, .3]:
                def refit(drop):
                    kept = [pair for i, pair in enumerate(readings) if i != drop]
                    return (2*semantic+.8*sum(x for _, x in kept))/(2+.8*sum(w for w, _ in kept))
                scores = [refit(i) for i in range(-1, len(readings))]
                expected = min(max(scores), max(semantic, min(scores)))
                delta = priority.correction(semantic, readings, .8, 2)
                self.assertAlmostEqual(semantic+delta, expected)
        self.assertEqual(priority.correction(.1, [(1, 1)], .8, 1), 0)
        self.assertEqual(priority.correction(.1, [(1, 1), (1, -1)], .8, 1), 0)
        self.assertLess(priority.correction(.1, [(1, -1), (1, -1)], .8, 1), 0)
        self.assertGreater(priority.correction(.1, [(1, 1)]*4, .8, 1),
                           priority.correction(.1, [(1, 1)]*2, .8, 1))
    def test_all_pairs_of_small_menus_against_enumeration(self):
        menus = [menu for size in (2, 3) for menu in combinations('ABC', size)]
        rows = [dict(zip(menu, flags)) for menu in menus
                for flags in product(([], ['q'], ['r'], ['q', 'r']), repeat=len(menu))]
        checked = 0
        for i, left in enumerate(rows):
            for right in rows[i:]:
                model = priority.compile_menus([left, right])
                for live in menus:
                    self.assertEqual(priority.first(model, live), oracle([left, right], live),
                                     (left, right, live))
                    checked += 1
        self.assertEqual(checked, 25312)
    def test_frozen_decisions_and_outside_groups_match_enumeration(self):
        menus = [menu for size in (2, 3) for menu in combinations('ABC', size)]
        rows = [dict(zip(menu, flags)) for menu in menus
                for flags in product(([], ['q'], ['r'], ['q', 'r']), repeat=len(menu))]
        for i, left in enumerate(rows):
            for right in rows[i:]:
                history = [left, right]
                model = priority.compile_menus(history)
                frozen = priority.freeze(model)
                for live in menus:
                    values = {v: ord(v) for v in live}
                    expected = oracle(history, live)
                    winner, _ = priority.decide(frozen, values)
                    self.assertEqual(winner, next(iter(expected)) if len(expected) == 1 else None)
                    if winner is not None:
                        local = [row for row in history if winner in row]
                        self.assertEqual(priority.needs_outside(frozen, live, winner), len(oracle(local, live)) > 1)
    def test_frozen_read_keeps_ties_unseen_versions_and_order_audits_separate(self):
        model = priority.compile_menus([dict(A=[], B=['q', 'r']), dict(B=[], C=['q', 'r'])])
        model['exact_orders'] = [evidence.canonical_hash(['A', 'B'])]
        frozen = priority.freeze(model)
        self.assertNotIn('menus', frozen)
        for live in ('AB', 'BA', 'AC', 'ABC', 'CA', 'BC', 'AD', 'ACD'):
            values = {v: ord(v) for v in live}
            self.assertEqual(priority.decide(frozen, values), priority.decide(model, values))
        self.assertEqual(priority.decide(frozen, dict(A=5, C=5)), (None, 'tied'))
    def test_each_singleton_identity_is_readable_by_an_unseen_pair(self):
        pairs = list(product('AB', 'CD'))
        signatures = set()
        for ids in product('pqr', repeat=len(pairs)):
            prefix = [{left: [], right: [base]} for (left, right), base in zip(pairs, ids)]
            answers = []
            for left, right in pairs:
                for question in 'pqr':
                    suffix = [{right: [], 'T': ['p', 'q']}, {left: [], 'U': [question]},
                              {'U': [], 'T': ['p', 'q']}]
                    model = priority.compile_menus(prefix+suffix)
                    answers.append(len(priority.first(model, [left, 'T'])) == 1)
            signatures.add(tuple(answers))
        self.assertEqual(len(signatures), 3**len(pairs))
    def test_same_edges_and_frequencies_different_deletion_witnesses(self):
        def diamond(ids):
            return [dict(zip(pair, [[], [base]])) for pair, base in zip(('AB', 'BC', 'AD', 'DC'), ids)]
        fragile, stable = diamond('pqpq'), diamond('ppqq')
        for left, right in zip(fragile, stable):
            self.assertEqual({v: len(s) for v, s in left.items()}, {v: len(s) for v, s in right.items()})
        self.assertEqual(priority.first(priority.compile_menus(fragile), 'AC'), {'A': 7, 'C': 6})
        self.assertEqual(priority.first(priority.compile_menus(stable), 'AC'), {'A': 7})
    def test_an_ambiguous_match_is_a_disjunction(self):
        rows = [dict(A=[], B=[], C=['q', 'r'])]
        model = priority.compile_menus(rows)
        self.assertEqual(priority.first(model, 'AC'), {'A': 1, 'C': 1})
        self.assertEqual(priority.first(model, 'ABC'), {'A': 1, 'B': 1})
        self.assertEqual(priority.first(model, 'ABCD'), {'A': 1, 'B': 1, 'D': 1})
    def test_no_direct_comparison_and_no_unique_observation(self):
        observations = [('ABC', 'AB'), ('BCD', 'CD'), ('BCDE', 'BC')]
        rows = [{v: [] if v in matches else ['q', 'r'] for v in menu}
                for menu, matches in observations]
        for row in rows:
            self.assertEqual(sum(not ids for ids in row.values()), 2)
            self.assertFalse({'A', 'D'} <= row.keys())
        self.assertEqual(oracle(rows, 'AD'), {'A': 1})
        model = priority.compile_menus(rows)
        self.assertEqual(priority.first(model, 'AD'), {'A': 1})
        self.assertEqual(priority.decide(model, dict(A=1, D=2)), ('A', 'unpaired'))
        self.assertEqual(priority.decide(model, dict(A=1, B=2)), ('A', 'transfer'))
        self.assertEqual(priority.decide(model, dict(A=1, D=1)), (None, 'tied'))
        self.assertEqual(priority.decide(model, dict(A=1, D=2, F=3)), (None, 'ambiguous'))
        for i in range(len(rows)):
            model = priority.compile_menus(rows[:i]+rows[i+1:])
            self.assertEqual(priority.first(model, 'AD'), {'A': 1, 'D': 1})
    def test_a_cycle_is_rejected_even_if_one_deletion_could_repair_it(self):
        rows = [dict(A=[], B=['q']), dict(B=[], C=['q']), dict(C=[], A=['r'])]
        self.assertIsNone(priority.compile_menus(rows))
    def test_fixed_menu_agrees_with_stable_and_budget_keeps_complete_scopes(self):
        target, a, b, c, q, r = [ch*64 for ch in 'abcdef']
        memory, pool = evidence.new_operands(contrast=True), {}
        for versions in ([a, b], [b, c]):
            family = [target, '/value', 'x', 'int', versions]
            key = evidence.canonical_hash(family)
            for base in (q, q, r):
                evidence.record_exclusions(pool, key, family, base, 1)
                row = pool[key]
                model = priority.compile_menus([dict(zip(versions, row['excluded']))])
                winners = priority.first(model, versions)
                actual = next(iter(winners)) if len(winners) == 1 else None
                self.assertEqual(actual, evidence.identify_sources(row)[0]['stable'])
        banks, support = priority.fit(memory, pool, 1)
        self.assertEqual(banks['priority']['priorities'], {})
        self.assertEqual(support['over_capacity'], 2)
        banks, _ = priority.fit(memory, pool, 2)
        model = banks['priority']['priorities'][target][0][-1]
        self.assertEqual(priority.first(model, [c, a]), {a: 1})
        self.assertEqual(priority.decide(model, {a: 1, b: 2}), (a, 'exact'))
        self.assertEqual(priority.decide(model, {b: 2, a: 1}), (a, 'transfer'))

# Author: Weiliang Zhu; Other main author: Yaming Lv
# Email: wlzchina05@gmail.com
