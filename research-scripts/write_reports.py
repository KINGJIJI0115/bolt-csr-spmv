from common import *
import math,statistics,shutil
D=P/'v1.3-candidate-20261206/delivery/bolt-csr-spmv-v1.3.0'
def read(name):return json.loads((E/'evidence'/name).read_text())
def percent(x):return f'{x:.2f}%'
def metric(m):return f"{m['gain_pct']:.2f}% [{m['ci95'][0]:.2f}, {m['ci95'][1]:.2f}]"
def chosen(d):return '基线（同一程序）' if d['new_policy']=='pgo' else d['new_policy']+'：'+metric(d['validation_vs_pgo'])
full={h:read('full-'+h+'/summary.json') for h in ('local','server')}
e2e={h:read('e2e-'+h+'/summary.json') for h in ('local','server')}
assert all(x['status']=='validated' for x in [*full.values(),*e2e.values()])
out=['# 双机 SpMV 实验结果\n','本表只统计 SpMV 计算区间。百分比表示相对常规 BOLT 的耗时降低，方括号为配对 95% 区间。所有选择在第三批之前冻结。\n',
     '| 项目 | 本机 Core Ultra 9 275HX | 服务器 Xeon Gold 6133 |','|---|---:|---:|']
counts={}
for h in full:
    decisions=full[h]['decisions'];selected=[d for d in decisions.values() if d['new_policy']!='pgo']
    counts[h]=dict(old=sum(d['v12_policy']!='pgo' for d in decisions.values()),new=len(selected),low=min(d['validation_vs_pgo']['gain_pct'] for d in selected),high=max(d['validation_vs_pgo']['gain_pct'] for d in selected))
out += [f"| 同批数据应用 v1.2 选择规则 | {counts['local']['old']} / 28 | {counts['server']['old']} / 28 |",
        f"| v1.3 分级校准 | {counts['local']['new']} / 28 | {counts['server']['new']} / 28 |",
        f"| 已选优化耗时降低范围 | {percent(counts['local']['low'])}～{percent(counts['local']['high'])} | {percent(counts['server']['low'])}～{percent(counts['server']['high'])} |",
        '| 独立复查 | 全部通过 | 全部通过 |\n',
        '这里的 v1.2 对照是在同一批测量上执行旧选择规则，排除了不同日期测量波动对版本比较的影响。发布过的 v1.2 原始实验仍完整保留。原有结构范围内的选择规则相同，本版的新增贡献来自扩展组。\n',
        '## 新增启用的负载\n','| 矩阵 | 本机 | 服务器 |','|---|---|---|']
for n in sorted(set(full['local']['added']+full['server']['added'])):
    out.append('| '+n+' | '+' | '.join(chosen(full[h]['decisions'][n]) for h in full)+' |')
out += ['\n`bcsstk26` 的行长中位数为 15，超过 16 个元素的行占 42.61%，输入向量约 15 KiB。旧结构阈值会将其排除，新流程通过双机实测保留了收益。`bcsstk33` 为来源文件中的 pattern 数据，按单位非零值转换，检验的是实际稀疏结构上的访问模式。\n',
        '## 全部 28 个矩阵\n','| 矩阵 | 数据分组 | 本机最终选择及收益 | 服务器最终选择及收益 |','|---|---|---|---|']
holdout=set(('bcsstk19','bcsstk22','bcsstk26','bcsstk32','bcsstk33'))
for n in sorted(full['local']['decisions']):
    out.append(f"| {n} | {'本轮独立' if n in holdout else '已有回归'} | "+' | '.join(chosen(full[h]['decisions'][n]) for h in full)+' |')
out += ['\n保留基线表示直接使用同一个 `pgo` 可执行文件，优化增量为零。所有固定候选的收益和回退都保存在逐矩阵 JSON 的 `stages` 中，未选中的测量没有删去。\n',
        '## 选择成本与缓存\n','| 机器 | 首次 28 矩阵选择流程 | 28 项缓存命中 | 耗时降低 |','|---|---:|---:|---:|']
cost={h:read('cost-'+h+'/summary.json') for h in full}
for h,label in [('local','本机'),('server','服务器')]:
    cold=full[h]['wall_seconds'];warm=cost[h]['cache_hit_full_cohort_seconds']
    out.append(f'| {label} | {cold:.2f} s | {warm:.2f} s | {100*(1-warm/cold):.2f}% |')
