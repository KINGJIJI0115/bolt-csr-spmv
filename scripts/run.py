"""Verify and calibrate the frozen non-fused CSR candidate (default workflow)."""
import argparse
import json
import os
import pathlib
import platform
import struct
import subprocess
import sys
from datetime import datetime, timezone

from calibration import VARIANTS, calibrate, sha

ROOT = pathlib.Path(__file__).resolve().parents[1]
FROZEN = ROOT / 'frozen'
LAYOUT = ['--reorder-blocks=ext-tsp', '--reorder-functions=hfsort', '--split-functions']


def sections(path):
    raw = pathlib.Path(path).read_bytes()
    off = struct.unpack_from('<Q', raw, 40)[0]
    size, number, strings = struct.unpack_from('<HHH', raw, 58)
    headers = [struct.unpack_from('<IIQQQQIIQQ', raw, off + i * size) for i in range(number)]
    names = raw[headers[strings][4]:headers[strings][4] + headers[strings][5]]
    return {names[h[0]:].split(b'\0')[0].decode():
            (h[3], __import__('hashlib').sha256(raw[h[4]:h[4] + h[5]]).hexdigest()) for h in headers if h[2] & 4}


def verify_manifest():
    for name, expected in json.loads((ROOT / 'content-manifest.json').read_text()).items():
        if sha(ROOT / name) != expected:
            raise RuntimeError('Candidate content changed: ' + name)


def cpu_fingerprint(cpu):
    for block in pathlib.Path('/proc/cpuinfo').read_text().split('\n\n'):
        fields = dict(line.split(':', 1) for line in block.splitlines() if ':' in line)
        fields = {k.strip(): v.strip() for k, v in fields.items()}
        if fields.get('processor') == str(cpu):
            identity = [platform.node(), str(cpu)] + [fields.get(k, '') for k in
                        ('vendor_id', 'cpu family', 'model', 'model name', 'stepping', 'flags')]
            return __import__('hashlib').sha256('\n'.join(identity).encode()).hexdigest()
    raise ValueError('Cannot identify calibration CPU')


def verify(output, cpu, cohort):
    output.mkdir(parents=True, exist_ok=False)
    binary_dir = output / 'bin'
    binary_dir.mkdir()
    # The compiler input stays fixed. BOLT rebuilding checks the portable path.
    import shutil
    shutil.copy2(FROZEN / 'original', binary_dir / 'original')
    for variant in ('pgo', 'old', 'tail'):
        command = [str(FROZEN / 'llvm-bolt'), str(FROZEN / 'original'), '-o', str(binary_dir / variant),
                   '--data=' + str(FROZEN / 'branch.fdata'), *LAYOUT]
        if variant != 'pgo':
            command += ['--indirect-prefetch-mode=selected', '--grouped-scalar-mul-add',
                        '--indirect-prefetch-profile=' + str(FROZEN / 'selected.json')]
        if variant == 'tail':
            command += ['--grouped-fma-peel-tail']
        with (output / (variant + '-rewrite.log')).open('w') as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
        if sections(binary_dir / variant) != sections(FROZEN / variant):
            raise RuntimeError('Rebuilt executable sections changed: ' + variant)
    if sections(binary_dir / 'pgo') != sections(FROZEN / 'v11'):
        raise RuntimeError('v1.1 baseline differs from pgo')
    vectors = []
    for matrix in sorted((ROOT / 'data' / cohort).glob('*.csr')):
        hashes = []
        for variant in VARIANTS:
            vector = output / 'vector.y'
            subprocess.run(['taskset', '-c', str(cpu), str(binary_dir / variant), str(matrix),
                            '1', '61331', str(vector)], stdout=subprocess.DEVNULL, check=True)
            hashes.append(sha(vector))
        if len(set(hashes)) != 1:
            raise RuntimeError('Full-vector mismatch: ' + matrix.stem)
        vectors.append({'matrix': matrix.stem, 'all_four_equal': True, 'sha256': hashes[0]})
    safety = {}
    for name in ('guard', 'fp', 'rounding-sentinel'):
        outputs = [subprocess.check_output(['taskset', '-c', str(cpu), str(ROOT / 'tests' / name / v)])
                   for v in ('original', 'pgo', 'old', 'tail')]
        if len(set(outputs)) != 1:
            raise RuntimeError('Safety check failed: ' + name)
        safety[name] = json.loads(outputs[0])
    report = {'verified_utc': datetime.now(timezone.utc).isoformat(), 'cohort': cohort,
              'manifest_verified': True, 'rebuilt_sections_identical': True,
              'v11_sections_identical_to_pgo': True, 'vectors': vectors, 'safety': safety}
    (output / 'verification.json').write_text(json.dumps(report, indent=2))
    print('Verified', cohort, len(vectors), 'matrix vectors, rebuilding and safety', flush=True)
    return binary_dir


