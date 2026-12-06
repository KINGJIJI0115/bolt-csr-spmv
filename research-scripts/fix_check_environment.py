from common import *
import io,tarfile,shutil
base='37a8dd4eb2d22ffe4ed1f71b3f0b5aa6df7c7820';source=R/'check-source-base';source.mkdir(exist_ok=False)
archive=subprocess.check_output(['git','-C','/home/jiji/llvm-project','archive',base,'bolt/test','llvm/test/tools/llvm-profgen/X86/Inputs'])
with tarfile.open(fileobj=io.BytesIO(archive)) as t:t.extractall(source)
for f in (E/'bolt').rglob('*'):
    if f.is_file():
        dest=source/f.relative_to(E);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,dest)
for name in ('llvm-bolt-heatmap','llvm-bolt-binary-analysis'):
    p=R/'check-tools'/name
    assert p.is_symlink() and p.parent==R/'check-tools'
    p.unlink();p.symlink_to(pathlib.Path('/home/jiji/llvm-project/build-debug/bin')/name)
cfg=R/'check-build/test/lit.site.cfg.py'
cfg.write_text(cfg.read_text().replace(str(R/'check-source/bolt/test'),str(source/'bolt/test')))
unit=(R/'check-source/bolt/test/Unit/lit.site.cfg.py').read_text().replace(str(R/'check-source/bolt/test'),str(source/'bolt/test'))
(source/'bolt/test/Unit/lit.site.cfg.py').write_text(unit)
for name in ('check-bolt.json','check-bolt.log'):
    shutil.copy2(E/'evidence'/name,E/'evidence'/name.replace('check-bolt','check-bolt-initial-environment'))
report={'test_source_base':base,'environment_fixes':['Use git archive of the frozen base instead of a user worktree containing unrelated tests','Include upstream relative LLVM pseudo-probe fixtures','Use distinct heatmap/analysis support executables; these are not llvm-bolt command aliases'],
        'candidate_executable':str(TOOL),'candidate_sha256':sha(TOOL)}
(E/'evidence/check-environment.json').write_text(json.dumps(report,indent=2))
with (E/'evidence/check-bolt.log').open('w') as log:
    result=subprocess.run(['ninja','-C',str(R/'check-build'),'check-bolt'],stdout=log,stderr=subprocess.STDOUT)
print((E/'evidence/check-bolt.log').read_text()[-2500:]);raise SystemExit(result.returncode)
