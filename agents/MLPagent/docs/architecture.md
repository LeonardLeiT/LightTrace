# 架构约定

## 调用关系

前端 → API → 后台任务 → agent 核心 → 本地执行、服务器执行或手动计算包。

耗时任务不依赖浏览器连接；状态持久化由后端实现。

## 核心模块

- workflows：编排需求、数据、模型和迭代入口。
- structures：结构来源、构型生成与检查。
- datasets：数据导入、质量检查与独立数据集划分。
- backends：VASP、LAMMPS、DeepMD 的输入输出与软件适配。
- benchmarks：各物理性质的任务设计、参考定义与分析逻辑。
- execution：自动执行、手动回填、任务依赖及恢复。
- analysis：精度分析、诊断、补数据候选筛选与报告。
- schemas：项目、任务和结果的统一数据定义。

## 单次计算目录约定

```text
projects/<project>/
├─ project.yaml
├─ datasets/
├─ models/
└─ runs/<run>/
   ├─ manifest.json
   ├─ status.json
   ├─ structures/
   ├─ jobs/
   │  ├─ md/
   │  └─ dft/
   ├─ analysis/
   └─ results/
      ├─ tables/
      ├─ figures/
      └─ report.md
```

实际项目和计算目录由后续工作流创建。自动执行与手动回填使用同一输入、输出和检查约定。文件存在不能单独作为计算完成依据。

模型、结构、数据、软件版本和计算参数需要记录来源。独立测试数据应避免与训练数据泄漏；补数据建议需要给出证据与优先级。
