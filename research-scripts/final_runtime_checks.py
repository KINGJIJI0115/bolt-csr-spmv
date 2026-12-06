from common import *
import gzip,shutil,time,os
D=P/'v1.3-candidate-20261206/delivery/bolt-csr-spmv-v1.3.0';out=E/'evidence/final-runtime';out.mkdir(exist_ok=False)
process=subprocess.Popen(['docker','load'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
with gzip.open(D/'bolt-csr-spmv-v1.3.0.docker.tar.gz','rb') as stream:shutil.copyfileobj(stream,process.stdin,length=1024*1024)
process.stdin.close();log=process.stdout.read();assert process.wait()==0
(out/'image-load.log').write_bytes(log)
expected=json.loads((D/'docker-manifest.json').read_text())['image_id']
actual=subprocess.check_output(['docker','image','inspect','bolt-csr-spmv:1.3.0','--format','{{.Id}}'],text=True).strip();assert actual==expected
code="import sys,pathlib;sys.path.insert(0,'/opt/csr-course/scripts');from end_to_end import correct;p=pathlib.Path('/output/solver-correctness');p.mkdir();correct(pathlib.Path('/opt/csr-course'),p,2)"
base=['docker','run','--rm','--network=none','--hostname','bolt-csr-v13','--cpuset-cpus','2','-v',str(out)+':/output','--entrypoint','python3','bolt-csr-spmv:1.3.0']
run(base+['-c',code],out/'solver-correctness.log')
native=json.loads((E/'evidence/e2e-local/correctness.json').read_text());container=json.loads((out/'solver-correctness/correctness.json').read_text());server=json.loads((E/'evidence/e2e-server/correctness.json').read_text());assert native==container==server
# Run the original acceptance-rule tests against the retained acceptance module.
tests=out/'unit-sources';tests.mkdir()
shutil.copy2(V/'scripts/test_acceptance.py',tests/'test_acceptance.py')
env=dict(os.environ,PYTHONPATH=str(D/'scripts'),PYTHONDONTWRITEBYTECODE='1')
with (out/'acceptance-unit.log').open('w') as stream:
    process=subprocess.run(['python3','-m','unittest','discover','-s',str(tests),'-v'],stdout=stream,stderr=subprocess.STDOUT,env=env)
assert process.returncode==0
with (out/'workflow-unit.log').open('w') as stream:
    process=subprocess.run(['python3','-m','unittest','discover','-s',str(D/'scripts'),'-p','test_workflow_v13.py','-v'],stdout=stream,stderr=subprocess.STDOUT,env=env)
assert process.returncode==0
report={'docker_archive_reloaded':True,'image_id':actual,'solver_correctness_matches_both_native_hosts':True,'acceptance_unit_exit':0,'workflow_unit_exit':0}
(out/'summary.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
