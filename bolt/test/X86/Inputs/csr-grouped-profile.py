import hashlib,json,pathlib,sys
binary,symbols,output=sys.argv[1:]
addresses={line.split()[2]:int(line.split()[0],16) for line in pathlib.Path(symbols).read_text().splitlines() if len(line.split())==3}
base=addresses['probe'];offset=addresses['csr_loop']-base;branch=addresses['csr_backedge']-base;end=addresses['csr_exit']-base;enter=addresses['csr_enter']-base
N=65;I=sum(range(1,N+1));longs=list(range(17,N+1));P=sum((n-1)//4*4 for n in longs)
counts=dict(entries=N,iterations=I,prefetch_iterations=P,plain_iterations=I-P,eligible_entries=len(longs),odd_long_entries=0,local_low=0,local_high=63)
counts.update({'long_tail_'+str(k):sum((n-1)%4+1==k for n in longs) for k in range(1,5)})
profile=dict(schema='bolt-group-u4-d0-m16-h2-v1',single_threaded_training=True,source_sha256=hashlib.sha256(pathlib.Path(binary).read_bytes()).hexdigest(),distance=0,unroll=4,loops=[dict(function='probe',offset=offset,selected=True,arithmetic='mul-add-separate',counts=counts)])
pathlib.Path(output+'.json').write_text(json.dumps(profile))
pathlib.Path(output+'.fdata').write_text(f'0 [unknown] 0 1 probe 0 0 {N}\n1 probe {enter:x} 1 probe {offset:x} 0 {N}\n1 probe {branch:x} 1 probe {offset:x} 0 {I-N}\n1 probe {branch:x} 1 probe {end:x} 0 {N}\n')
