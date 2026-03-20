# R1 Tactile Rationalized Project

## Start Here
- `route_overview_cn.md`：中文总览（先看）
- `execution_order.md`：立即开工顺序
- `step_purpose.md`：每一步的目的（开工说明）

## Planning Docs
- `research_plan_rationalized.md`：修订后的完整研究方案
- `roadmap_12_weeks.md`：12 周里程碑路线
- `plan_diff.md`：原方案与修订方案差异

## Contracts And Metrics
- `hardware_register_contract.yaml`：硬件寄存器与安全策略合同
- `experiment_matrix.csv`：实验矩阵与验收指标
- `integration_notes.md`：与当前代码结构对接说明

## Step 1 代码（只读基线）
- `adapter/modbus_client.py`：只读 Modbus TCP 客户端（重连与重试）
- `adapter/register_codec.py`：寄存器解码 + 触觉摘要读取
- `adapter/safety_guard.py`：读侧安全告警（温度/故障/受力阈值）
- `tools/readonly_collector.py`：基础只读采集脚本（CSV 输出）
- `tools/diagnose_connection.py`：连通性诊断脚本

## Step 2 代码（会话化数据管线）
- `tools/session_collect.py`：会话化采集（自动会话目录、元数据、采样报告）
- `tools/session_analyze.py`：会话采样质量分析（频率、抖动、估算丢帧）
- `run_session_collect.bat`：Windows 一键会话采集脚本
- `tools/sensor_baseline_calibrate.py`：力 + 触觉逐点基准采样/校准脚本

## 先诊断（推荐）
```bash
python tools/diagnose_connection.py --host 192.168.11.210 --port 6000
python tools/diagnose_connection.py --host 192.168.11.210 --port 5000
```

## 基础采集（只读）
```bash
python tools/readonly_collector.py --host 192.168.11.210 --port 6000 --unit-id 1 --hz 20 --duration 60
```

可选触觉摘要：
```bash
python tools/readonly_collector.py --host 192.168.11.210 --port 6000 --unit-id 1 --hz 10 --duration 30 --tactile summary
```

## 会话化采集（推荐）
```bash
python tools/session_collect.py --host 192.168.11.210 --port 6000 --unit-id 1 --hz 20 --duration 60 --operator ASUS --tag baseline
```

采集后分析：
```bash
python tools/session_analyze.py --session-dir sessions/session_YYYYMMDD_HHMMSS_baseline --target-hz 20
```

## Windows 一键运行
- 双击：`run_session_collect.bat`
- 采集结果默认在：`sessions/session_xxx/`

## 传感器基准（力 + 触觉逐点）
只做基准采样（不触发硬件写寄存器）：

```bash
python tools/sensor_baseline_calibrate.py --host 192.168.11.210 --port 6000 --unit-id 1 --hz 5 --duration 20 --tag baseline_pre
```

触发硬件力校准（会写 `1009=1`，请先确认手掌张开且无接触）：

```bash
python tools/sensor_baseline_calibrate.py --host 192.168.11.210 --port 6000 --unit-id 1 --hz 5 --duration 20 --trigger-force-clb --clb-wait 2 --post-duration 20 --tag baseline_pre_post
```

输出目录默认在：
- `calibration_sessions/calib_xxx/`
