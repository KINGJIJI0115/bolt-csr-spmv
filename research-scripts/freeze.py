import hashlib,json,pathlib,struct,tarfile
from datetime import datetime,timezone
import numpy as np
from scipy.io import mmread

E=pathlib.Path(__file__).resolve().parents[1]
P=E.parent
V=P/'v1.2-candidate-20261205/delivery/bolt-csr-spmv-v1.2.0-rc1'
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
assert not (E/'evidence/freeze.json').exists()
baseline={}
for line in (V/'SHA256SUMS.txt').read_text().splitlines():
    h,n=line.split('  ',1)
    assert sha(V/n)==h,n
    baseline[n]=h
baseline['SHA256SUMS.txt']=sha(V/'SHA256SUMS.txt')
save(E/'evidence/v12-baseline-sha256.json',baseline)
records=[]
for name,spd in [('bcsstk19',True),('bcsstk22',True),('bcsstk26',True),('bcsstk32',False),('bcsstk33',False)]:
    archive=E/'holdout'/(name+'.tar.gz')
    with tarfile.open(archive) as t:
        members=[m for m in t.getmembers() if m.name.endswith('/'+name+'.mtx')]
        assert len(members)==1
        a=mmread(t.extractfile(members[0])).tocsr().astype(np.float64)
    a.sum_duplicates();a.sort_indices()
    path=E/'holdout'/(name+'.csr')
    with path.open('wb') as f:
        f.write(struct.pack('<4Q',0x3152434454455354,*a.shape,a.nnz))
        f.write(a.indptr.astype('<u8').tobytes());f.write(a.indices.astype('<u4').tobytes());f.write(a.data.astype('<f8').tobytes())
    assert (a-a.T).nnz==0,name
    records.append({'name':name,'group':'HB','source':'https://sparse.tamu.edu/HB/'+name,
        'download':'https://sparse.tamu.edu/MM/HB/'+name+'.tar.gz','source_positive_definite':spd,
        'solver_eligible':spd,'rows':int(a.shape[0]),'nnz':int(a.nnz),
        'archive_sha256':sha(archive),'csr_sha256':sha(path)})
save(E/'holdout/frozen-manifest.json',{'frozen_utc':datetime.now(timezone.utc).isoformat(),
    'purpose':'Independent verification; no tuning or training on these matrices.',
    'historical_search':'No exact name occurrences in prior project md/json/py for these five matrices before registration.',
    'conversion':'scipy.mmread -> CSR float64, sum_duplicates, sort_indices, explicit zeros preserved; pattern matrices use supplied unit values.',
    'policy':'Keep every registered matrix including nonprofitable cases. bcsstk32/33 are pattern matrices, not SPD and excluded from CG/PCG.',
    'matrices':records})
distributions=[]
for path in sorted((V/'data').rglob('*.csr')):
    with path.open('rb') as f:
        _,nr,nc,nz=struct.unpack('<4Q',f.read(32));rp=np.frombuffer(f.read((nr+1)*8),dtype='<u8')
    lengths=np.diff(rp);long=lengths[lengths>16];tails=(long-1)%4+1
    distributions.append({'matrix':path.stem,'rows':nr,'nnz':nz,'long_rows':len(long),
                          'tail_counts':[int(np.sum(tails==k)) for k in range(1,5)],'sha256':sha(path)})
save(E/'evidence/tail-distributions.json',distributions)
save(E/'evidence/freeze.json',{'created_utc':datetime.now(timezone.utc).isoformat(),
    'plan_sha256':sha(E/'实施计划快照.md'),'v12_commit':'59990ecad7f35fb096cb0eef8de69ace129a5274',
    'llvm_base':'37a8dd4eb2d22ffe4ed1f71b3f0b5aa6df7c7820','baseline_files':len(baseline),
    'independent_manifest_sha256':sha(E/'holdout/frozen-manifest.json'),
    'development':['bcsstk17','bcsstk28','s1rmt3m1','bcsstk34','bcsstk35','s2rmq4m1'],
    'pilot':{'rounds':12,'target_seconds':.15,'seeds':{'a':86028121,'b':104395301,'validation':122949829},
             'bootstrap':4000,'incremental_gate':[1.,.5],'baseline_gate':[2.,1.],
             'validation':'CI lower > 0 vs frozen v12 policy and pgo; freeze after b, never reselect on validation'},
    'published_v12_zip_sha256':sha(P/'v1.2-candidate-20261205/release-assets/bolt-csr-spmv-v1.2.0-rc1-complete.zip')})
print('Frozen v1.2:',len(baseline),'files; independent matrices:',[x['name'] for x in records])
