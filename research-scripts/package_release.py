"""Create and independently verify the v1.3 GitHub review tree and full ZIP."""
from common import *
import collections, re, shutil, zipfile, stat, sys

C = P / 'v1.3-candidate-20261206'
D = C / 'delivery/bolt-csr-spmv-v1.3.0'
repo = C / 'repository'
assets = C / 'release-assets'

def read_json(name):
    return json.loads((E / 'evidence' / name).read_text())

def counts(name):
    tests = read_json(name)['tests']
    result = dict(collections.Counter(t['code'] for t in tests))
    assert not set(result) - {'PASS', 'UNSUPPORTED', 'XFAIL'}, result
    return result

def file_manifest(root, filename):
    result = {str(f.relative_to(root)): sha(f) for f in sorted(root.rglob('*'))
              if f.is_file() and f.name != filename and '.git' not in f.relative_to(root).parts}
    (root / filename).write_text(''.join(f'{h}  {n}\n' for n, h in result.items()))
    assert all(sha(root / n) == h for n, h in result.items())
    return result

def links_ok(root):
    missing = []
    for f in root.rglob('*.md'):
        for m in re.finditer(r'\]\(([^)]+)\)', f.read_text()):
            dest = m.group(1).split('#')[0]
            if not dest or '://' in dest:
                continue
            if not (f.parent / dest).exists():
                missing.append((str(f.relative_to(root)), dest))
    assert not missing, missing

def assert_readiness():
    for name in ('full-local/summary.json', 'full-server/summary.json',
                 'e2e-local/summary.json', 'e2e-server/summary.json'):
        result = read_json(name)
        assert result['status'] == 'validated', name
        assert all(not d['needs_review'] for d in result['decisions'].values()), name
    external = counts('check-bolt.json')
    standard = counts('standard-check-bolt.json')
    eq = read_json('standard-build-equivalence.json')
    assert all(all(x.values()) for x in eq['executable_sections_equal'].values())
    assert read_json('container/acceptance.json')['default_flow_passed']
    final = read_json('final-runtime/summary.json')
    assert final['docker_archive_reloaded'] and final['solver_correctness_matches_both_native_hosts']
    assert final['acceptance_unit_exit'] == final['workflow_unit_exit'] == 0
    assert read_json('v12-preservation.json')['old_zip_unchanged']
    assert not read_json('v12-preservation.json')['mismatches']
    assert read_json('patch-validation.json')['apply_check']
    return external, standard

external, standard = assert_readiness()
refresh = '--refresh-generated-bundle' in sys.argv
if refresh:
    previous = json.loads((C / '发布准备核验.json').read_text())
    assert previous['version'] == 'v1.3.0' and not previous['github_published']
    assert sha(assets / 'bolt-csr-spmv-v1.3.0-complete.zip') == previous['zip_sha256']
else:
    assert not repo.exists(), 'Use a fresh repository directory; preserve any existing review tree'
    assert not assets.exists(), 'Use a fresh assets directory; preserve any existing release ZIP'

