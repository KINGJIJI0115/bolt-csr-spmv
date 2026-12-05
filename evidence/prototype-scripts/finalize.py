from common import *
import shutil
import tarfile
from datetime import datetime,timezone

S=E/'evidence/server'
S.mkdir(exist_ok=False)
with tarfile.open(E/'evidence/server-pilot-evidence.tar.gz') as archive:
    # The archive contains only our named results; check paths before extraction.
    for member in archive.getmembers():
        target=(S/member.name).resolve()
        assert target.is_relative_to(S.resolve()) and not member.issym() and not member.islnk()
    archive.extractall(S)
local=json.loads((E/'evidence/local-pilot/evaluation.json').read_text())
server=json.loads((S/'pilot/evaluation.json').read_text())
local_results=json.loads((E/'evidence/local-pilot/results.json').read_text())
server_results=json.loads((S/'pilot/results.json').read_text())
assert set(local)==set(server)
for where,results in [('local',local),('server',server)]:
    assert all(not row['needs_review'] for row in results.values())
    frozen_path=E/'evidence/local-pilot/frozen-decisions.json' if where=='local' else S/'pilot/frozen-decisions.json'
    frozen=json.loads(frozen_path.read_text())
    assert all(results[n]['new_policy']==frozen[n]['new_policy'] for n in results)
for n,digest in json.loads((E.parent/'evidence/baseline-sha256.json').read_text()).items():
    assert sha(F.parent/n)==digest,n
holdout=E.parent/'holdout'
assert sha(holdout/'frozen-manifest.json')==(holdout/'frozen-manifest.sha256').read_text().split()[0]
for matrix in json.loads((holdout/'frozen-manifest.json').read_text())['matrices']:
    assert sha(holdout/(matrix['name']+'.csr'))==matrix['csr_sha256']
correctness=json.loads((E/'evidence/correctness.json').read_text())
assert correctness['tool_sha256']==sha(TOOL)
artifacts=E/'artifacts';artifacts.mkdir(exist_ok=False)
shutil.copy2(TOOL,artifacts/'llvm-bolt')
for directory in ('O2','O3','guard','fp','rounding-sentinel','negative','non-target'):
    shutil.copytree(R/directory,artifacts/directory)
labels={'old':'新非融合 4× 分组','tail':'新非融合分组＋短尾','pgo':'常规 BOLT'}
table=[];raw=[];net=[]
def fmt(metric):
    return f"{metric['gain_pct']:.2f}% [{metric['ci95'][0]:.2f}, {metric['ci95'][1]:.2f}]"
for n in local:
    cols=[];o3=[]
    for evaluation,results in [(local,local_results),(server,server_results)]:
        row=evaluation[n];selected=row['new_policy']
        gain='0%（采用基线）' if selected=='pgo' else fmt(row['validation_vs_pgo'])
        cols += [labels[selected],gain]
        o3.append(fmt(results[n]['validation'][selected]['original']))
    table.append('| '+n+' | '+' | '.join(cols)+' |')
    net.append('| '+n+' | '+' | '.join(o3)+' |')
    raw.append('| '+n+' | '+' | '.join(fmt(results[n]['validation'][v]['pgo']) for results in (local_results,server_results) for v in ('old','tail'))+' |')
