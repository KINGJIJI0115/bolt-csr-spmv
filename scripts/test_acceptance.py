import copy
import json
import pathlib
import unittest
from acceptance import evaluate, status


class AcceptanceTests(unittest.TestCase):
    def run_case(self, baseline='old', chosen='tail', old=1., tail_pgo=1., tail_old=1.):
        def m(lo):
            return {'gain_pct': 3., 'ci95': [lo, 5.]}
        frozen = {'matrix': {'baseline_policy': baseline, 'new_policy': chosen}}
        results = {'matrix': {'validation': {
            'old': {'pgo': m(old)}, 'tail': {'pgo': m(tail_pgo), 'old': m(tail_old)}}}}
        untouched = copy.deepcopy(frozen)
        evaluated = evaluate(results, frozen)
        self.assertEqual(frozen, untouched)
        self.assertEqual(evaluated['matrix']['new_policy'], chosen)
        return status(evaluated)

    def test_pgo_has_no_optimization_claim(self):
        self.assertEqual(self.run_case('pgo', 'pgo', old=-5.)['status'], 'validated')

    def test_retained_old_positive(self):
        self.assertEqual(self.run_case(chosen='old')['status'], 'validated')

    def test_retained_old_crossing_zero(self):
        self.assertEqual(self.run_case(chosen='old', old=-.1)['baseline_needs_review'], ['matrix'])

    def test_zero_is_not_positive(self):
        self.assertEqual(self.run_case(chosen='old', old=0.)['status'], 'needs_review')

    def test_tail_both_positive(self):
        self.assertEqual(self.run_case()['status'], 'validated')

    def test_tail_incremental_failure(self):
        self.assertEqual(self.run_case(tail_old=-.1)['incremental_needs_review'], ['matrix'])

    def test_tail_absolute_failure(self):
        self.assertEqual(self.run_case(tail_pgo=-.1)['incremental_needs_review'], ['matrix'])

    def test_tail_baseline_pgo(self):
        self.assertEqual(self.run_case(baseline='pgo', tail_pgo=-.1)['status'], 'needs_review')

    def test_invalid_metric_rejected(self):
        with self.assertRaises(ValueError):
            self.run_case(tail_pgo=float('nan'))

    def test_missing_data_rejected(self):
        with self.assertRaises(KeyError):
            evaluate({}, {'m': {'baseline_policy': 'old', 'new_policy': 'old'}})

    def test_invalid_choice_rejected(self):
        with self.assertRaises(ValueError):
            self.run_case('pgo', 'old')


if __name__ == '__main__':
    unittest.main()
