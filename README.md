# 病案首页提交时效 SPC 监控预警系统

用 SPC X-bar/S 控制图对各科室每日病案首页平均提交时长进行过程监控，检测「提交节奏的统计漂移」而非简单阈值告警，在报送时效退化趋势形成前预警质控办。

## 核心模块

- **多格式数据加载器**：支持 CSV、Excel、JSON 格式的病案提交记录加载
- **SPC 检测引擎**：基于 X-bar 和 S 控制图的统计过程控制检测
- **漂移告警生成器**：将 SPC 检测结果转换为可读的告警信息
- **HTML 可视化控制图**：基于 ECharts 的交互式控制图展示
- **CLI 交互工具**：完整的命令行工具，支持加载、检测、报告、告警查看

## 技术栈

Python + pandas + scipy + matplotlib + Click CLI

## 数据格式

输入数据包含以下字段：

| 字段 | 说明 |
|------|------|
| 科室 | 科室名称 |
| 提交日期 | 日期（YYYY-MM-DD 或 YYYY/MM/DD） |
| 提交时长 | 提交时长（小时） |
| 提交量 | 当日提交数量 |

## 使用方法

### 安装依赖

```bash
pip install -r requirements.txt
```

### 加载数据

```bash
python -m src.cli load data/sample_dept_submission.csv
```

### 运行检测

```bash
python -m src.cli detect data/sample_dept_submission.csv
```

### 生成报告

```bash
python -m src.cli report output/ --format html
```

### 查看告警

```bash
python -m src.cli alarms output/results.json --min-level WARN
```

## 项目结构

```
emr-submission-spc-monitor/
├── src/
│   ├── __init__.py
│   ├── models.py          # 数据模型
│   ├── loaders/           # 数据加载器
│   ├── spc/               # SPC 检测引擎
│   ├── alarms/            # 告警生成器
│   ├── reports/           # 报告生成器
│   └── cli.py             # CLI 主命令
├── templates/
│   └── control_chart.html  # 控制图 HTML 模板
├── data/                   # 示例数据
├── tests/                  # 单元测试
├── README.md
└── requirements.txt
```

## 许可证

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
