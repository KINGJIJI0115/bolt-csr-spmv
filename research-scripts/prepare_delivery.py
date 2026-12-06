from common import *
import shutil,difflib
C=P/'v1.3-candidate-20261206';D=C/'delivery/bolt-csr-spmv-v1.3.0'
D.mkdir(parents=True,exist_ok=False)
Q=R/'runtime'
for folder in ('bin','data','profiles','solver'):shutil.copytree(Q/folder,D/folder)
shutil.copy2(TOOL,D/'llvm-bolt')
(D/'scripts').mkdir()
for f in ('run.py','workflow.py','test_workflow_v13.py','end_to_end.py'):shutil.copy2(E/'scripts'/f,D/'scripts'/f)
for f in ('calibration.py','acceptance.py'):shutil.copy2(V/'scripts'/f,D/'scripts'/f)
shutil.copy2(M/'scripts/collect.py',D/'scripts/collect.py')
(D/'lib').mkdir();shutil.copy2('/home/jiji/runtime-div-pilot/standalone-20261105/build/bolt_rt-bins/lib/libbolt_rt_instr.a',D/'lib/libbolt_rt_instr.a')
for name in ('guard','fp','rounding-sentinel','fma-guard','fma-fp','exit-safety'):
    source=R/name;dest=D/'tests'/name;dest.mkdir(parents=True)
    for v in ('original','pgo','grouped','old','tail','dispatch','selected.json','branch.fdata'):
        if (source/v).exists():shutil.copy2(source/v,dest/('old' if v=='grouped' else v))
shutil.copytree(E/'src',D/'src')
for f in ('csr_kernel.c','driver.c','guard.c','fp.c','rounding-sentinel.c'):shutil.copy2(V/'src'/f,D/'src'/f)
shutil.copytree(E/'bolt',D/'bolt')
shutil.copytree(V/'LICENSES',D/'LICENSES')
shutil.copy2(V/'LLVM-BASE.txt',D/'LLVM-BASE.txt')
shutil.copy2(V/'independent-source-manifest.json',D/'v12-independent-source-manifest.json')
shutil.copy2(E/'holdout/frozen-manifest.json',D/'holdout-source-manifest.json')
shutil.copytree(V/'evidence/data-sources',D/'evidence/data-sources')
(D/'source-archives').mkdir()
for f in (E/'holdout').glob('*.tar.gz'):shutil.copy2(f,D/'source-archives'/f.name)
(D/'docs').mkdir()
shutil.copy2(E/'实施计划快照.md',D/'docs/实施计划快照.md')
base='37a8dd4eb2d22ffe4ed1f71b3f0b5aa6df7c7820'
files={'bolt/include/bolt/Passes/ExperimentalGroupedFmaLoop.h':E/'src/ExperimentalGroupedFmaLoop.h',
       'bolt/lib/Rewrite/BinaryPassManager.cpp':E/'src/BinaryPassManager.cpp'}
files.update({str(f.relative_to(E)):f for f in (E/'bolt').rglob('*') if f.is_file()})
patch=''
validation=R/'patch-validation';validation.mkdir()
run(['git','init','-q',validation],E/'evidence/patch-init.log')
for name,path in files.items():
    original=subprocess.run(['git','-C','/home/jiji/llvm-project','show',base+':'+name],capture_output=True,text=True)
    old=original.stdout if original.returncode==0 else ''
    if original.returncode==0:
        p=validation/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(old)
    new=path.read_text()
    patch+='diff --git a/'+name+' b/'+name+'\n'
    if not old:patch+='new file mode 100644\n'
    patch+=''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+name if old else '/dev/null',tofile='b/'+name))
(D/'grouped-scalar-loop.patch').write_text(patch)
run(['git','-C',validation,'apply','--check',D/'grouped-scalar-loop.patch'],E/'evidence/patch-check.log')
run(['git','-C',validation,'apply',D/'grouped-scalar-loop.patch'],E/'evidence/patch-apply.log')
assert all(sha(validation/name)==sha(path) for name,path in files.items())
(E/'evidence/patch-validation.json').write_text(json.dumps({'base':base,'apply_check':True,'applied_files_equal':list(files)},indent=2))
# Runtime integrity scope excludes mutable experiment outputs and documentation.
manifest={str(p.relative_to(D)):sha(p) for directory in ('bin','data','profiles','solver','tests','src','scripts','lib','bolt') for p in (D/directory).rglob('*') if p.is_file()}
manifest['llvm-bolt']=sha(D/'llvm-bolt')
(D/'content-manifest.json').write_text(json.dumps(manifest,indent=2))
(D/'Dockerfile').write_text('''FROM bolt-modulo-course:20261105-v3
WORKDIR /opt/csr-course
COPY bin/ bin/
COPY data/ data/
COPY profiles/ profiles/
COPY solver/ solver/
COPY tests/ tests/
COPY src/ src/
COPY scripts/ scripts/
COPY lib/ lib/
COPY bolt/ bolt/
COPY LICENSES/ LICENSES/
COPY llvm-bolt content-manifest.json holdout-source-manifest.json v12-independent-source-manifest.json grouped-scalar-loop.patch LLVM-BASE.txt ./
RUN chmod +x llvm-bolt bin/* solver/*/original solver/*/pgo solver/*/old solver/*/tail solver/*/dispatch tests/*/original tests/*/pgo tests/*/tail tests/*/dispatch
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python3", "/opt/csr-course/scripts/run.py"]
''')
(D/'.dockerignore').write_text('evidence/\ndocs/\nsource-archives/\n*.tar.gz\n*.zip\n**/__pycache__/\nresults/\n')
print(D)
