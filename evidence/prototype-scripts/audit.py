from common import *
import shutil
import tempfile

with tempfile.TemporaryDirectory(prefix='v12-patch-',dir=R) as name:
    root=pathlib.Path(name)
    header=root/'bolt/include/bolt/Passes/ExperimentalGroupedFmaLoop.h'
    manager=root/'bolt/lib/Rewrite/BinaryPassManager.cpp'
    header.parent.mkdir(parents=True);manager.parent.mkdir(parents=True)
    shutil.copy2(F/'GroupedFmaLoop.h',header)
    shutil.copy2(F/'BinaryPassManager.cpp',manager)
    subprocess.run(['git','-C',str(root),'apply','--check',str(E/'mul-add-on-v1.1.patch')],check=True)
subprocess.run(['clang-format','--style=LLVM','--dry-run','--Werror',str(E/'src/ExperimentalGroupedFmaLoop.h')],check=True)
with tempfile.TemporaryDirectory(prefix='v12-rebuild-',dir=R) as name:
    output=pathlib.Path(name)/'tail'
    archived=E/'artifacts/O3'
    run([E/'artifacts/llvm-bolt',archived/'original','-o',output,
         '--data='+str(archived/'branch.fdata'),*LAYOUT,
         '--indirect-prefetch-mode=selected','--indirect-prefetch-profile='+str(archived/'selected.json'),
         '--grouped-scalar-mul-add','--grouped-fma-peel-tail'],E/'evidence/archived-rebuild.log')
    assert sections(output)==sections(archived/'tail')
assert sha(E/'artifacts/llvm-bolt')==json.loads((E/'evidence/correctness.json').read_text())['tool_sha256']
for host,path in [('local',E/'evidence/local-pilot'),('server',E/'evidence/server/pilot')]:
    protocol=json.loads((path/'protocol.json').read_text())
    for variant,filename in protocol['variants'].items():
        assert sha(E/'artifacts/O3'/filename)==protocol['binary_sha256'][variant],(host,variant)
report={'patch_applies_to_v11':True,'llvm_style_header':True,'options_accepted_and_rebuild_matches':True,
        'archived_tool_matches_tested_tool':True,'both_hosts_used_archived_binaries':True}
(E/'evidence/final-audit.json').write_text(json.dumps(report,indent=2))
manifest={str(p.relative_to(E)):sha(p) for p in sorted(E.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='PROTOTYPE-SHA256SUMS.txt'}
(E/'PROTOTYPE-SHA256SUMS.txt').write_text(''.join(digest+'  '+name+'\n' for name,digest in manifest.items()))
for line in (E/'PROTOTYPE-SHA256SUMS.txt').read_text().splitlines():
    digest,name=line.split('  ',1)
    assert sha(E/name)==digest,name
print('Final audit passed;',len(manifest),'/',len(manifest),'prototype hashes verified')
