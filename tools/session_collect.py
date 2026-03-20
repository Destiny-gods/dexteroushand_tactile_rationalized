from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
import os
import platform
import socket
import sys
import time
from typing import Dict, List

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from adapter.modbus_client import ModbusSettings, SafeModbusClient
from adapter.register_codec import read_state_snapshot, read_tactile_summary
from adapter.safety_guard import ReadOnlySafetyGuard, SafetyThresholds


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="会话化只读采集器（自动生成会话目录与报告）。")
    p.add_argument("--host", default="192.168.11.210")
    p.add_argument("--port", type=int, default=6000)
    p.add_argument("--unit-id", type=int, default=1)
    p.add_argument("--hz", type=float, default=20.0)
    p.add_argument("--duration", type=float, default=60.0, help="采集时长（秒）")
    p.add_argument("--tactile", choices=("none", "summary"), default="none", help="触觉读取模式")
    p.add_argument("--temp-alarm", type=int, default=70)
    p.add_argument("--temp-abort", type=int, default=80)
    p.add_argument("--force-alarm", type=int, default=3000)
    p.add_argument("--operator", default="", help="操作者（可选）")
    p.add_argument("--tag", default="", help="会话标签（可选）")
    p.add_argument("--note", default="", help="备注（可选）")
    p.add_argument("--out-dir", default="", help="输出目录，默认 ./sessions")
    p.add_argument("--quiet", action="store_true", help="减少日志输出")
    return p.parse_args()


def now_str() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def ensure_session_dir(base_dir: str, tag: str) -> str:
    if not base_dir:
        base_dir = os.path.join(PROJECT_ROOT, "sessions")
    os.makedirs(base_dir, exist_ok=True)
    suffix = f"_{tag}" if tag else ""
    session_dir = os.path.join(base_dir, f"session_{now_str()}{suffix}")
    os.makedirs(session_dir, exist_ok=True)
    return session_dir


def flatten(snapshot: Dict) -> Dict[str, object]:
    row: Dict[str, object] = {}
    row["timestamp"] = snapshot["timestamp"]
    row["t_monotonic"] = round(float(snapshot["t_monotonic"]), 6)

    for key in ("angle_act", "force_act", "current", "err_code", "status_code", "temp"):
        values: List[int] = snapshot.get(key, [])
        for i, v in enumerate(values):
            row[f"{key}_{i}"] = int(v)

    tactile = snapshot.get("tactile_summary", {})
    if isinstance(tactile, dict):
        for block, stats in tactile.items():
            row[f"{block}_mean"] = round(float(stats.get("mean", 0.0)), 3)
            row[f"{block}_max"] = round(float(stats.get("max", 0.0)), 3)
            row[f"{block}_min"] = round(float(stats.get("min", 0.0)), 3)
            row[f"{block}_nonzero"] = int(float(stats.get("nonzero", 0.0)))

    warnings = snapshot.get("warnings", [])
    row["warnings"] = " | ".join(warnings)
    row["should_abort"] = int(bool(snapshot.get("should_abort", False)))
    return row


def summarize_timing(monotonic_times: List[float], target_hz: float) -> Dict[str, float]:
    if len(monotonic_times) < 2:
        return {
            "sample_count": float(len(monotonic_times)),
            "actual_hz": 0.0,
            "mean_dt_ms": 0.0,
            "max_dt_ms": 0.0,
            "min_dt_ms": 0.0,
            "jitter_ms": 0.0,
            "estimated_drop_ratio": 0.0,
        }

    dts = [monotonic_times[i] - monotonic_times[i - 1] for i in range(1, len(monotonic_times))]
    total_t = monotonic_times[-1] - monotonic_times[0]
    actual_hz = (len(monotonic_times) - 1) / total_t if total_t > 0 else 0.0
    mean_dt = sum(dts) / len(dts)
    min_dt = min(dts)
    max_dt = max(dts)
    jitter = max_dt - min_dt

    expected_count = int(round(total_t * target_hz)) + 1
    drops = max(0, expected_count - len(monotonic_times))
    drop_ratio = drops / max(1, expected_count)

    return {
        "sample_count": float(len(monotonic_times)),
        "actual_hz": float(actual_hz),
        "mean_dt_ms": float(mean_dt * 1000),
        "max_dt_ms": float(max_dt * 1000),
        "min_dt_ms": float(min_dt * 1000),
        "jitter_ms": float(jitter * 1000),
        "estimated_drop_ratio": float(drop_ratio),
    }