def resolve_selection(selection_path, matrix, cpu):
    selection_path, matrix = pathlib.Path(selection_path).resolve(), pathlib.Path(matrix).resolve()
    selection = json.loads(selection_path.read_text())
    if selection['status'] != 'validated':
        raise ValueError('Selection requires review; use the fixed audit results')
    if selection['cpu'] != cpu or selection['cpu_fingerprint'] != cpu_fingerprint(cpu):
        raise ValueError('Recalibrate on this machine and CPU before using a selection')
    row = selection['matrices'].get(matrix.stem)
    if row is None or sha(matrix) != row['matrix_sha256']:
        raise ValueError('Matrix does not match this calibration')
    binary = (selection_path.parent / row['binary']).resolve()
    if not binary.is_relative_to(selection_path.parent) or sha(binary) != row['binary_sha256']:
        raise ValueError('Selected executable does not match this calibration')
    return binary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', nargs='?', default='calibrate', choices=['calibrate', 'verify', 'run-selected'])
    parser.add_argument('--cohort', default='regression', choices=['regression', 'independent'])
    parser.add_argument('--out', default='results/run')
    parser.add_argument('--cpu', type=int)
    parser.add_argument('--selection')
    parser.add_argument('--matrix')
    parser.add_argument('--reps', type=int, default=1)
    parser.add_argument('--seed', type=int, default=61331)
    args = parser.parse_args()
    affinity = sorted(os.sched_getaffinity(0))
    if args.mode == 'run-selected' and args.selection and args.cpu is None:
        cpu = json.loads(pathlib.Path(args.selection).read_text())['cpu']
    else:
        cpu = affinity[0] if args.cpu is None else args.cpu
    if cpu not in affinity:
        parser.error('CPU is outside the allowed affinity')
    if args.mode == 'run-selected':
        if not args.selection or not args.matrix or args.reps < 1:
            parser.error('run-selected requires --selection, --matrix and positive --reps')
        binary = resolve_selection(args.selection, args.matrix, cpu)
        subprocess.run(['taskset', '-c', str(cpu), str(binary), str(pathlib.Path(args.matrix).resolve()),
                        str(args.reps), str(args.seed)], check=True)
        return 0
    verify_manifest()
    output = pathlib.Path(args.out).resolve()
    binaries = verify(output, cpu, args.cohort)
    if args.mode == 'verify':
        return 0
    summary, evaluated, scope = calibrate(binaries, ROOT / 'data' / args.cohort,
                                         output / 'calibration', cpu, args.cohort,
                                         sha(ROOT / 'content-manifest.json'))
    (output / 'status.json').write_text(json.dumps(summary, indent=2))
    selection = {'status': summary['status'], 'cohort': args.cohort,
                 'candidate_sha256': sha(ROOT / 'content-manifest.json'), 'cpu': cpu,
                 'cpu_fingerprint': cpu_fingerprint(cpu),
                 'instructions': 'Machine-specific calibration. Recalibrate when CPU or input changes.',
                 'matrices': {n: {'policy': d['new_policy'],
                                  'binary': 'bin/' + d['new_policy'],
                                  'binary_sha256': sha(binaries / d['new_policy']),
                                  'matrix_sha256': scope[n]['sha256'],
                                  'structurally_eligible': scope[n]['eligible']}
                              for n, d in evaluated.items()}}
    (output / 'selection.json').write_text(json.dumps(selection, indent=2))
    print(json.dumps(summary), flush=True)
    return 1 if summary['needs_review'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
