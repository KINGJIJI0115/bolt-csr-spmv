# 交付内容索引

课程要求的三份材料均在完整 ZIP 中：

| 提交项 | 文件与内容 |
|---|---|
| 代码 patch | `grouped-scalar-loop.patch`：相对 `LLVM-BASE.txt` 所列提交的完整补丁，包含识别、改写和新增 lit 测试 |
| Docker | `bolt-csr-spmv-v1.3.0.docker.tar.gz`：本项目镜像与固定基础镜像；包含工具、28 个矩阵、程序和验收脚本 |
| 设计文档 | [设计文档.md](设计文档.md)：问题描述、优化设计、实现细节、实验验证与局限性；两份实验详表见 `docs/` |

## 阅读与复现文件

| 路径 | 用途 | 轻量仓库 | 完整 ZIP |
|---|---|:---:|:---:|
| `README.md`、`DOWNLOAD.md`、`复现说明.md` | 项目结果、下载与执行入口 | ✓ | ✓ |
| `设计文档.md`、`docs/` | 设计、双机结果、端到端结果和验证记录 | ✓ | ✓ |
| `src/`、`bolt/test/`、`grouped-scalar-loop.patch` | BOLT 变更、测试与求解器源码 | ✓ | ✓ |
| `scripts/` | 校准、缓存、选择执行、正确性及 PCG 实验 | ✓ | ✓ |
| `research-scripts/` | 开发构建、统计、归因和打包脚本快照 | ✓ | ✓ |
| `profiles/`、两个来源 manifest、`LLVM-BASE.txt` | 冻结 Profile、数据来源和 LLVM 基线 | ✓ | ✓ |
| `evidence/` | 两机原始计时、选择、正确性、构建与容器记录 | 文本记录 | 文本记录与输出向量 |
| `llvm-bolt`、`bin/`、`solver/`、`tests/`、`lib/` | 工具、候选程序、运行时库和安全测试程序 | — | ✓ |
| `data/` | 已转换的全部 28 个 CSR 矩阵 | — | ✓ |
| `source-archives/` | 本轮 5 个新矩阵的来源归档 | — | ✓ |
| `Dockerfile`、`.dockerignore` | 从完整包离线重建镜像的配置 | ✓ | ✓ |
| `bolt-csr-spmv-v1.3.0.docker.tar.gz` | 可直接导入的镜像归档 | — | ✓ |
| `SHA256SUMS.txt` | 完整包内文件清单 | — | ✓ |
| `REPOSITORY-SHA256SUMS.txt` | 仓库文件清单 | ✓ | — |

轻量仓库保留全部正式性能测量 JSON，并省去大文件和可重新生成的中间可执行文件。`content-manifest.json` 描述容器运行材料，在完整包与镜像内使用。仅有轻量仓库时，先下载完整包再执行验收或 `docker build`。

## 实验记录导航

- `evidence/full-local`、`full-server`：28 个矩阵的 SpMV 三批测量和最终选择。
- `evidence/e2e-local`、`e2e-server`：14 个 PCG 配置的进程墙钟、冻结选择和求解一致性。
- `evidence/cost-local`、`cost-server`：训练、改写与缓存命中的实际耗时。
- `evidence/attribution-local`、`attribution-server`：独立 SpMV 占比诊断；主实验不启用该计时。
- `evidence/pilot-local`、`pilot-server`：短尾直接分派的六矩阵双机开发实验。
- `evidence/delivery-verify-local`、`delivery-verify-server`：完整程序重建及安全验证。
- `evidence/container`、`final-runtime`：关闭网络的默认校准、缓存命中、按选择执行，以及镜像重新导入检查。
- `evidence/check-bolt*`、`standard-check-bolt*`：完整 LLVM BOLT 回归日志及逐项结果；初始环境排查记录单独命名。
- `evidence/patch-validation.json`、`standard-build-equivalence.json`：补丁应用和干净源码重建的一致性。
- `evidence/v12-preservation.json`：旧交付文件与旧完整 ZIP 的保留核验。

`docs/实施计划快照.txt` 保存开发前冻结的计划原文，其中历史目录为当时的本地研究记录位置。可运行的验收入口以本版本复现说明为准。
