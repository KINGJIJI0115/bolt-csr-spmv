from common import *
import time,os
start=time.monotonic()
while not (E/'evidence/e2e-local/summary.json').exists():
    if time.monotonic()-start>7200:raise RuntimeError('Timed experiment did not finish')
    time.sleep(5)
with (E/'evidence/check-bolt.log').open('w') as log:
    result=subprocess.run(['ninja','-C',str(R/'check-build'),'check-bolt'],stdout=log,stderr=subprocess.STDOUT)
print('ninja check-bolt exit',result.returncode,flush=True)
print((E/'evidence/check-bolt.log').read_text()[-3500:],flush=True)
raise SystemExit(result.returncode)
