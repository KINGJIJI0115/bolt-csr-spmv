from common import *
import shutil,tarfile
Q=R/'runtime'
for f in ('workflow.py','test_workflow_v13.py'):shutil.copy2(E/'scripts'/f,Q/'scripts'/f)
shutil.copy2(TOOL,Q/'llvm-bolt')
for d in ('noinline','default-inline'):
    destination=Q/'solver'/d;destination.mkdir(parents=True,exist_ok=True)
    for f in ('original','pgo','old','tail','dispatch','branch.fdata','selected.json'):
        shutil.copy2(R/'solver'/d/f,destination/f)
with tarfile.open(E/'runtime-update.tar.gz','w:gz') as t:
    t.add(Q/'llvm-bolt',arcname='runtime/llvm-bolt')
    t.add(Q/'scripts',arcname='runtime/scripts')
    t.add(Q/'solver',arcname='runtime/solver')