out += ['\n上述时间包括指纹、数据检查、记录读取及选择，首次还包括三批实测。它们是选择阶段开销，不是 SpMV 执行时间；默认入口另外执行文件校验和正确性验证。缓存用于默认 SpMV 流程，完整求解器实验单独保存选择与原始记录。\n',
        '旧版默认验收已对结构排除项保留固定候选诊断，因此本版在原 23 个矩阵上使用相同的测量预算，将扩展组测量纳入正式决策。新增 5 个矩阵的测试属于本轮独立验证。\n',
        '原始记录：[本机](../evidence/full-local/summary.json)、[服务器](../evidence/full-server/summary.json)、[本机缓存](../evidence/cost-local/summary.json)、[服务器缓存](../evidence/cost-server/summary.json)。\n']
(D/'docs/双机实验结果.md').write_text('\n'.join(out))

out=['# 完整 PCG 程序的端到端实验\n',
     '正式性能表对应保留独立 `spmv` 函数的默认 GCC `-O3` 构建。主指标是进程启动至退出的墙钟耗时，包含文件读取、准备、右端项生成、求解和输出。每个配置经历两批校准和第三批独立复查，各 12 轮。\n',
     '| 矩阵 | 一次处理的右端项数 | 本机最终选择及耗时降低 | 服务器最终选择及耗时降低 |','|---|---:|---|---|']
for key in e2e['local']['decisions']:
    name,rhs=key.split('-rhs')
    out.append(f'| {name} | {rhs} | '+' | '.join(chosen(e2e[h]['decisions'][key]) for h in e2e)+' |')
out+=['\n百分比相对同一完整程序的常规 BOLT 版本。两台机器全部选中项通过第三批复查。`bcsstk22` 在两种右端项配置下均保留基线；第三批中某个固定候选即使出现正收益，也不改变之前冻结的选择。\n',
      'v1.2 工具与本版工具对这个新求解器生成的默认候选代码段相同。本版的贡献是验证既有核心变换在完整求解器中的效果，以及让旧结构范围外的程序负载进入目标机校准；本表不把这些总收益全部归为新代码生成的增量。\n',
      '## 原始 O3、常规 BOLT 与最终程序的实际时间\n',
      '| 机器 | 配置 | 原始 O3 / ms | 常规 BOLT / ms | 最终程序 / ms | 最终程序相对 O3 |','|---|---|---:|---:|---:|---:|']
raw={h:read('e2e-'+h+'/results.json') for h in e2e}
for h,label in [('local','本机'),('server','服务器')]:
    for key,d in e2e[h]['decisions'].items():
        v=d['new_policy'];records=raw[h][key]['validation']['records']
        times={x:statistics.median(r['outputs'][x]['process_wall_seconds'] for r in records)*1000 for x in ('original','pgo',v)}
        m=raw[h][key]['validation'][v]['original']
        out.append(f"| {label} | {key} | {times['original']:.3f} | {times['pgo']:.3f} | {times[v]:.3f} | {percent(m['gain_pct'])} |")
out+=['\n时间列为中位数，收益列按配对几何平均耗时比计算。原始 O3 的对照同时包含常规 BOLT 和本项目变换的影响。\n',
      '## 数值结果与内联边界\n','| 矩阵 | PCG 迭代次数（种子 61331） | 最终真实相对残差 |','|---|---:|---:|']
correct={h:read('e2e-'+h+'/correctness.json') for h in e2e}
assert correct['local']==correct['server']
for n,r in correct['local']['noinline'].items():
    s=r['signature'];assert s['converged']==1
    out.append(f"| {n} | {s['iterations']} | {s['relative_true_residual']:.5e} |")
