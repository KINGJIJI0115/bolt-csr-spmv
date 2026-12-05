# LLVM BOLT：CSR SpMV 标量循环分组与短尾展开优化（`v1.2.0`）

本项目基于 LLVM BOLT 主线提交 `37a8dd4e` 设计并实现了面向标量 CSR SpMV 的二进制级循环变换：将四次迭代分组并可选展开长行末尾 1～4 次短尾迭代，在严格保持原索引顺序与浮点计算语义的前提下削减循环控制开销，并配套结构筛选与目标机器三路自适应校准。

- **`v1.0.0` / `v1.1.0`（FMA 路径）**：支持标量双精度 FMA 循环的 4× 分组与 `--grouped-fma-peel-tail` 短尾展开（本版完整保留，可执行节与冻结 `v1.1.0` 逐字节一致）。
- **`v1.2.0`（非融合标量乘加路径）**：通过共享的 `ScalarLoopShape` 新增独立 `mulsd` / `addsd` 标量循环识别与重写（开关 `--grouped-scalar-mul-add`），直接覆盖 GCC 11 默认指令集 `-O3` 产物，并扩展至 **23 个真实矩阵**（含 4 个事前冻结的全新独立矩阵）与全套安全负例/非目标程序验证。

## 交付内容与快速下载

| 课程材料 | 说明 |
| :--- | :--- |
| 完整代码补丁 | [grouped-scalar-loop.patch](grouped-scalar-loop.patch)（基于 [LLVM-BASE.txt](LLVM-BASE.txt) 固定提交，直接用于干净 LLVM 源码）；[mul-add-on-v1.1.patch](mul-add-on-v1.1.patch) 为 `v1.1 → v1.2` 增量审查补丁 |
| 离线 Docker 完整包 | `bolt-csr-spmv-v1.2.0-rc1-complete.zip`（**289.17 MB**，内置 **221.67 MB** 离线镜像 `bolt-csr-spmv:1.2.0-rc1`、`llvm-bolt`、23 个矩阵、测试程序与脚本） |
| 设计文档 | [设计文档.md](设计文档.md)（问题描述、优化设计、实现细节、实验验证与局限性） |
| 复现与变更说明 | [DOWNLOAD.md](DOWNLOAD.md) · [复现说明.md](复现说明.md) · [CHANGELOG.md](CHANGELOG.md) · [CONTENTS.md](CONTENTS.md) · [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) |
| 实验与验收记录 | [两机完整实验结果](docs/两机完整实验结果.md) · [回归固定对照](docs/回归固定对照.md) · [容器验收记录](docs/容器验收记录.md) · [设计与安全说明](docs/设计与安全说明.md) · `evidence/` |

**最新版本下载（`v1.2.0`）：** [完整交付 ZIP（289 MB）](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/download/v1.2.0/bolt-csr-spmv-v1.2.0-rc1-complete.zip) · [附件校验值](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/download/v1.2.0/bolt-csr-spmv-v1.2.0-rc1-complete.zip.sha256) · [v1.2.0 Release 页面](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/tag/v1.2.0)  
*(历史版本保留于 [v1.1.0 Release](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/tag/v1.1.0) 与 [v1.0.0 Release](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/tag/v1.0.0)。)*

> **复现提示**：本仓库为轻量源码与审查目录（约 4.6 MB）；请从 `v1.2.0` Release Assets 下载完整 ZIP（切勿使用自动生成的 `Source code` 压缩包）。完整 ZIP 已内置全部 23 个矩阵与离线 Docker 镜像，解压加载后无需联网即可运行。为保持已验证二进制与归档逐字节一致，ZIP 内部目录与镜像标签沿用 `v1.2.0-rc1`。

## 核心实验结果速览

下表统计完整 SpMV 计算阶段**相对同一输入经常规 BOLT（`pgo`）的耗时降低百分比**（同时对应相对 `v1.1` 的新增收益，因 `v1.1` 在非融合输入上与常规 BOLT 可执行节一致）。所有选择在两批校准后冻结，数值来自第三批独立复查：