validation = f'''# 验证与复现记录

本版在 2026 年 12 月 6 日完成本机、学校服务器及离线 Docker 的检查。所有正式性能选择来自两批校准后的独立第三批复查，原始记录随包提供。

## 代码与数值正确性

| 检查 | 结果与证据 |
|---|---|
| 原有 O2/O3 程序、FMA 与非融合路径 | 全量输出向量一致；`evidence/correctness.json` |
| 新交付 28 个 CSR 矩阵 | 本机与服务器重新改写后逐项通过；`evidence/delivery-verify-*` |
| 边界与浮点语义 | 4097 种行长边界、特殊输入与四种舍入模式、196 个融合差异用例通过 |
| 分派出口状态 | 4096 种长度下，退出索引、终点、列索引暂存、累加值与比较标志一致 |
| 拒绝与缓存 | 9 个非法 Profile 被拒绝；6 个分级选择及缓存单元测试、11 个复查规则单元测试通过 |
| 完整 CG/PCG | 每台机器 64 次数值对照通过；完整解向量与残差轨迹校验值跨机器一致 |
| 默认内联构建 | 实际内联循环未被改写，候选代码段与常规 BOLT 相同 |

CG/PCG 的 64 次检查包括 7 个矩阵、两种构建形式、每种四个候选的 PCG 检查，以及两矩阵、四候选的 CG 补充检查。镜像重新导入后再次执行同一组检查，与两台机器的记录一致。

## 补丁、构建与 LLVM 测试

补丁对应 LLVM 提交 `37a8dd4eb2d22ffe4ed1f71b3f0b5aa6df7c7820`，共 9 个文件。`git apply --check` 通过，实际应用后的文件与交付源码逐项一致。识别器统一保留在一个头文件中，交付中没有重复的 `ScalarLoopMatcher.inc`。

完整冻结测试集使用交付 BOLT 工具及已有 LLVM 支持工具执行 `ninja check-bolt`：{external.get('PASS', 0)} 项通过，{external.get('XFAIL', 0)} 项预期失败，{external.get('UNSUPPORTED', 0)} 项因目标或环境条件跳过。

另外，从干净源码应用完整补丁，独立构建全部 BOLT 库及命令行工具，并执行 CMake 生成的原生 `check-bolt` 目标：{standard.get('PASS', 0)} 项通过，{standard.get('XFAIL', 0)} 项预期失败，{standard.get('UNSUPPORTED', 0)} 项条件跳过。该 standalone 构建复用现有 LLVM Release 库与支持工具，未单独构建 GoogleTest 单元测试；前一套完整测试记录包含已有单元测试。新构建工具在 O2、O3、保护页、浮点和舍入差异输入上重新生成四类候选，其全部可执行代码段与实验交付工具生成的结果相同。

原生构建环境最初缺少测试工具路径，且 standalone Release 编译标志与启用断言的 LLVM 库不一致。修正测试工具目录，并加入 `-UNDEBUG` 使断言配置一致后完成上述检查；没有修改上游测试的预期结果。初始日志和修正说明单独保存在 `evidence/standard-check-bolt-initial-*` 与相关 JSON 中。

新增四个 lit 测试分别覆盖非融合乘加、FMA、直接分派和非法访存形式。记录见 `evidence/check-bolt.json`、`standard-check-bolt.json`、`patch-validation.json` 和 `standard-build-equivalence.json`。

## 性能与冻结选择

SpMV 的 23 个原有矩阵和 5 个提前登记的新矩阵全部完成双机三批实验。新规则在本机选中 20/28、服务器选中 10/28；所选结果均通过第三批复查。完整 PCG 的 14 个配置分别选中 12 个和 7 个，同样通过独立复查。

直接分派的 6 个开发矩阵在两台机器上均未达到预先规定的增量门槛，因此未进入默认候选集合。实验代码和原始负结果保留在提交包中。

## Docker 与旧版保留

容器以 `--network=none` 执行默认验收，重新改写和安全检查通过，28 矩阵首次校准通过。随后复用同一缓存，28 项全部命中，并成功执行按缓存选择的 bcsstk26 程序。镜像导出后实际重新加载，再运行完整求解器正确性检查通过。

镜像 ID 为 `sha256:d27d53c3416fe911f2c60fe2958b761a833c40554a979d68ec91a9db9ac5a898`，归档校验值见 `docker-manifest.json`。镜像归档包含固定基础镜像，可在加载后离线重建。

v1.2 的 242 个冻结文件全部匹配原 SHA-256，旧完整 ZIP 也保持一致。对应记录为 `evidence/v12-preservation.json`。本版使用独立目录整理，GitHub 发布操作留待最终审阅后执行。

## 与课程要求对应

| 要求 | 本项目材料 |
|---|---|
| BOLT 上新增优化，可用选项控制 | 保序分组、非融合支持、尾部选项；完整补丁及直接运行命令 |
| 说明适用和不适用负载 | 标量循环识别条件、矩阵结构分层、双机选择表与默认内联对照 |
| 实现及完整实验 | 双机 28 矩阵、14 个 PCG 配置、独立复查及原始计时 |
| 不满足条件时保持结果与性能 | 安全识别与完整输出检查；校准不通过时选择同一常规 BOLT 程序 |
| patch、Docker、设计文档 | 根目录三项材料与下载、校验、离线执行说明 |

补充说明：条件跳过项按 lit 的目标架构与环境要求统计，不作为已执行项。校准和验证属于一次性准备成本，执行收益与准备开销分别报告；运行环境变化后可用 `--force` 重新校准。当前证据覆盖所列机器、编译形式和矩阵，其他机器按照相同流程形成自己的选择。
'''
(D / 'docs/验证与复现记录.md').write_text(validation)

