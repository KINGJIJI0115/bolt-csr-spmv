import hashlib,json,pathlib,struct,subprocess
E=pathlib.Path(__file__).resolve().parents[1]
P=E.parent
V=P/'v1.2-candidate-20261205/delivery/bolt-csr-spmv-v1.2.0-rc1'
M=P/'v1.2-pilot-20261205/mul-add-prototype'
R=pathlib.Path('/home/jiji/prefetch-indirect-pilot/v13-20261206')
TOOL=R/'llvm-bolt'
LAYOUT=['--reorder-blocks=ext-tsp','--reorder-functions=hfsort','--split-functions']
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def run(args,log):
    p=subprocess.run(list(map(str,args)),capture_output=True,text=True)
    pathlib.Path(log).write_text(p.stdout+p.stderr)
    p.check_returncode();return p.stdout
def sections(path):
    raw=pathlib.Path(path).read_bytes();off=struct.unpack_from('<Q',raw,40)[0]
    size,num,strings=struct.unpack_from('<HHH',raw,58)
    heads=[struct.unpack_from('<IIQQQQIIQQ',raw,off+i*size) for i in range(num)]
    names=raw[heads[strings][4]:heads[strings][4]+heads[strings][5]]
    return {names[h[0]:].split(b'\0')[0].decode():(h[3],hashlib.sha256(raw[h[4]:h[4]+h[5]]).hexdigest()) for h in heads if h[2]&4}
