"""Assemble release documentation and evidence without changing runtime files."""
from common import *
import shutil

C = P / 'v1.3-candidate-20261206'
D = C / 'delivery/bolt-csr-spmv-v1.3.0'

def verify_v12():
    frozen = json.loads((E / 'evidence/v12-baseline-sha256.json').read_text())
    mismatches = [name for name, value in frozen.items()
                  if not (V / name).is_file() or sha(V / name) != value]
    old_zip = P / 'v1.2-candidate-20261205/release-assets/bolt-csr-spmv-v1.2.0-rc1-complete.zip'
    zip_sha = sha(old_zip)
    expected = '39baaf8ace9ca29621feda662713c3eddbaed2e404df466973af9ef6f453aae5'
    result = {'baseline_files': len(frozen), 'mismatches': mismatches,
              'old_zip_sha256': zip_sha, 'expected_old_zip_sha256': expected,
              'old_zip_unchanged': zip_sha == expected}
    (E / 'evidence/v12-preservation.json').write_text(json.dumps(result, indent=2))
    assert not mismatches and zip_sha == expected, result
    return result

preserved = verify_v12()
notice = (V / 'THIRD_PARTY_NOTICES.md').read_text()
notice = notice.replace('independent-source-manifest.json', 'v12-independent-source-manifest.json')
notice = notice.replace('| bcsstk29 |', '| bcsstk19、22、26、32、33 | SuiteSparse Matrix Collection / HB，来源、归档与 CSR 校验值见 holdout-source-manifest.json |\n| bcsstk29 |')
notice = notice.replace('全部 23 个矩阵', '全部 28 个矩阵')
notice = notice.replace('Docker 中的 GCC', '本轮的 bcsstk32、bcsstk33 使用来源归档中的 pattern 结构，将每个已列出的非零位置赋值为 1；它们只用于 SpMV 访存实验。其他新增矩阵保留原始数值。5 份新数据的来源归档放在完整包的 `source-archives/` 中。\n\nDocker 中的 GCC')
(D / 'THIRD_PARTY_NOTICES.md').write_text(notice)

plan = D / 'docs/实施计划快照.md'
if plan.exists():
    assert plan.parent.resolve() == (D / 'docs').resolve()
    plan.rename(plan.with_suffix('.txt'))

# Keep timing rows, profiles, hashes and diagnostic traces. Rebuilt ELF outputs
# can be regenerated from the frozen binaries and their recorded commands.
excluded = []
copied = 0
for src in sorted((E / 'evidence').rglob('*')):
    if not src.is_file() or '__pycache__' in src.parts:
        continue
    rel = src.relative_to(E / 'evidence')
    with src.open('rb') as stream:
        head = stream.read(8)
    if head.startswith(b'\x7fELF') or head.startswith(b'!<arch>\n') or src.suffix == '.pyc':
        excluded.append({'path': str(rel), 'sha256': sha(src), 'bytes': src.stat().st_size,
                         'reason': 'regenerable build/verification executable'})
        continue
    dest = D / 'evidence' / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    copied += 1
(D / 'evidence/intermediate-executables.json').write_text(json.dumps(excluded, indent=2))

research = D / 'research-scripts'
research.mkdir(exist_ok=True)
for src in sorted((E / 'scripts').glob('*.py')):
    # Runtime entry points are shipped once under scripts/.
    if (D / 'scripts' / src.name).exists():
        assert sha(D / 'scripts' / src.name) == sha(src), src.name
    else:
        shutil.copy2(src, research / src.name)
(research / 'README.md').write_text('''# 开发与分析脚本

此目录保存本轮开发、构建、归因及打包脚本。正式验收使用根目录复现说明和 `scripts/run.py`；这里的构建、同步脚本保留原开发路径，重新开展开发时先调整 `common.py` 中的工作目录。

`solver_attribution.py` 可在原始端到端记录上运行独立 SpMV 占比诊断。示例（Linux，完整包目录）：

```bash
PYTHONPATH=scripts python3 research-scripts/solver_attribution.py --help
```

归因诊断与正式进程墙钟实验分开运行。`write_reports.py` 根据冻结的 JSON 生成实验表；两份主报告已经包含生成结果。用于发布打包的脚本应在开发目录执行，包内快照供审查步骤与参数。
''')
print(json.dumps({'v12_preservation': preserved, 'evidence_copied': copied,
                  'regenerable_executables_omitted': len(excluded)}, indent=2))
