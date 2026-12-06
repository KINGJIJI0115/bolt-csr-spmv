# 开发与分析脚本

此目录保存本轮开发、构建、归因及打包脚本。正式验收使用根目录复现说明和 `scripts/run.py`；这里的构建、同步脚本保留原开发路径，重新开展开发时先调整 `common.py` 中的工作目录。

`solver_attribution.py` 可在原始端到端记录上运行独立 SpMV 占比诊断。示例（Linux，完整包目录）：

```bash
PYTHONPATH=scripts python3 research-scripts/solver_attribution.py --help
```

归因诊断与正式进程墙钟实验分开运行。`write_reports.py` 根据冻结的 JSON 生成实验表；两份主报告已经包含生成结果。用于发布打包的脚本应在开发目录执行，包内快照供审查步骤与参数。
