"""Validate frozen choices without choosing again on the validation samples."""
import copy
import math
import argparse
import json
import pathlib


def metric(results, name, candidate, baseline):
    value = copy.deepcopy(results[name]['validation'][candidate][baseline])
    lo, hi = value['ci95']
    if not all(math.isfinite(x) for x in (value['gain_pct'], lo, hi)) or lo > hi:
        raise ValueError('Invalid validation metric: ' + name)
    return value


def evaluate(results, frozen):
    decisions = copy.deepcopy(frozen)
    for name, decision in decisions.items():
        chosen, baseline = decision['new_policy'], decision['baseline_policy']
        if baseline not in ('pgo', 'old') or chosen not in (baseline, 'tail'):
            raise ValueError('Invalid frozen choice: ' + name)
        decision['baseline_needs_review'] = False
        decision['incremental_needs_review'] = False
        decision['review_reasons'] = []
        decision['incremental_validation'] = (
            metric(results, name, chosen, baseline) if chosen != baseline else
            {'gain_pct': 0., 'ci95': [0., 0.], 'identical_binary': True})
        decision['validation_vs_pgo'] = (
            metric(results, name, chosen, 'pgo') if chosen != 'pgo' else
            {'gain_pct': 0., 'ci95': [0., 0.], 'identical_binary': True})
        if chosen == 'old' and decision['validation_vs_pgo']['ci95'][0] <= 0:
            decision['baseline_needs_review'] = True
            decision['review_reasons'].append('retained_old_vs_pgo_ci_lower_not_positive')
        if chosen == 'tail':
            if decision['validation_vs_pgo']['ci95'][0] <= 0:
                decision['review_reasons'].append('tail_vs_pgo_ci_lower_not_positive')
            if decision['incremental_validation']['ci95'][0] <= 0:
                decision['review_reasons'].append('tail_vs_frozen_baseline_ci_lower_not_positive')
            decision['incremental_needs_review'] = bool(decision['review_reasons'])
        decision['needs_review'] = (decision['baseline_needs_review'] or
                                    decision['incremental_needs_review'])
    return decisions


def status(decisions):
    bad = [n for n, d in decisions.items() if d['needs_review']]
    return {
        'status': 'needs_review' if bad else 'validated',
        'validation_scope': 'all_selected_optimizations',
        'needs_review': bad,
        'baseline_needs_review': [n for n, d in decisions.items() if d['baseline_needs_review']],
        'incremental_needs_review': [n for n, d in decisions.items() if d['incremental_needs_review']],
        'selected_tail': [n for n, d in decisions.items() if d['new_policy'] == 'tail'],
        'baseline_only': [n for n, d in decisions.items() if d['new_policy'] == 'pgo'],
        'frozen_choices_preserved': True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', required=True)
    parser.add_argument('--decisions', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    destination = pathlib.Path(args.out)
    destination.mkdir(parents=True, exist_ok=False)
    evaluated = evaluate(json.loads(pathlib.Path(args.results).read_text()),
                         json.loads(pathlib.Path(args.decisions).read_text()))
    summary = status(evaluated)
    (destination/'evaluation.json').write_text(json.dumps(evaluated, indent=2))
    (destination/'status.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))
    return 1 if summary['needs_review'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
