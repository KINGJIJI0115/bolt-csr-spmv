# 第三方来源与署名

## LLVM / BOLT

本项目在 LLVM BOLT 提交 `37a8dd4eb2d22ffe4ed1f71b3f0b5aa6df7c7820` 上添加优化。LLVM 项目采用 Apache License 2.0 with LLVM Exceptions，原文见 [LICENSES/LLVM-LICENSE.txt](LICENSES/LLVM-LICENSE.txt)。该文件直接取自上述提交的 `llvm/LICENSE.TXT`。

上游源码：https://github.com/llvm/llvm-project 。本项目完整变更见 `grouped-scalar-loop.patch`。

## 测试矩阵

| 矩阵 | 来源 |
|---|---|
| bcsstk13、24、27、28 | SuiteSparse Matrix Collection / HB，来源与哈希见 evidence/data-sources/matrix-sources.json |
| bcsstk14、15、16、17 | NIST Matrix Market / Harwell–Boeing bcsstruc2 |
| s1rmt3m1、s2rmt3m1、s3rmt3m1、s3rmt3m3 | NIST Matrix Market / Cylshell |
| s1rmq4m1、s2rmq4m1、s3rmq4m1 | NIST Matrix Market / Cylshell |
| msc00726 | SuiteSparse / UF，Boeing 集合 |
| rail2536、rail507、rail582 | OR-Library 铁路调度数据；下载来源见对应 metadata |
| bcsstk19、22、26、32、33 | SuiteSparse Matrix Collection / HB，来源、归档与 CSR 校验值见 holdout-source-manifest.json |
| bcsstk29 | SuiteSparse Matrix Collection / HB，见 v12-independent-source-manifest.json |
| bcsstk34、35、36 | SuiteSparse Matrix Collection / Boeing，见 v12-independent-source-manifest.json |

具体来源地址、原始或转换后校验值及处理记录保存在 `evidence/data-sources/` 和 `v12-independent-source-manifest.json`。矩阵按原数据转换为 CSR 用于课程复现，权益归原提供者；本项目没有给这些数据重新指定统一许可证。归档已包含转换后的全部 28 个矩阵，运行实验时无需访问来源网站。

本轮的 bcsstk32、bcsstk33 使用来源归档中的 pattern 结构，将每个已列出的非零位置赋值为 1；它们只用于 SpMV 访存实验。其他新增矩阵保留原始数值。5 份新数据的来源归档放在完整包的 `source-archives/` 中。

Docker 中的 GCC、Python、系统库等第三方组件保留各自许可；镜像内的系统许可文件随镜像提供。本项目新增代码与文档版权归作者所有，供课程评测与学术交流使用。