out+=['\n两种编译形式、每种四个候选的完整解向量 SHA-256 和残差轨迹 SHA-256 均相同，两台机器的结果也相同。CG 补充检查使用 `bcsstk14` 和 `bcsstk22`，同样达到真实残差阈值，并保持各候选的迭代轨迹一致。\n',
      '独立函数构建的训练只命中 `spmv`，训练记录为 789222 次行入口。默认内联构建中仍存在一个未调用的 `spmv` 符号，其训练计数为零；实际内联代码未被选中，`old`、`tail` 与 `pgo` 的可执行代码段完全相同。该构建作为保持基线的边界案例。\n',
      '## SpMV 占比与 Amdahl 估算\n',
      '以下来自单独的诊断运行，主性能实验关闭细粒度计时。SpMV 在求解区间的占比乘以主实验中求解区间占进程墙钟的比例，得到进程时间中的估算占比 f；再乘以诊断测得的 SpMV 耗时降低 g，得到端到端估算 f×g。\n',
      '| 机器 | 配置 | SpMV 占求解时间 | 估算进程占比 f | 诊断 SpMV 降耗 g | Amdahl 估算 | 实测进程降耗 |','|---|---|---:|---:|---:|---:|---:|']
attribution={h:read('attribution-'+h+'/results.json') for h in e2e}
for h,label in [('local','本机'),('server','服务器')]:
    for key in ('bcsstk14-rhs4','bcsstk26-rhs4'):
        r=attribution[h][key]
        out.append(f"| {label} | {key} | {percent(100*r['spmv_fraction_of_solve'])} | {percent(100*r['estimated_spmv_fraction_of_process'])} | {percent(r['diagnostic_spmv_gain_pct'])} | {percent(r['amdahl_estimate_process_gain_pct'])} | {percent(r['measured_process_gain_pct'])} |")
out+=['\n全部配置的诊断原始值与将 SpMV 时间降为零时的理论降耗上限保存在 `attribution-*/results.json`。\n',
      '## 多右端项摊销\n',
      '在矩阵保持不变时，可重复使用已经生成的程序。下表将实际分支训练、行长训练、两种候选改写，以及该配置三批校准与复查的时间计入一次性成本。每右端项节省时间按第三批配对收益与基线进程时间估计，摊销次数向上取整。\n',
      '| 机器 | 配置 | 一次训练与改写 / s | 本配置校准与复查 / s | 每右端项节省 / ms | 覆盖一次性成本所需右端项数 |','|---|---|---:|---:|---:|---:|']
amortization={}
for h,label in [('local','本机'),('server','服务器')]:
    amortization[h]={}
    for key,d in e2e[h]['decisions'].items():
        if d['new_policy']=='pgo':continue
        records=raw[h][key]['validation']['records'];rhs=int(key.split('-rhs')[1])
        saving=statistics.median(r['outputs']['pgo']['process_wall_seconds'] for r in records)*d['validation_vs_pgo']['gain_pct']/100/rhs
        cal=sum(raw[h][key][s]['wall_seconds'] for s in ('a','b','validation'))
        offline=cost[h]['training_and_rewrite_seconds'];count=math.ceil((offline+cal)/saving)
        amortization[h][key]={'training_rewrite_seconds':offline,'calibration_and_review_seconds':cal,'saving_seconds_per_rhs':saving,'break_even_rhs':count}
        if key in ('bcsstk14-rhs4','bcsstk26-rhs4'):
            out.append(f'| {label} | {key} | {offline:.3f} | {cal:.3f} | {saving*1000:.3f} | {count} |')
(E/'evidence/amortization.json').write_text(json.dumps(amortization,indent=2))
out+=['\n这说明校准适合固定矩阵重复求解的情形。一次或少量求解直接使用原程序或常规 BOLT，选择与验证的成本应在应用场景中单独计算。CG/PCG 实验的选择记录与默认 SpMV 缓存分开保存。\n',
      '原始数据：[本机](../evidence/e2e-local/summary.json)、[服务器](../evidence/e2e-server/summary.json)、[摊销计算](../evidence/amortization.json)、[识别边界及 v1.2 代码段核对](../evidence/additional-safety.json)。\n',
      '补充说明：诊断计时会引入调用开销，Amdahl 表用于解释 SpMV 占比与应用收益的关系，正式结论使用独立墙钟实验。时间和摊销次数对应本次机器与任务规模。\n']
(D/'docs/端到端实验.md').write_text('\n'.join(out))
shutil.copy2(E/'设计文档正文.md',D/'设计文档.md')
print('Generated both-host tables, correctness comparison and amortization records')
