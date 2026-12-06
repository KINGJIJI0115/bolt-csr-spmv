"""Pre-registered short-tail experiment. No selection uses validation samples."""
import argparse, hashlib, json, math, pathlib, random, statistics, subprocess, time
import calibration as c

NAMES = ('bcsstk17', 'bcsstk28', 's1rmt3m1', 'bcsstk34', 'bcsstk35', 's2rmq4m1')
VARIANTS = ('original', 'pgo', 'old', 'tail', 'dispatch')

def passes(data, candidate, base, gain, lower):
    return all(data[s][candidate][base]['gain_pct'] >= gain and
               data[s][candidate][base]['ci95'][0] > lower for s in ('a', 'b'))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,required=True)
    ap.add_argument('--out',type=pathlib.Path,required=True);ap.add_argument('--cpu',type=int,default=2)
    a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    protocol=dict(c.POLICY, target_seconds=.15, matrices=NAMES, variants=VARIANTS,
                  compare='dispatch vs v1.2 frozen selection AND fixed tail; both calibration gates 1/.5%, third lower>0')
    protocol.update(binary_sha256={v:c.sha(a.root/'bin'/v) for v in VARIANTS},
                    matrices_sha256={n:c.sha(a.root/'data'/(n+'.csr')) for n in NAMES})
    (a.out/'protocol.json').write_text(json.dumps(protocol,indent=2))
    (a.out/'environment.txt').write_text(subprocess.check_output(['lscpu'],text=True)+'\n'+subprocess.check_output(['uptime'],text=True))
    def execute(v,n,reps,seed):
        return json.loads(subprocess.check_output(['taskset','-c',str(a.cpu),str(a.root/'bin'/v),str(a.root/'data'/(n+'.csr')),str(reps),str(seed)],text=True))
    results={};frozen={};start=time.perf_counter()
    for stage,seed in c.POLICY['stage_seeds'].items():
        for n in NAMES:
            probe=statistics.median(execute('pgo',n,1,seed)['seconds'] for _ in range(3))
            reps=min(30000,max(2,math.ceil(.15/probe)));records=[]
            for i in range(12):
                order=list(VARIANTS);random.Random(seed+977*i).shuffle(order)
                outputs={v:execute(v,n,reps,seed) for v in order}
                assert len({r['output_hash'] for r in outputs.values()})==1,n
                records.append(dict(round=i,order=order,outputs=outputs))
            paired={v:{b:c.stats([r['outputs'][v]['seconds']/r['outputs'][b]['seconds'] for r in records]) for b in VARIANTS if b!=v} for v in VARIANTS}
            for v in VARIANTS:paired[v][v]={'gain_pct':0.,'ci95':[0.,0.]}
            paired.update(records=records,reps=reps);results.setdefault(n,{})[stage]=paired
            if stage=='b':
                baseline=c.choose(results[n],c.structural_screen(a.root/'data'/(n+'.csr'))['eligible'])['new_policy']
                chosen=all(passes(results[n],'dispatch',b,*thresholds) for b,thresholds in [(baseline,(1.,.5)),('tail',(1.,.5)),('pgo',(2.,1.))])
                frozen[n]={'v12':baseline,'new':'dispatch' if chosen else baseline}
            (a.out/'results.json').write_text(json.dumps(results,indent=2))
            print(stage,n,'dispatch/tail',round(paired['dispatch']['tail']['gain_pct'],3),'dispatch/pgo',round(paired['dispatch']['pgo']['gain_pct'],3),flush=True)
        if stage=='b':(a.out/'frozen.json').write_text(json.dumps(frozen,indent=2))
    summary={}
    for n,d in frozen.items():
        val=results[n]['validation'];admitted=d['new']=='dispatch'
        ok=admitted and all(val['dispatch'][b]['ci95'][0]>0 for b in (d['v12'],'tail','pgo'))
        summary[n]=dict(d,admitted=admitted,passed=ok,dispatch_vs_tail=val['dispatch']['tail'],dispatch_vs_v12=val['dispatch'][d['v12']])
    (a.out/'summary.json').write_text(json.dumps(dict(matrices=summary,wall_seconds=time.perf_counter()-start),indent=2))
    print(json.dumps(summary,indent=2),flush=True)
if __name__=='__main__':main()
