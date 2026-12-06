from common import *
import io,tarfile,shutil
base='37a8dd4eb2d22ffe4ed1f71b3f0b5aa6df7c7820'
source=R/'standard-source';source.mkdir(exist_ok=False)
raw=subprocess.check_output(['git','-C','/home/jiji/llvm-project','archive',base,'bolt','cmake','llvm/test/tools/llvm-profgen/X86/Inputs'])
with tarfile.open(fileobj=io.BytesIO(raw)) as t:t.extractall(source)
patch=P/'v1.3-candidate-20261206/delivery/bolt-csr-spmv-v1.3.0/grouped-scalar-loop.patch'
run(['git','-C',source,'apply',patch],E/'evidence/standard-patch.log')
build=R/'standard-build';build.mkdir()
# Import LLVM support tools that were not built in the existing Release tree.
# BOLT itself and its standalone helper executables are built from patched source.
hook=R/'standalone-test-tools.cmake'
support='count FileCheck llc llvm-ar llvm-config llvm-dwarfdump llvm-dwp llvm-mc llvm-nm llvm-objdump llvm-readelf llvm-readobj llvm-strings llvm-strip llvm-objcopy not split-file yaml2obj'.split()
code='find_package(LLVM REQUIRED CONFIG)\n'
for name in support:
    path='/home/jiji/llvm-project/build-debug/bin/'+name
    code+=f'if(NOT TARGET {name})\n  add_executable({name} IMPORTED GLOBAL)\nendif()\nset_target_properties({name} PROPERTIES IMPORTED_LOCATION "{path}" IMPORTED_LOCATION_RELEASE "{path}")\n'
hook.write_text(code)
command=['cmake','-G','Ninja','-S',source/'bolt','-B',build,
         '-DCMAKE_BUILD_TYPE=Release','-DLLVM_ENABLE_ASSERTIONS=ON','-DCMAKE_CXX_FLAGS_RELEASE=-O3 -DNDEBUG -UNDEBUG','-DLLVM_INCLUDE_TESTS=ON','-DBOLT_TARGETS_TO_BUILD=X86',
         '-DLLVM_DIR=/home/jiji/llvm-project/build-release/lib/cmake/llvm','-DLLVM_MAIN_SRC_DIR=/home/jiji/llvm-project/llvm',
         '-DLLVM_EXTERNAL_LIT=/home/jiji/llvm-project/build-debug/bin/llvm-lit',
         '-DBOLT_CLANG_EXE=/home/jiji/bolt-test-tools/llvm24-2026-11-02/bin/clang',
         '-DBOLT_LLD_EXE=/home/jiji/bolt-test-tools/llvm24-2026-11-02/bin/ld.lld',
         '-DCMAKE_PROJECT_bolt_INCLUDE='+str(hook),'-DBOLT_TEST_EXTRA_ARGS=-j;2;--output;'+str(E/'evidence/standard-check-bolt.json')]
(E/'evidence/standard-configure-command.json').write_text(json.dumps(list(map(str,command)),indent=2))
result=subprocess.run(list(map(str,command)),capture_output=True,text=True)
(E/'evidence/standard-configure.log').write_text(result.stdout+result.stderr)
print((result.stdout+result.stderr)[-4000:]);result.check_returncode()
for f in pathlib.Path('/home/jiji/llvm-project/build-debug/bin').iterdir():
    if f.name in ('llvm-bolt','llvm-boltdiff','perf2bolt','llvm-bolt-heatmap','llvm-bolt-binary-analysis','llvm-bat-dump','merge-fdata','merge-fdata-for-test'):continue
    dest=build/'bin'/f.name;dest.parent.mkdir(exist_ok=True)
    if not dest.exists():dest.symlink_to(f)
site=build/'test/lit.site.cfg.py'
settings=site.read_text().replace('"/home/jiji/llvm-project/build-release/./bin"',repr(str(build/'bin')))
settings=settings.replace('config.llvm_src_root = "/home/jiji/llvm-project/llvm"','config.llvm_src_root = '+repr(str(source/'llvm')))
site.write_text(settings)
