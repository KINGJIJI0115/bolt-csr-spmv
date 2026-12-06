from common import *
import gzip,shutil,time
D=P/'v1.3-candidate-20261206/delivery/bolt-csr-spmv-v1.3.0'
path=D/'bolt-csr-spmv-v1.3.0.docker.tar.gz';assert not path.exists()
with path.open('wb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',compresslevel=6,mtime=0) as stream:
    process=subprocess.Popen(['docker','save','bolt-csr-spmv:1.3.0','bolt-modulo-course:20261105-v3'],stdout=subprocess.PIPE)
    shutil.copyfileobj(process.stdout,stream,length=1024*1024)
    assert process.wait()==0
record={'image':'bolt-csr-spmv:1.3.0','image_id':subprocess.check_output(['docker','image','inspect','bolt-csr-spmv:1.3.0','--format','{{.Id}}'],text=True).strip(),
        'archive':path.name,'archive_bytes':path.stat().st_size,'archive_sha256':sha(path),
        'included_base':'bolt-modulo-course:20261105-v3','platform':'linux/amd64'}
(D/'docker-manifest.json').write_text(json.dumps(record,indent=2));print(json.dumps(record,indent=2),flush=True)
