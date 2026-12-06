# 完整交付包下载

v1.3.0 的完整交付由两个附件组成，发布位置为 [GitHub Releases](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases)。本地候选包已准备相同文件名，发布后使用以下地址：

- [bolt-csr-spmv-v1.3.0-complete.zip](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/download/v1.3.0/bolt-csr-spmv-v1.3.0-complete.zip)
- [SHA256SUMS.txt](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/download/v1.3.0/SHA256SUMS.txt)

ZIP 包含代码补丁、设计文档、Linux x86-64 的 `llvm-bolt` 与候选程序、全部 28 个 CSR 矩阵、测试脚本、正式实验原始记录，以及可以直接导入的 Docker 镜像。镜像归档同时包含固定基础镜像，验收流程可以关闭网络运行。

将两个附件放在同一个目录，执行：

```bash
sha256sum -c SHA256SUMS.txt
unzip bolt-csr-spmv-v1.3.0-complete.zip
cd bolt-csr-spmv-v1.3.0
sha256sum -c SHA256SUMS.txt
gzip -dc bolt-csr-spmv-v1.3.0.docker.tar.gz | docker load
```

外部清单校验 ZIP，解压后的同名清单校验包内文件。随后按照 [复现说明](复现说明.md) 运行默认自动校准入口。

GitHub 自动生成的 “Source code (zip)” 和 “Source code (tar.gz)” 对应轻量仓库；完整实验材料请下载上述 `complete.zip`。只下载源码的读者可以先阅读设计、源码和全部正式计时记录；执行实验所需的程序、矩阵和镜像在完整包内。以上 `v1.3.0` 地址随 Release 上传生效，本地候选包保持完全一致的目录结构与校验方式。
