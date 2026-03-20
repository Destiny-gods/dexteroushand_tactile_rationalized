from __future__ import annotations

import argparse
import csv
import json
import os
from typing import List, Dict


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="会话采样质量分析器。")
    p.add_argument("--session-dir", required=True, help="会话目录（包含 samples.csv）")
    p.add_argument("--target-hz", type=float, default=20.0, help="目标采样频率")
    return p.parse_args()


def load_monotonic(csv_path: str) -> List[float]:
    values: List[float] = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            v = row.get("t_monotonic", "")
            if v:
                values.append(float(v))
    return values


def summarize(times: List[float], target_hz: float) -> Dict[str, float]:
    if len(times) < 2:
        return {
            "sample_count": float(len(times)),
            "actual_hz": 0.0,
            "mean_dt_ms": 0.0,
            "max_dt_ms": 0.0,
            "min_dt_ms": 0.0,
            "jitter_ms": 0.0,
            "estimated_drop_ratio": 0.0,
        }
    dts = [times[i] - times[i - 1] for i in range(1, len(times))]
    total_t = times[-1] - times[0]
    actual_hz = (len(times) - 1) / total_t if total_t > 0 else 0.0
    mean_dt = sum(dts) / len(dts)
    min_dt = min(dts)
    max_dt = max(dts)
    expected = int(round(total_t * target_hz)) + 1
    drops = max(0, expected - len(times))
    drop_ratio = drops / max(1, expected)
    return {
        "sample_count": float(len(times)),
        "actual_hz": float(actual_hz),
        "mean_dt_ms": float(mean_dt * 1000),
        "max_dt_ms": float(max_dt * 1000),
        "min_dt_ms": float(min_dt * 1000),
        "jitter_ms": float((max_dt - min_dt) * 1000),
        "estimated_drop_ratio": float(drop_ratio),
    }


def main() -> None:
    args = parse_args()
    csv_path = os.path.join(args.session_dir, "samples.csv")
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"未找到采样文件: {csv_path}")

    times = load_monotonic(csv_path)
    report = summarize(times, args.target_hz)
    out_path = os.path.join(args.session_dir, "analysis_report.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"分析完成: {out_path}")
    print(
        f"采样数={int(report['sample_count'])} 实际频率={report['actual_hz']:.2f}Hz "
        f"抖动={report['jitter_ms']:.2f}ms 估算丢帧率={report['estimated_drop_ratio']:.3%}"
    )


if __name__ == "__main__":
    main()

