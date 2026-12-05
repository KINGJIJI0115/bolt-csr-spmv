# 下载与复现指南（`v1.2.0`）

## 1. 下载完整交付包

打开仓库右侧 Releases，进入 **`v1.2.0`**（或直接使用下方直达链接），将两份附件下载至同一目录：

- [bolt-csr-spmv-v1.2.0-rc1-complete.zip](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/download/v1.2.0/bolt-csr-spmv-v1.2.0-rc1-complete.zip)（289.17 MB）
- [bolt-csr-spmv-v1.2.0-rc1-complete.zip.sha256](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/download/v1.2.0/bolt-csr-spmv-v1.2.0-rc1-complete.zip.sha256)

请勿使用 GitHub 自动生成的 `Source code` 压缩包替代完整附件。完整 ZIP 内置 `llvm-bolt`、23 个真实 CSR 矩阵、可离线加载的 Docker 镜像（221.67 MB）、完整补丁、安全性测试与全量实验记录，运行期间无需联网下载额外数据。为保持已核验二进制与归档逐字节一致，压缩包文件名、解压目录及镜像标签保留 `v1.2.0-rc1`。

## 2. 校验与解压

Linux / WSL：

```bash
sha256sum -c bolt-csr-spmv-v1.2.0-rc1-complete.zip.sha256
unzip bolt-csr-spmv-v1.2.0-rc1-complete.zip
cd bolt-csr-spmv-v1.2.0-rc1
sha256sum -c SHA256SUMS.txt
```

Windows PowerShell 也可先校验并解压，随后在 WSL 中进入解压目录运行 Docker 命令：

```powershell
Get-FileHash .\bolt-csr-spmv-v1.2.0-rc1-complete.zip -Algorithm SHA256
Expand-Archive .\bolt-csr-spmv-v1.2.0-rc1-complete.zip -DestinationPath .\unpacked
```

## 3. 加载离线镜像并运行验收

```bash
docker load -i bolt-csr-spmv-v1.2.0-rc1.docker.tar.gz
mkdir -p results
docker run --rm --network none --hostname bolt-csr-v12 \
  -v "$PWD/results:/results" bolt-csr-spmv:1.2.0-rc1 \
  calibrate --cohort regression --cpu 2 --out /results/regression
docker run --rm --network none --hostname bolt-csr-v12 \
  -v "$PWD/results:/results" bolt-csr-spmv:1.2.0-rc1 \
  calibrate --cohort independent --cpu 2 --out /results/independent
```

完整运行选项（固定对照、仅验证、`run-selected` 及源码构建步骤）请参见 [复现说明.md](复现说明.md)。轻量仓库根目录使用 `REPOSITORY-SHA256SUMS.txt` 校验；完整交付包使用解压目录内的 `SHA256SUMS.txt` 校验。历史版本可分别访问 [v1.1.0 Release](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/tag/v1.1.0) 与 [v1.0.0 Release](https://github.com/KINGJIJI0115/bolt-csr-spmv/releases/tag/v1.0.0)。
