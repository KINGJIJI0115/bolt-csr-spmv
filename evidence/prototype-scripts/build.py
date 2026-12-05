import difflib
import json
import pathlib
import re
import shutil
import subprocess

E = pathlib.Path(__file__).resolve().parents[1]
P = E.parents[1]
F = P/'tail-peel-20261127/v1.1.0-rc1/frozen'
R = pathlib.Path('/home/jiji/prefetch-indirect-pilot/v12-mul-add-20261205')
R.mkdir(parents=True,exist_ok=True)
(R/'bolt/Passes').mkdir(parents=True,exist_ok=True)
T = pathlib.Path('/home/jiji/prefetch-indirect-pilot/group-u4-d0-m16-h2')
B = pathlib.Path('/home/jiji/runtime-div-pilot/standalone-20261105/build')
old = (F/'GroupedFmaLoop.h').read_text()
h = old.replace('ExperimentalIndirectLoopPrefetch.h','ExperimentalGroupedFmaLoop.h').replace('EXPERIMENTALINDIRECTLOOPPREFETCH_H','EXPERIMENTALGROUPEDFMALOOP_H')
# The opcode/role checks and CFI policy now have a single implementation.
h, count = re.subn(r'    std::vector<MCInst> Pattern = .*?;\n', '', h)
assert count == 2
start = h.index('      auto SafeCFI =')
finish = h.index('      std::vector<BinaryBasicBlock *> Candidates;', start)
block = h[start:finish]
assert h.count(block) == 2
h = h.replace(block,'')
start = h.index('        if (B->size() != 6')
finish = h.index('        auto mapped =',start)
block = h[start:finish].rstrip()
assert h.count(block) == 2
h = h.replace(block,'''        ScalarLoopShape Shape;
        if (!matchScalarLoop(BC, F, *B, EnableMulAdd, Shape))
          continue;
        const auto &Map = Shape.Registers;
        BC.outs() << "SCALAR-SHAPE " << F.getPrintName() << " offset "
                  << B->getOffset() << " arithmetic "
                  << (Shape.SeparateMultiplyAdd ? "mul-add-separate" : "fma")
                  << "\\n";''')
needle='namespace llvm {\nnamespace bolt {\n'
h=h.replace(needle,needle+(E/'src/ScalarLoopMatcher.inc').read_text()+'\n',1)
h=h.replace('  std::string Mode;','  std::string Mode;\n  bool EnableMulAdd;',1)
h=h.replace('explicit IndirectLoopTripTraining(std::string M)\n      : BinaryFunctionPass(false), Mode(M) {}','explicit IndirectLoopTripTraining(std::string M, bool Enable = false)\n      : BinaryFunctionPass(false), Mode(M), EnableMulAdd(Enable) {}')
h=h.replace('  bool PeelTail;','  bool PeelTail;\n  bool EnableMulAdd;')
h=h.replace('explicit IndirectLoopPrefetch(std::string M, std::string P, bool Peel = false)\n      : BinaryFunctionPass(false), Mode(M), Profile(P), PeelTail(Peel) {}','explicit IndirectLoopPrefetch(std::string M, std::string P, bool Peel = false, bool Enable = false)\n      : BinaryFunctionPass(false), Mode(M), Profile(P), PeelTail(Peel), EnableMulAdd(Enable) {}')
h=h.replace('J<4;++J)Body','J<Shape.CompareIndex;++J)Body')
h=h.replace('J<5;++J) Tail','J<=Shape.CompareIndex;++J) Tail')
h=h.replace('        auto *Counts = Record->getObject("counts");','''        if (Shape.SeparateMultiplyAdd &&
            Record->getString("arithmetic").value_or("") != "mul-add-separate")
          report_fatal_error("non-fused loop requires an explicit arithmetic profile tag");
        auto *Counts = Record->getObject("counts");''')
# Deduplicate includes while retaining the self-contained header.
seen=set();lines=[]
for line in h.splitlines(True):
    if line.startswith('#include'):
        if line in seen:continue
        seen.add(line)
    lines.append(line)
h=''.join(lines)
header=R/'bolt/Passes/ExperimentalGroupedFmaLoop.h';header.write_text(h)
base=(F/'BinaryPassManager.cpp').read_text()
m=base.replace('namespace opts {','namespace opts {\nstatic cl::opt<bool> GroupedScalarMulAdd("grouped-scalar-mul-add", cl::init(false), cl::desc("Enable ordered scalar non-fused multiply/add loop grouping"));',1)
m=m.replace('std::make_unique<IndirectLoopTripTraining>(opts::IndirectPrefetchMode)','std::make_unique<IndirectLoopTripTraining>(opts::IndirectPrefetchMode,opts::GroupedScalarMulAdd)')
m=m.replace('opts::IndirectPrefetchProfile,opts::GroupedFmaPeelTail)','opts::IndirectPrefetchProfile,opts::GroupedFmaPeelTail,opts::GroupedScalarMulAdd)')
(R/'BinaryPassManager.cpp').write_text(m)
subprocess.run(['clang-format','--style=LLVM','-i',str(header)],check=True)
shutil.copy2(header,E/'src/ExperimentalGroupedFmaLoop.h')
shutil.copy2(R/'BinaryPassManager.cpp',E/'src/BinaryPassManager.cpp')
patch=''.join(difflib.unified_diff(old.splitlines(True),header.read_text().splitlines(True),fromfile='a/bolt/include/bolt/Passes/ExperimentalGroupedFmaLoop.h',tofile='b/bolt/include/bolt/Passes/ExperimentalGroupedFmaLoop.h'))
patch+=''.join(difflib.unified_diff(base.splitlines(True),m.splitlines(True),fromfile='a/bolt/lib/Rewrite/BinaryPassManager.cpp',tofile='b/bolt/lib/Rewrite/BinaryPassManager.cpp'))
(E/'mul-add-on-v1.1.patch').write_text(patch)
with (E/'evidence/build.log').open('w') as log:
    args=[a.replace(str(T),str(R)) for a in json.loads((T/'compile-command.json').read_text())]
    subprocess.run(args,cwd=B,check=True,stdout=log,stderr=subprocess.STDOUT)
    shutil.copy2(B/'lib/libLLVMBOLTRewrite.a',R/'libLLVMBOLTRewrite.a')
    subprocess.run(['ar','r',str(R/'libLLVMBOLTRewrite.a'),str(R/'BinaryPassManager.cpp.o')],check=True)
    args=[a.replace(str(T),str(R)) for a in json.loads((T/'link-command.json').read_text())]
    subprocess.run(args,cwd=B,check=True,stdout=log,stderr=subprocess.STDOUT)
print('Built',R/'llvm-bolt',flush=True)