links_ok(D)
core = json.loads((D / 'content-manifest.json').read_text())
assert all((D / name).is_file() and sha(D / name) == expected for name, expected in core.items())
print('Frozen runtime manifest verified:', len(core), flush=True)
# The runtime verifier has already checked the manifest in both native and
# Docker environments. Packaging additionally checks every final file below.

full_manifest = file_manifest(D, 'SHA256SUMS.txt')
repo.mkdir(exist_ok=refresh)
allowed_dirs = {'src', 'bolt', 'scripts', 'research-scripts', 'profiles', 'docs', 'evidence', 'LICENSES'}
excluded_repo = []
for src in sorted(D.rglob('*')):
    if not src.is_file():
        continue
    rel = src.relative_to(D)
    eligible = (len(rel.parts) == 1 and src.name not in
                {'llvm-bolt', 'SHA256SUMS.txt'} and not src.name.endswith('.docker.tar.gz'))
    eligible |= rel.parts[0] in allowed_dirs
    if eligible:
        with src.open('rb') as stream:
            if b'\0' in stream.read(8192):
                eligible = False
    if not eligible:
        excluded_repo.append({'path': str(rel), 'sha256': sha(src), 'bytes': src.stat().st_size})
        continue
    dest = repo / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
(repo / '.gitignore').write_text('results/\n__pycache__/\n*.pyc\n*.docker.tar.gz\n*.zip\n.env\n')
(repo / '.gitattributes').write_text('* -text\n')
(repo / 'RELEASE-ONLY-FILES.json').write_text(json.dumps(excluded_repo, indent=2, ensure_ascii=False))
links_ok(repo)
repo_manifest = file_manifest(repo, 'REPOSITORY-SHA256SUMS.txt')
assert max(f.stat().st_size for f in repo.rglob('*') if f.is_file()) < 100 * 1024**2

assets.mkdir(exist_ok=refresh)
archive = assets / 'bolt-csr-spmv-v1.3.0-complete.zip'
with zipfile.ZipFile(archive, 'w', allowZip64=True, compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for src in sorted(D.rglob('*')):
        if not src.is_file():
            continue
        rel = str(src.relative_to(D))
        info = zipfile.ZipInfo(D.name + '/' + rel, (2026, 12, 6, 0, 0, 0))
        with src.open('rb') as stream:
            executable = stream.read(4) == b'\x7fELF'
        info.create_system = 3
        info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
        info.compress_type = zipfile.ZIP_STORED if src.suffix == '.gz' else zipfile.ZIP_DEFLATED
        with src.open('rb') as source, z.open(info, 'w', force_zip64=True) as target:
            shutil.copyfileobj(source, target, 2**20)
print('ZIP written; independently verifying archived contents', flush=True)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for rel, expected in full_manifest.items():
        h = hashlib.sha256()
        with z.open(D.name + '/' + rel) as stream:
            for chunk in iter(lambda: stream.read(2**20), b''):
                h.update(chunk)
        assert h.hexdigest() == expected, rel
    assert z.read(D.name + '/SHA256SUMS.txt') == (D / 'SHA256SUMS.txt').read_bytes()
outer_hash = sha(archive)
(assets / 'SHA256SUMS.txt').write_text(f'{outer_hash}  {archive.name}\n')
summary = {
    'version': 'v1.3.0', 'date': '2026-12-06', 'status': 'ready_for_review_and_release',
    'github_published': False, 'runtime_modified_during_packaging': False,
    'full_delivery_files_verified': len(full_manifest),
    'repository_files_verified': len(repo_manifest),
    'repository_files': len(repo_manifest) + 1,
    'repository_bytes': sum(f.stat().st_size for f in repo.rglob('*') if f.is_file()),
    'zip_bytes': archive.stat().st_size, 'zip_sha256': outer_hash,
    'zip_crc_and_all_content_hashes_verified': True,
    'markdown_local_links_verified': True,
    'full_test_suite': external, 'fresh_build_check_bolt': standard,
    'fresh_build_output_equivalence_verified': True,
    'offline_docker_default_and_cache_verified': True,
    'exported_docker_archive_loaded_and_solver_verified': True,
    'v12_preserved': True,
}
(C / '发布准备核验.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False))
print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)
