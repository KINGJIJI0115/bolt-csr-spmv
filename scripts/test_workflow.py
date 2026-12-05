import copy
import json
import pathlib
import struct
import tempfile
import unittest
from unittest.mock import patch

from calibration import choose, structural_screen, sha
from run import resolve_selection


class WorkflowTests(unittest.TestCase):
    def stages(self):
        def metric(gain, lower):
            return {'gain_pct': gain, 'ci95': [lower, gain + 1]}
        one = {'old': {'pgo': metric(3, 2)},
               'tail': {'pgo': metric(5, 4), 'old': metric(2, 1)}}
        return {'a': copy.deepcopy(one), 'b': copy.deepcopy(one)}

    def test_structural_gate_overrides_fast_candidate(self):
        self.assertEqual(choose(self.stages(), False)['new_policy'], 'pgo')

    def test_both_batches_required(self):
        stages = self.stages()
        stages['b']['old']['pgo']['ci95'][0] = 1.
        stages['b']['tail']['pgo']['ci95'][0] = 1.
        self.assertEqual(choose(stages, True)['new_policy'], 'pgo')

    def test_tail_increment_required(self):
        stages = self.stages()
        stages['b']['tail']['old']['ci95'][0] = .5
        self.assertEqual(choose(stages, True)['new_policy'], 'old')

    def test_strong_tail_selected(self):
        self.assertEqual(choose(self.stages(), True)['new_policy'], 'tail')

    def test_third_batch_does_not_reselect(self):
        stages = self.stages()
        before = choose(stages, True)
        stages['validation'] = {'tail': {'pgo': {'gain_pct': -50, 'ci95': [-60, -40]}}}
        self.assertEqual(choose(stages, True), before)

    def test_structural_boundaries(self):
        with tempfile.TemporaryDirectory() as name:
            path = pathlib.Path(name) / 'matrix.csr'
            def write(cols, length):
                path.write_bytes(struct.pack('<4Q', 0x3152434454455354, 10, cols, length * 10) +
                                 struct.pack('<11Q', *(i * length for i in range(11))))
            write(32768, 24)
            self.assertTrue(structural_screen(path)['eligible'])
            write(32769, 24)
            self.assertFalse(structural_screen(path)['eligible'])
            write(100, 23)
            self.assertFalse(structural_screen(path)['eligible'])
            path.write_bytes(b'bad')
            with self.assertRaises(ValueError):
                structural_screen(path)

    def test_selection_binding_and_review(self):
        with tempfile.TemporaryDirectory() as name:
            root = pathlib.Path(name)
            matrix = root / 'm.csr'; matrix.write_bytes(b'matrix')
            binary = root / 'chosen'; binary.write_bytes(b'program')
            path = root / 'selection.json'
            selection = {'status': 'validated', 'cpu': 2, 'cpu_fingerprint': 'same',
                         'matrices': {'m': {'matrix_sha256': sha(matrix), 'binary': 'chosen',
                                            'binary_sha256': sha(binary)}}}
            with patch('run.cpu_fingerprint', return_value='same'):
                path.write_text(json.dumps(selection))
                self.assertEqual(resolve_selection(path, matrix, 2), binary)
                with self.assertRaises(ValueError):
                    resolve_selection(path, matrix, 3)
                selection['status'] = 'needs_review'
                path.write_text(json.dumps(selection))
                with self.assertRaises(ValueError):
                    resolve_selection(path, matrix, 2)
                selection['status'] = 'validated'
                path.write_text(json.dumps(selection))
                matrix.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    resolve_selection(path, matrix, 2)
                matrix.write_bytes(b'matrix'); binary.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    resolve_selection(path, matrix, 2)


if __name__ == '__main__':
    unittest.main()