| 评估维度 | 本机（Core Ultra 9 275HX） | 服务器（Xeon Gold 6133） |
| :--- | :--- | :--- |
| **19 矩阵回归集（冻结选择通过复查）** | **13 / 19** 启用（6 分组 + 7 短尾），耗时降低 **+6.57%～+33.85%**（`bcsstk14` **+33.85%**、`bcsstk13` **+25.92%**、`bcsstk15` **+21.27%**、`msc00726` **+20.69%**、三角网格 **+6.57%～+7.74%**） | **9 / 19** 启用（6 分组 + 3 短尾），耗时降低 **+3.01%～+7.63%**（三角网格 **+6.95%～+7.63%**、`bcsstk15` **+6.97%**、`msc00726` **+5.62%**） |
| **4 个事前冻结独立矩阵（`bcsstk29/34/35/36`）** | **4 / 4** 全部启用并通过复查：`bcsstk34` **+20.16%**（相对 `-O3` **+27.03%**）、`bcsstk29` **+11.95%**、`bcsstk36` **+7.97%**（短尾）、`bcsstk35` **+5.35%**（容器短尾 **+7.89%**） | **1 / 4** 启用并通过复查：`bcsstk34` **+6.71%**（相对 `-O3` **+5.58%**）；其余 3 项自动回落常规 BOLT |
| **容器闭环验收状态** | 回归集 **13/19**（8 分组 + 5 短尾）、独立集 **4/4**（2 分组 + 2 短尾），全部 **`validated`**（0 需复查） | 原生两机四组验收全部 **`validated`**（0 需复查） |
| **正确性与零回退核验** | 23 矩阵四变体全量输出逐字节一致；4097 行长边界；8 类输入 × 4 种舍入模式（共 32 次）与异常标志一致；**196 个融合/非融合舍入差异用例**保持非融合结果；**3 正例 + 9 安全负例 + 4 错误 Profile** 通过；**3 个非目标程序**（整数散列/稠密多项式/排序）可执行节与输出逐字节一致；**18 项流程测试**通过；旧 FMA 路径与冻结 `v1.1` 逐字节一致 | 同左 |

## 快速复现命令

下载并解压完整 ZIP 后进入 `bolt-csr-spmv-v1.2.0-rc1` 目录，在 Linux / WSL 中执行：

```bash
sha256sum -c SHA256SUMS.txt
docker load -i bolt-csr-spmv-v1.2.0-rc1.docker.tar.gz
mkdir -p results
docker run --rm --network none --hostname bolt-csr-v12 \
  -v "$PWD/results:/results" bolt-csr-spmv:1.2.0-rc1 \
  calibrate --cohort regression --cpu 2 --out /results/regression
docker run --rm --network none --hostname bolt-csr-v12 \
  -v "$PWD/results:/results" bolt-csr-spmv:1.2.0-rc1 \
  calibrate --cohort independent --cpu 2 --out /results/independent
```

将 `--cpu 2` 替换为目标机器允许且空闲的逻辑核心；每次运行请使用新输出目录。固定对照、仅正确性校验及 `run-selected` 用法见 [复现说明.md](复现说明.md)。

## 验收状态与说明

默认校准流程对所有已选优化项执行第三批独立复查：全部通过时 `status.json` 记为 `validated`，可使用 `selection.json` 通过 `run-selected` 运行所选程序；若存在复查未通过项则记为 `needs_review` 并保留完整逐轮数据供审查，不自动改选。在仓库根目录执行 `sha256sum -c REPOSITORY-SHA256SUMS.txt` 可校验本仓库全部文件。

提交者负责项目目标制定、技术方案取舍以及代码实现与实验结论的审核；AI 工具辅助了方案讨论、部分代码与实验脚本编写、实验执行及数据整理。
