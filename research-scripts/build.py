import difflib,json,pathlib,shutil,subprocess
E=pathlib.Path(__file__).resolve().parents[1]
V=E.parent/'v1.2-candidate-20261205/repository'
R=pathlib.Path('/home/jiji/prefetch-indirect-pilot/v13-20261206')
R.mkdir(parents=True,exist_ok=True)
(R/'bolt/Passes').mkdir(parents=True,exist_ok=True)
h=(V/'src/ExperimentalGroupedFmaLoop.h').read_text()
h=h.replace('  bool PeelTail;','  bool PeelTail;\n  bool DispatchTail;')
h=h.replace('bool Enable = false)\n      : BinaryFunctionPass(false), Mode(M), Profile(P), PeelTail(Peel),\n        EnableMulAdd(Enable) {}',
'''bool Enable = false, bool Dispatch = false)
      : BinaryFunctionPass(false), Mode(M), Profile(P), PeelTail(Peel || Dispatch),
        DispatchTail(Dispatch), EnableMulAdd(Enable) {}''')
assert 'DispatchTail(Dispatch)' in h
h=h.replace('''        if (PeelTail)
          for (auto &X : Tail)
            X = make();''','''        BinaryBasicBlock *Dispatch4 = nullptr, *Dispatch2 = nullptr,
                         *DispatchEqual2 = nullptr;
        if (DispatchTail) {
          Dispatch4 = make();
          Dispatch2 = make();
          DispatchEqual2 = make();
          for (int K = 3; K >= 0; --K)
            Tail[K] = make();
        } else if (PeelTail) {
          for (auto &X : Tail)
            X = make();
        }''')
h=h.replace('''        branch(Body, PeelTail ? Tail[0] : Plain);
        if (PeelTail)''','''        branch(Body, DispatchTail ? Dispatch4 : (PeelTail ? Tail[0] : Plain));
        if (DispatchTail) {
          // The preceding cmp rem, 4 is still live after ja Body.
          branch(Dispatch4, Tail[3], 4);
          branch(Dispatch4, Dispatch2);
          emit(Dispatch2, {0x48, 0x81, 0xfa, 0x2, 0, 0, 0});
          branch(Dispatch2, Tail[0], 2);
          branch(Dispatch2, DispatchEqual2);
          branch(DispatchEqual2, Tail[1], 4);
          branch(DispatchEqual2, Tail[2]);
          for (unsigned K = 0; K < 4; ++K) {
            // All paths finish with the original compare and last-column value.
            const unsigned End = Shape.CompareIndex + (K == 0);
            for (unsigned J = 0; J < End; ++J)
              Tail[K]->addInstruction(Original[J]);
            branch(Tail[K], K == 0 ? Exit : Tail[K - 1]);
          }
        } else if (PeelTail)''')
needle='''        if (PeelTail) {
          edge(Body, Tail[0], L);'''
assert needle in h
h=h.replace(needle,'''        if (DispatchTail) {
          edge(Body, Dispatch4, L);
          Dispatch4->setExecutionCount(L);
          edge(Dispatch4, Tail[3], H[3]);
          edge(Dispatch4, Dispatch2, L - H[3]);
          Dispatch2->setExecutionCount(L - H[3]);
          edge(Dispatch2, Tail[0], H[0]);
          edge(Dispatch2, DispatchEqual2, H[1] + H[2]);
          DispatchEqual2->setExecutionCount(H[1] + H[2]);
          edge(DispatchEqual2, Tail[1], H[1]);
          edge(DispatchEqual2, Tail[2], H[2]);
          uint64_t Running = 0;
          for (int K = 3; K >= 0; --K) {
            Running += H[K];
            Tail[K]->setExecutionCount(Running);
            edge(Tail[K], K == 0 ? Exit : Tail[K - 1], Running);
          }
          Plain->setExecutionCount(T - TailI);
          edge(Plain, Plain, T - TailI - (N - L));
          edge(Plain, Exit, N - L);
        } else if (PeelTail) {
          edge(Body, Tail[0], L);''')
manager=(V/'src/BinaryPassManager.cpp').read_text()
manager=manager.replace('namespace opts {','namespace opts {\nstatic cl::opt<bool> GroupedTailDispatch("grouped-tail-dispatch", cl::init(false), cl::desc("Dispatch a grouped scalar loop tail by its remaining element count"));',1)
manager=manager.replace('opts::GroupedFmaPeelTail,opts::GroupedScalarMulAdd)','opts::GroupedFmaPeelTail,opts::GroupedScalarMulAdd,opts::GroupedTailDispatch)')
header=R/'bolt/Passes/ExperimentalGroupedFmaLoop.h'
header.write_text(h);(R/'BinaryPassManager.cpp').write_text(manager)
subprocess.run(['clang-format','--style=LLVM','-i',str(header),str(R/'BinaryPassManager.cpp')],check=True)
for src,name in [(header,'ExperimentalGroupedFmaLoop.h'),(R/'BinaryPassManager.cpp','BinaryPassManager.cpp')]:
    shutil.copy2(src,E/'src'/name)
patch=''
for name,target in [('ExperimentalGroupedFmaLoop.h','bolt/include/bolt/Passes/ExperimentalGroupedFmaLoop.h'),('BinaryPassManager.cpp','bolt/lib/Rewrite/BinaryPassManager.cpp')]:
    patch+=''.join(difflib.unified_diff((V/'src'/name).read_text().splitlines(True),(E/'src'/name).read_text().splitlines(True),fromfile='a/'+target,tofile='b/'+target))
(E/'dispatch-on-v1.2.patch').write_text(patch)
T=pathlib.Path('/home/jiji/prefetch-indirect-pilot/group-u4-d0-m16-h2')
B=pathlib.Path('/home/jiji/runtime-div-pilot/standalone-20261105/build')
with (E/'evidence/build.log').open('w') as log:
    args=[a.replace(str(T),str(R)) for a in json.loads((T/'compile-command.json').read_text())]
    subprocess.run(args,cwd=B,stdout=log,stderr=subprocess.STDOUT,check=True)
    shutil.copy2(B/'lib/libLLVMBOLTRewrite.a',R/'libLLVMBOLTRewrite.a')
    subprocess.run(['ar','r',str(R/'libLLVMBOLTRewrite.a'),str(R/'BinaryPassManager.cpp.o')],check=True)
    args=[a.replace(str(T),str(R)) for a in json.loads((T/'link-command.json').read_text())]
    subprocess.run(args,cwd=B,stdout=log,stderr=subprocess.STDOUT,check=True)
print('Built',R/'llvm-bolt',flush=True)