def main() -> None:
    args = parse_args()
    session_dir = ensure_session_dir(args.out_dir, args.tag)
    csv_path = os.path.join(session_dir, "samples.csv")
    meta_path = os.path.join(session_dir, "session_meta.json")
    report_path = os.path.join(session_dir, "session_report.json")

    meta = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "operator": args.operator,
        "tag": args.tag,
        "note": args.note,
        "collect_args": {
            "host": args.host,
            "port": args.port,
            "unit_id": args.unit_id,
            "hz": args.hz,
            "duration": args.duration,
            "tactile": args.tactile,
            "temp_alarm": args.temp_alarm,
            "temp_abort": args.temp_abort,
            "force_alarm": args.force_alarm,
        },
        "runtime_env": {
            "hostname": socket.gethostname(),
            "python": sys.version,
            "platform": platform.platform(),
        },
    }
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"会话目录: {session_dir}")
    print(f"元数据: {meta_path}")
    print(f"样本输出: {csv_path}")

    settings = ModbusSettings(
        host=args.host,
        port=args.port,
        unit_id=args.unit_id,
        verbose=not args.quiet,
    )
    guard = ReadOnlySafetyGuard(
        SafetyThresholds(
            temperature_alarm_c=args.temp_alarm,
            temperature_abort_c=args.temp_abort,
            force_abs_alarm=args.force_alarm,
        )
    )

    interval = 1.0 / max(args.hz, 0.1)
    start = time.time()
    monotonic_times: List[float] = []
    warning_count = 0
    abort_flag_count = 0
    writer = None

    try:
        with SafeModbusClient(settings) as client, open(csv_path, "w", newline="", encoding="utf-8") as csv_f:
            while True:
                loop_begin = time.time()
                if (loop_begin - start) >= args.duration:
                    break

                core = read_state_snapshot(client)
                snapshot: Dict[str, object] = {
                    "timestamp": datetime.now().isoformat(timespec="milliseconds"),
                    "t_monotonic": time.perf_counter(),
                    **core,
                }
                if args.tactile == "summary":
                    snapshot["tactile_summary"] = read_tactile_summary(client)

                should_abort, warnings = guard.evaluate(core)
                snapshot["should_abort"] = should_abort
                snapshot["warnings"] = warnings

                if warnings:
                    warning_count += 1
                if should_abort:
                    abort_flag_count += 1

                row = flatten(snapshot)
                if writer is None:
                    writer = csv.DictWriter(csv_f, fieldnames=list(row.keys()))
                    writer.writeheader()
                writer.writerow(row)

                monotonic_times.append(float(snapshot["t_monotonic"]))
                if not args.quiet:
                    temp_max = max(core.get("temp", [0]))
                    print(
                        f"[{snapshot['timestamp']}] 温度最高={temp_max}C 告警条数={len(warnings)} 中止建议={int(should_abort)}"
                    )

                elapsed = time.time() - loop_begin
                sleep_s = interval - elapsed
                if sleep_s > 0:
                    time.sleep(sleep_s)

    except KeyboardInterrupt:
        print("用户中断采集。")
    except Exception as exc:
        print(f"[错误] 采集失败: {exc}")
    finally:
        timing = summarize_timing(monotonic_times, args.hz)
        report = {
            "finished_at": datetime.now().isoformat(timespec="seconds"),
            "timing": timing,
            "warning_count": warning_count,
            "abort_flag_count": abort_flag_count,
            "paths": {
                "session_dir": session_dir,
                "meta": meta_path,
                "samples_csv": csv_path,
            },
        }
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"报告输出: {report_path}")
        print(
            f"采样数={int(timing['sample_count'])} 实际频率={timing['actual_hz']:.2f}Hz 估算丢帧率={timing['estimated_drop_ratio']:.3%}"
        )


if __name__ == "__main__":
    main()

