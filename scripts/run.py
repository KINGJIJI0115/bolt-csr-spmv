"""Offline verification, tiered calibration and execution of a validated choice."""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import time
import calibration as c
import workflow as w

ROOT=pathlib.Path(__file__).resolve().parents[1]
LAYOUT=['--reorder-blocks=ext-tsp','--reorder-functions=hfsort','--split-functions']


def sections(path):
    import hashlib,struct
    raw=pathlib.Path(path).read_bytes();offset=struct.unpack_from('<Q',raw,40)[0]
    size,count,strings=struct.unpack_from('<HHH',raw,58)
    headers=[struct.unpack_from('<IIQQQQIIQQ',raw,offset+i*size) for i in range(count)]
    names=raw[headers[strings][4]:headers[strings][4]+headers[strings][5]]
    return {names[h[0]:].split(b'\0')[0].decode():(h[3],hashlib.sha256(raw[h[4]:h[4]+h[5]]).hexdigest()) for h in headers if h[2]&4}


def verify_manifest():
    manifest=json.loads((ROOT/'content-manifest.json').read_text())
    for name,expected in manifest.items():
        path=(ROOT/name).resolve()
        if not path.is_relative_to(ROOT) or c.sha(path)!=expected:
            raise RuntimeError('Package file changed: '+name)


def verify(output,cpu,paths):
    output.mkdir(parents=True,exist_ok=False);binaries=output/'rebuild';binaries.mkdir()
    for v in ('pgo','old','tail','dispatch'):
        command=[str(ROOT/'llvm-bolt'),str(ROOT/'bin/original'),'-o',str(binaries/v),'--data='+str(ROOT/'profiles/branch.fdata'),*LAYOUT]
        if v!='pgo':command+=['--indirect-prefetch-mode=selected','--grouped-scalar-mul-add','--indirect-prefetch-profile='+str(ROOT/'profiles/selected.json')]
        if v=='tail':command+=['--grouped-fma-peel-tail']
        if v=='dispatch':command+=['--grouped-tail-dispatch']
        with (output/(v+'-rewrite.log')).open('w') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
        if sections(binaries/v)!=sections(ROOT/'bin'/v):raise RuntimeError('Rebuilt executable sections differ: '+v)
    vectors={}
    for matrix in paths:
        w.screen(matrix);hashes=[]
        for v in (*w.VARIANTS,'dispatch'):
            vector=output/'vector.f64'
            subprocess.run(['taskset','-c',str(cpu),str(ROOT/'bin'/v),str(matrix),'1','61331',str(vector)],check=True,stdout=subprocess.DEVNULL)
            hashes.append(c.sha(vector))
        if len(set(hashes))!=1:raise RuntimeError('Full-vector mismatch: '+matrix.name)
        vectors[matrix.stem]=hashes[0]
    safety={}
    for directory in sorted((ROOT/'tests').iterdir()):
        if not directory.is_dir() or not (directory/'original').exists():continue
        if directory.name.startswith('fma-') and 'fma' not in w.machine(cpu)['processor']['flags'].split():
            safety[directory.name]={'unsupported':'host FMA ISA unavailable'};continue
        variants=[v for v in ('original','pgo','old','tail','dispatch') if (directory/v).exists()]
        outputs=[subprocess.check_output(['taskset','-c',str(cpu),str(directory/v)]) for v in variants]
        if len(set(outputs))!=1:raise RuntimeError('Safety mismatch: '+directory.name)
        safety[directory.name]=dict(variants=variants,result=json.loads(outputs[0]))
    result=dict(manifest_verified=True,rebuilt_sections_identical=True,vectors=vectors,safety=safety)
    (output/'verification.json').write_text(json.dumps(result,indent=2))
    print('Verified rebuilding,',len(vectors),'full vectors and',len(safety),'safety groups',flush=True)
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',nargs='?',default='calibrate',choices=('calibrate','verify','run-selected','e2e','fixed'))
    ap.add_argument('--out',type=pathlib.Path,default=pathlib.Path('/output/run-'+time.strftime('%Y%m%d-%H%M%S')))
    ap.add_argument('--cache',type=pathlib.Path,default=pathlib.Path('/output/cache'))
    ap.add_argument('--cpu',type=int);ap.add_argument('--cohort',choices=('all','regression','holdout'),default='all')
    ap.add_argument('--matrix',type=pathlib.Path);ap.add_argument('--force',action='store_true')
    ap.add_argument('--reps',type=int,default=1);ap.add_argument('--seed',type=int,default=61331)
    a=ap.parse_args();a.cpu=min(os.sched_getaffinity(0)) if a.cpu is None else a.cpu
    w.machine(a.cpu);verify_manifest()
    if a.mode=='run-selected':
        if a.matrix is None or a.reps<1:ap.error('run-selected needs --matrix and positive --reps')
        matrix=a.matrix.resolve();scope=w.screen(matrix);fingerprint=dict(w.identity(ROOT,a.cpu),matrix_sha256=scope['sha256'])
        report,error=w.read_cache(a.cache/(w.digest(fingerprint)+'.json'),fingerprint)
        if report is None:ap.error('No matching validated cache entry; run calibrate for this matrix first. '+error)
        variant=report['frozen']['new_policy'];print('Using validated choice: '+variant,file=sys.stderr)
        subprocess.run(['taskset','-c',str(a.cpu),str(ROOT/'bin'/variant),str(matrix),str(a.reps),str(a.seed)],check=True)
        return 0
    if a.mode=='e2e':
        return subprocess.call([sys.executable,str(ROOT/'scripts/end_to_end.py'),'--root',str(ROOT),'--out',str(a.out),'--cpu',str(a.cpu)])
    paths=[a.matrix.resolve()] if a.matrix else sorted((ROOT/'data').glob('*.csr'))
    if not a.matrix:paths=[p for p in paths if a.cohort=='all' or (p.stem in w.HOLDOUT)==(a.cohort=='holdout')]
    verify(a.out/'verification',a.cpu,paths)
    if a.mode=='verify':return 0
    if a.mode=='fixed':
        # Fixed experiments include every candidate. They never create deployment cache entries.
        records={}
        for stage,seed in w.POLICY['stage_seeds'].items():
            for matrix in paths:
                records.setdefault(matrix.stem,{})[stage]=w.sample(ROOT,matrix,a.cpu,seed)
                (a.out/'fixed-results.json').write_text(json.dumps(records,indent=2))
        return 0
    summary=w.calibrate(ROOT,paths,a.out/'calibration',a.cache,a.cpu,a.force)
    return int(summary['status']!='validated')


if __name__=='__main__':raise SystemExit(main())