text=f'''# 非融合乘加原型：两机小规模验证结果

日期：2026 年 12 月 5 日

**这个方向已经出现可复查的收益，值得继续。** 本轮实现了 GCC 默认标量乘法＋加法循环的识别与改写，完成了两种编译级别的正确性验证和两台机器的小规模性能测试。已发布的 v1.1.0 保持原样。

三角网格类的三个试验矩阵在两台机器上都通过校准与第三批复查。本机最终选用分组加短尾，耗时降低 6.34%～7.30%；服务器最终选用分组，耗时降低 7.08%～7.80%。这些数值均相对相同非融合程序经过常规 BOLT 的版本。

## 1. 与 v1.1 的关系

本轮新增的目标是 GCC 11 默认 `-O2/-O3` 编译出的 `mulsd + addsd` 循环。v1.1 对这些产物没有应用项目循环优化，可执行节与常规 BOLT 相同。因此这里相对常规 BOLT 的收益，也就是在**同一非融合编译产物上**相对 v1.1 的新增收益。

现有 FMA 程序继续生成与 v1.1 相同的可执行节。这次扩大的是能受益的编译产物，不能把下表的数字解释为旧 FMA 交付程序又加速了相同幅度。

## 2. 实现和正确性

- 新增 BOLT 开关 `--grouped-scalar-mul-add`，默认关闭。
- 训练与改写共享 `ScalarLoopShape`；既有 FMA 与新非融合形式使用同一套角色、别名、CFI 和暂存寄存器检查。
- 保持原乘法、加法的执行顺序和分别舍入，不引入 FMA 合并或浮点重结合。
- GCC `-O2`、`-O3` 各自重新编译、采集 Profile 并绑定输入哈希；各自的 19 个矩阵在五种程序之间完整输出一致。服务器也重复通过这些正确性检查。
- 4097 种边界行长、空行、空矩阵、32 组浮点与异常标志检查通过。
- 196 个融合与非融合结果不同的用例，全部保留非融合结果。
- 3 个识别正例、9 个安全拒绝负例、4 个 Profile／开关错误请求通过；3 个非目标程序的可执行节和输出保持一致。
- 原 FMA `pgo/old/tail` 可执行节与冻结 v1.1 逐字节一致。

详细机制、暂存寄存器返回边界的值保持说明和控制命令见 [设计与安全说明](设计与安全说明.md)。

## 3. 实验协议

性能测试固定使用原开发集中的 6 个矩阵：3 个结构工程矩阵、3 个三角网格矩阵。两机使用相同的 `-O3` 内核二进制，各自校准，测试原程序、常规 BOLT、新分组、新分组加短尾四路。v1.1 与常规 BOLT 的可执行节相同，已在计时前检查。

每个矩阵每批随机交错 12 轮，目标单次计算时间 0.15 秒。两批校准后冻结选择，第三批只复查。原有结构门槛、启用收益门槛和第三批全量复查规则保持不变，两机最终状态均为 `validated`。

本机为 Intel Core Ultra 9 275HX，WSL 2；服务器为 Intel Xeon Gold 6133。均绑定 CPU 2，服务器启动前检查了 CPU 2 及同核线程 CPU 42。服务器另有计算任务，但不在这两个逻辑 CPU 上；没有停止或修改其他人的进程。

下表全部是**耗时降低百分比**，方括号内为 95% 区间。

## 4. 冻结选择的最终收益

| 矩阵 | 本机选择 | 本机相对常规 BOLT／v1.1 | 服务器选择 | 服务器相对常规 BOLT／v1.1 |
|---|---|---|---|---|
{chr(10).join(table)}

服务器上三个结构工程矩阵没有同时通过前两批门槛，因此继续使用常规 BOLT。即便其中部分候选在第三批出现正收益，也没有据此改变选择。

## 5. 固定候选的全部第三批结果

下面保留所有候选的结果，包括最终没有启用的版本，便于区分机器差异与自动选择的作用。

| 矩阵 | 本机分组 | 本机分组＋短尾 | 服务器分组 | 服务器分组＋短尾 |
|---|---|---|---|---|
{chr(10).join(raw)}

## 6. 相对原始 `-O3` 的净变化

这张表比较“最终选择的程序”和“相同内核的原始 `-O3` 程序”，包括常规 BOLT 带来的变化。它仍测量 SpMV 计算区间，不是端到端读取、转换或求解器测试。

| 矩阵 | 本机最终选择相对原始 `-O3` | 服务器最终选择相对原始 `-O3` |
|---|---|---|
{chr(10).join(net)}

## 7. 接下来做什么

建议继续这个方向，先把原 19 个矩阵的完整性能回归和默认校准流程接通，再冻结候选，使用已经预注册的 4 个新矩阵完成独立验证。未进入本轮性能实验的矩阵也全部保留，不按结果删选。

达到独立验证要求后，再把新开关、Profile 收集、默认自动校准、固定审查入口、patch、Docker 和报告统一整理。当前只形成可运行的原型和证据，未替换 v1.1，也未发布新版本。

## 8. 文件入口

- [新增代码 patch（基于 v1.1）](mul-add-on-v1.1.patch)
- [BOLT 工具原型](artifacts/llvm-bolt)
- [共享识别器和改写代码](src/ExperimentalGroupedFmaLoop.h)
- [构建脚本](scripts/build.py)
- [正确性脚本](scripts/validate.py)
- [本机性能协议和原始记录](evidence/local-pilot/results.json)
- [服务器性能协议和原始记录](evidence/server/pilot/results.json)
- [本机最终状态](evidence/local-pilot/status.json)
- [服务器最终状态](evidence/server/pilot/status.json)
- [两机完整正确性证据](evidence/correctness.json)；[服务器复核](evidence/server/correctness.json)

补充：这是 6 个既有矩阵上的两机小规模验证，4 个独立矩阵尚未使用，不能替代最终独立验收。没有把不同编译器或融合／非融合程序之间的性能差异算成优化收益；`-O2` 本轮完成正确性验证，性能表仅对应 `-O3`。结构工程负载的机器差异较大，后续继续按目标机器校准，而不保证所有机器使用同一候选。当前仅覆盖已列出的标量循环形式。
'''
(E/'两机小规模验证结果.md').write_text(text)
(E/'README.md').write_text('''# 非融合标量乘加循环原型

先阅读 [两机小规模验证结果](两机小规模验证结果.md) 和 [设计与安全说明](设计与安全说明.md)。这是 v1.2 的独立开发原型，已发布 v1.1.0 不变。

`src/` 为实现，`scripts/` 为构建与实验脚本，`artifacts/` 保存实际工具、编译产物、Profile 和测试日志，`evidence/` 保存两机结果。`server-pilot.tar.gz` 包含本轮服务器运行所需程序、19 个原有矩阵和脚本。

归档中的脚本使用实验路径；课程交付版的便携入口和 Docker 将在独立验证完成后整理。当前不作为新的 Release 发布包。
''')
freeze={'time_utc':datetime.now(timezone.utc).isoformat(),'tool_sha256':sha(TOOL),
        'local_status':json.loads((E/'evidence/local-pilot/status.json').read_text()),
        'server_status':json.loads((S/'pilot/status.json').read_text()),
        'published_v11_unchanged':True,'holdout_files_unchanged':True,'holdouts_used_for_performance':False}
(E/'evidence/prototype-freeze.json').write_text(json.dumps(freeze,indent=2))
manifest={str(p.relative_to(E)):sha(p) for p in sorted(E.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='PROTOTYPE-SHA256SUMS.txt'}
(E/'PROTOTYPE-SHA256SUMS.txt').write_text(''.join(digest+'  '+name+'\n' for name,digest in manifest.items()))
print('Archived',len(manifest),'files; frozen v1.1 and holdouts unchanged')
print('\n'.join(table))
