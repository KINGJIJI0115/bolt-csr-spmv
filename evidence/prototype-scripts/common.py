import hashlib
import json
import pathlib
import struct
import subprocess

E = pathlib.Path(__file__).resolve().parents[1]
P = E.parents[1]
F = P/'tail-peel-20261127/v1.1.0-rc1/frozen'
D = F.parent/'data'
R = pathlib.Path('/home/jiji/prefetch-indirect-pilot/v12-mul-add-20261205')
TOOL = R/'llvm-bolt'
RT = '/home/jiji/runtime-div-pilot/standalone-20261105/build/bolt_rt-bins/lib/libbolt_rt_instr.a'
LAYOUT = ['--reorder-blocks=ext-tsp','--reorder-functions=hfsort','--split-functions']

def run(command, log):
    result = subprocess.run(list(map(str,command)),capture_output=True,text=True)
    pathlib.Path(log).write_text(result.stdout+result.stderr)
    result.check_returncode()
    return result.stdout

def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()

def sections(path):
    raw = pathlib.Path(path).read_bytes()
    offset = struct.unpack_from('<Q',raw,40)[0]
    size, number, strings = struct.unpack_from('<HHH',raw,58)
    headers = [struct.unpack_from('<IIQQQQIIQQ',raw,offset+i*size) for i in range(number)]
    names = raw[headers[strings][4]:headers[strings][4]+headers[strings][5]]
    return {names[h[0]:].split(b'\0')[0].decode():
            (h[3],hashlib.sha256(raw[h[4]:h[4]+h[5]]).hexdigest()) for h in headers if h[2]&4}

def compile_program(directory, harness, level='-O3'):
    directory.mkdir(parents=True,exist_ok=False)
    commands = [
        ['gcc',level,'-g','-fno-pie','-c',F/'csr_kernel.c','-o',directory/'kernel.o'],
        ['gcc','-O2','-g','-fno-pie','-frounding-math','-ffp-contract=off','-c',harness,'-o',directory/'driver.o'],
        ['gcc','-no-pie','-Wl,--emit-relocs',directory/'kernel.o',directory/'driver.o','-lm','-o',directory/'original']]
    for i,command in enumerate(commands):run(command,directory/f'compile-{i}.log')
    (directory/'compile-commands.json').write_text(json.dumps([[str(x) for x in c] for c in commands],indent=2))
    return directory/'original'

def train_and_rewrite(directory, args=()):
    source = directory/'original'
    branch = directory/'branch.fdata'
    run([TOOL,source,'-o',directory/'instrumented','--instrument',
         '--instrumentation-file='+str(branch),'--runtime-instrumentation-lib='+RT],directory/'branch-build.log')
    run([directory/'instrumented',*args],directory/'branch-run.log')
    run(['python3',E/'scripts/collect.py','--tool',TOOL,'--input',source,
         '--out',directory/'trip','--single-threaded','--',*args],directory/'collect.log')
    profile = json.loads((directory/'trip/trip-profile.json').read_text())
    assert any(row['function']=='spmv' for row in profile['loops']), 'spmv was not recognized'
    for row in profile['loops']:
        row['selected'] = row['function']=='spmv'
        if row['selected']:row['arithmetic']='mul-add-separate'
    selected=directory/'selected.json'
    selected.write_text(json.dumps(profile,indent=2))
    for label,tool,flags in [
        ('pgo',TOOL,[]),
        ('v11',F/'llvm-bolt',['--indirect-prefetch-mode=selected']),
        ('grouped',TOOL,['--indirect-prefetch-mode=selected','--indirect-prefetch-profile='+str(selected),'--grouped-scalar-mul-add']),
        ('tail',TOOL,['--indirect-prefetch-mode=selected','--indirect-prefetch-profile='+str(selected),'--grouped-scalar-mul-add','--grouped-fma-peel-tail'])]:
        run([tool,source,'-o',directory/label,'--data='+str(branch),*LAYOUT,*flags],directory/(label+'-rewrite.log'))
    assert sections(directory/'pgo') == sections(directory/'v11')
    (directory/'tail-spmv.asm').write_text(subprocess.check_output(['objdump','-d','--disassemble=spmv',str(directory/'tail')],text=True))
    return profile
