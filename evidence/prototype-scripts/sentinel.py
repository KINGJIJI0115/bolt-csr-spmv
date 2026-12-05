from common import *
case=R/'rounding-sentinel'
compile_program(case,E/'src/rounding-sentinel.c')
expected=json.loads(run([case/'original'],case/'original-run.log'))
train_and_rewrite(case)
for variant in ('pgo','grouped','tail'):
    assert json.loads(run([case/variant],case/(variant+'-run.log')))==expected
(E/'evidence/rounding-sentinel.json').write_text(json.dumps(expected,indent=2))
print(json.dumps(expected),flush=True)
