from common import *
import shutil,tarfile
Q=R/'runtime';Q.mkdir(exist_ok=False)
for d in ('bin','data','scripts','profiles'): (Q/d).mkdir()
for v,s in [('original','original'),('pgo','pgo'),('old','grouped'),('tail','tail'),('dispatch','dispatch')]:shutil.copy2(R/'O3'/s,Q/'bin'/v)
for f in (V/'data').rglob('*.csr'):shutil.copy2(f,Q/'data'/f.name)
for f in (E/'holdout').glob('*.csr'):shutil.copy2(f,Q/'data'/f.name)
for f in ('calibration.py','acceptance.py'):shutil.copy2(V/'scripts'/f,Q/'scripts'/f)
shutil.copy2(E/'scripts/pilot.py',Q/'scripts/pilot.py')
for f in ('branch.fdata','selected.json'):shutil.copy2(R/'O3'/f,Q/'profiles'/f)
with tarfile.open(E/'pilot-runtime.tar.gz','w:gz') as t:t.add(Q,arcname='runtime')
print(Q)
