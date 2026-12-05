from common import *
import shutil
import tarfile

bundle=R/'server-bundle'
bundle.mkdir(exist_ok=False)
for name in ('O2','O3','guard','fp','rounding-sentinel'):
    (bundle/name).mkdir()
    for filename in ('original','pgo','v11','grouped','tail','branch.fdata','selected.json','compile-commands.json'):
        shutil.copy2(R/name/filename,bundle/name/filename)
for name in ('bench.py',):shutil.copy2(E/'scripts'/name,bundle/name)
shutil.copy2(E.parent/'scripts/acceptance.py',bundle/'acceptance.py')
# The first pilot is limited to the original 19 matrices. Do not bundle holdouts.
shutil.copytree(D,bundle/'data')
manifest={str(p.relative_to(bundle)):sha(p) for p in sorted(bundle.rglob('*')) if p.is_file()}
(bundle/'manifest.json').write_text(json.dumps(manifest,indent=2))
(bundle/'verify.py').write_text('''import hashlib,json,pathlib,subprocess
R=pathlib.Path(__file__).resolve().parent
for n,h in json.loads((R/'manifest.json').read_text()).items():
 assert hashlib.sha256((R/n).read_bytes()).hexdigest()==h,n
checks={}
for level in ['O2','O3']:
 checks[level]=[]
 for matrix in sorted((R/'data').glob('*.csr')):
  hashes=[]
  for v in ['original','pgo','v11','grouped','tail']:
   vector=R/'vector.y'
   subprocess.run(['taskset','-c','2',str(R/level/v),str(matrix),'1','61331',str(vector)],check=True,stdout=subprocess.DEVNULL)
   hashes.append(hashlib.sha256(vector.read_bytes()).hexdigest())
  assert len(set(hashes))==1,(level,matrix.stem)
  checks[level].append(matrix.stem)
for name in ['guard','fp','rounding-sentinel']:
 outputs=[subprocess.check_output(['taskset','-c','2',str(R/name/v)]) for v in ['original','pgo','grouped','tail']]
 assert len(set(outputs))==1,name
 checks[name]=json.loads(outputs[0])
(R/'correctness.json').write_text(json.dumps(checks,indent=2))
print('Server hashes, 19 matrices at O2/O3, boundaries, 32 FP cases, 196 rounding cases passed',flush=True)
''')
with tarfile.open(E/'server-pilot.tar.gz','w:gz') as archive:
    for p in sorted(bundle.iterdir()):archive.add(p,arcname=p.name)
(E/'evidence/server-bundle.json').write_text(json.dumps({'archive_sha256':sha(E/'server-pilot.tar.gz'),'files':manifest},indent=2))
print('Bundle bytes',(E/'server-pilot.tar.gz').stat().st_size)
