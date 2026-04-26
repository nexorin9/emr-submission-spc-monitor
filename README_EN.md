# EMR Submission Timeliness SPC Monitoring & Early Warning System

Uses SPC X-bar/S control charts to monitor the daily average submission time of medical record front pages across departments, detecting "statistical shifts in submission rhythm" rather than simple threshold alerts, and issuing early warnings to the Quality Control Office before submission timeliness degradation trends form.

## Core Modules

- **Multi-format Data Loader**: Supports loading medical record submission records in CSV, Excel, and JSON formats
- **SPC Detection Engine**: Statistical process control detection based on X-bar and S control charts
- **Drift Alert Generator**: Converts SPC detection results into readable alert messages
- **HTML Visualization Control Chart**: Interactive control chart display based on ECharts
- **CLI Interactive Tool**: Full-featured command-line tool supporting loading, detection, reporting, and alert viewing

## Tech Stack

Python + pandas + scipy + matplotlib + Click CLI

## Data Format

Input data contains the following fields:

| Field | Description |
|-------|-------------|
| Department | Department name |
| Submission Date | Date (YYYY-MM-DD or YYYY/MM/DD) |
| Submission Duration | Submission duration (hours) |
| Submission Count | Daily submission count |

## Usage

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Load Data

```bash
python -m src.cli load data/sample_dept_submission.csv
```

### Run Detection

```bash
python -m src.cli detect data/sample_dept_submission.csv
```

### Generate Report

```bash
python -m src.cli report output/ --format html
```

### View Alerts

```bash
python -m src.cli alarms output/results.json --min-level WARN
```

## Project Structure

```
emr-submission-spc-monitor/
├── src/
│   ├── __init__.py
│   ├── models.py          # Data models
│   ├── loaders/           # Data loaders
│   ├── spc/               # SPC detection engine
│   ├── alarms/            # Alert generator
│   ├── reports/           # Report generator
│   └── cli.py             # CLI main command
├── templates/
│   └── control_chart.html  # Control chart HTML template
├── data/                   # Sample data
├── tests/                  # Unit tests
├── README.md
└── requirements.txt
```

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
