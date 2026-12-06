from common import *
import shutil,time
D=P/'v1.3-candidate-20261206/delivery/bolt-csr-spmv-v1.3.0'
shutil.copy2(E/'scripts/offline_cost.py',D/'scripts/offline_cost.py')
manifest=json.loads((D/'content-manifest.json').read_text());manifest['scripts/offline_cost.py']=sha(D/'scripts/offline_cost.py')
(D/'content-manifest.json').write_text(json.dumps(manifest,indent=2))
result=E/'evidence/container';result.mkdir(exist_ok=False)
tag='bolt-csr-spmv:1.3.0'
run(['docker','build','--network=none','--pull=false','-t',tag,D],result/'build.log')
image=json.loads(subprocess.check_output(['docker','image','inspect',tag],text=True))[0]
(result/'image.json').write_text(json.dumps({'id':image['Id'],'created':image['Created'],'size':image['Size'],'tag':tag},indent=2))
base=['docker','run','--rm','--network=none','--hostname','bolt-csr-v13','--cpuset-cpus','2','-v',str(result)+':/output',tag]
start=time.perf_counter()
for name,args in [('cold',['calibrate','--out','/output/cold','--cache','/output/cache','--cpu','2']),
                  ('warm',['calibrate','--out','/output/warm','--cache','/output/cache','--cpu','2']),
                  ('selected',['run-selected','--cache','/output/cache','--cpu','2','--matrix','/opt/csr-course/data/bcsstk26.csr','--reps','100'])]:
    with (result/(name+'.log')).open('w') as log:
        process=subprocess.run(base+args,stdout=log,stderr=subprocess.STDOUT)
    print(name,'exit',process.returncode,flush=True)
    if process.returncode:raise RuntimeError('Container phase failed: '+name)
summary={'network':'none','image_id':image['Id'],'default_flow_passed':True,'wall_seconds':time.perf_counter()-start}
warm=json.loads((result/'warm/calibration/summary.json').read_text())
assert all(r['hit'] for r in warm['cache'].values())
summary.update(cache_hits=len(warm['cache']),warm_calibration_seconds=warm['wall_seconds'])
(result/'acceptance.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
