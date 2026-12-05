# 文件索引

| 路径 | 内容 |
|---|---|
| `README.md` | 项目入口和结果速览 |
| `设计文档.md` | 课程报告主体 |
| `复现说明.md` | 离线加载、自动校准、固定审查和 BOLT 命令 |
| `grouped-scalar-loop.patch` | 从固定 LLVM 基线出发的完整补丁 |
| `mul-add-on-v1.1.patch` | 本轮相对 v1.1 的开发增量 |
| `src/` | pass 完整源码、识别器源片段、内核及正确性驱动 |
| `frozen/` | 已验证 BOLT、原始程序、各个候选和 Profile |
| `data/regression/` | 19 个回归矩阵 |
| `data/independent/` | 4 个独立矩阵 |
| `tests/` | 边界、特殊浮点和融合差异测试程序 |
| `scripts/run.py` | 默认校准、正确性检查和所选程序入口 |
| `scripts/fixed.py` | 全部固定候选的独立比较入口 |
| `scripts/test_*.py` | 18 项验收和流程测试 |
| `docs/两机完整实验结果.md`、`docs/回归固定对照.md` | 正式实验汇总和所有固定候选结果 |
| `docs/容器验收记录.md` | 本次交付的容器检查与完整验收状态 |
| `evidence/full-validation/` | 本机和服务器的原始逐轮数据与复查记录 |
| `evidence/prototype/` | 原型阶段的安全与正确性证据 |
| `evidence/container/` | 本次容器运行的原始输出、选择与复查记录 |
| `evidence/data-sources/` | 原有矩阵来源记录 |
| `independent-source-manifest.json` | 新增独立矩阵来源、转换方法与哈希 |
| `content-manifest.json` | 冻结运行核心的 58 个文件哈希 |
| `SHA256SUMS.txt` | 完整交付目录校验清单 |
| `交付核验.json`、`docker-manifest.json` | 打包和镜像身份记录 |
| `bolt-csr-spmv-v1.2.0-rc1.docker.tar.gz` | 可离线加载的镜像归档 |

`docs/设计与安全说明.md` 和 `docs/两机小规模验证结果.md` 保留原型阶段记录，其中的后续计划描述当时状态；当前交付状态以本目录的核验记录为准。原始实验中的 `old` 字段在 v1.2 非融合试验中表示分组候选。

轻量 GitHub 目录保留源码、文档和文本实验数据，完整包另含可执行文件、矩阵和镜像。
