from __future__ import annotations

import argparse
import csv
from datetime import datetime
import os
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
    parser = argparse.ArgumentParser(
        description="灵巧手只读 Modbus 采集器（安全基线版）。"
    )
    parser.add_argument("--host", default="192.168.11.210")
    parser.add_argument("--port", type=int, default=6000)
    parser.add_argument("--unit-id", type=int, default=1)
    parser.add_argument("--hz", type=float, default=20.0)
    parser.add_argument(
        "--duration",
        type=float,
        default=0.0,
        help="采集时长（秒），0 表示持续运行直到 Ctrl+C",
    )
    parser.add_argument(
        "--csv",
        default="",
        help="CSV 输出路径，默认: ./logs/readonly_<timestamp>.csv",
    )
    parser.add_argument(
        "--tactile",
        choices=("none", "summary"),
        default="none",
        help="触觉读取模式",
    )
    parser.add_argument("--temp-alarm", type=int, default=70)
    parser.add_argument("--temp-abort", type=int, default=80)
    parser.add_argument("--force-alarm", type=int, default=3000)
    parser.add_argument("--quiet", action="store_true", help="减少连接日志输出")
    return parser.parse_args()


def ensure_csv_path(path: str) -> str:
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        return path
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(os.getcwd(), "logs")
    os.makedirs(out_dir, exist_ok=True)
    return os.path.join(out_dir, f"readonly_{ts}.csv")


def flatten(snapshot: Dict) -> Dict[str, object]:
    out: Dict[str, object] = {}
    out["timestamp"] = snapshot["timestamp"]
    for key in ("angle_act", "force_act", "current", "err_code", "status_code", "temp"):
        values: List[int] = snapshot.get(key, [])
        for i, v in enumerate(values):
            out[f"{key}_{i}"] = v
    tactile = snapshot.get("tactile_summary", {})
    if isinstance(tactile, dict):
        for block, stats in tactile.items():
            out[f"{block}_mean"] = round(float(stats.get("mean", 0.0)), 3)
            out[f"{block}_max"] = round(float(stats.get("max", 0.0)), 3)
            out[f"{block}_min"] = round(float(stats.get("min", 0.0)), 3)
            out[f"{block}_nonzero"] = int(float(stats.get("nonzero", 0.0)))
    out["warnings"] = " | ".join(snapshot.get("warnings", []))
    out["should_abort"] = int(bool(snapshot.get("should_abort", False)))
    return out


def print_brief(snapshot: Dict) -> None:
    ts = snapshot["timestamp"]
    temp = snapshot.get("temp", [])
    err = snapshot.get("err_code", [])
    force = snapshot.get("force_act", [])
    temp_max = max(temp) if temp else -1
    force_max = max((abs(v) for v in force), default=0)
    err_nonzero = sum(1 for v in err if v != 0)
    warn = snapshot.get("warnings", [])
    print(
        f"[{ts}] 最高温={temp_max}C 最大受力绝对值={force_max} 非零故障数={err_nonzero} "
        f"{'WARN=' + str(warn) if warn else ''}"
    )


def main() -> None:
    args = parse_args()
    csv_path = ensure_csv_path(args.csv)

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

    print(
        f"启动只读采集器 host={args.host}:{args.port} unit_id={args.unit_id} "
        f"hz={args.hz} duration={args.duration}s tactile={args.tactile}"
    )
    print(f"CSV 输出: {csv_path}")

    interval = 1.0 / max(args.hz, 0.1)
    start = time.time()
    writer = None
    csv_file = None
    sample_count = 0

    try:
        with SafeModbusClient(settings) as client:
            while True:
                t0 = time.time()
                if args.duration > 0 and (t0 - start) >= args.duration:
                    break

                core = read_state_snapshot(client)
                snapshot: Dict[str, object] = {
                    "timestamp": datetime.now().isoformat(timespec="milliseconds"),
                    **core,
                }

                if args.tactile == "summary":
                    snapshot["tactile_summary"] = read_tactile_summary(client)

                should_abort, warnings = guard.evaluate(core)
                snapshot["should_abort"] = should_abort
                snapshot["warnings"] = warnings

                row = flatten(snapshot)
                if writer is None:
                    csv_file = open(csv_path, "w", newline="", encoding="utf-8")
                    writer = csv.DictWriter(csv_file, fieldnames=list(row.keys()))
                    writer.writeheader()
                writer.writerow(row)
                sample_count += 1

                print_brief(snapshot)

                elapsed = time.time() - t0
                sleep_s = interval - elapsed
                if sleep_s > 0:
                    time.sleep(sleep_s)
    except KeyboardInterrupt:
        print("用户手动停止。")
    except Exception as exc:
        print(f"[错误] 采集器运行失败: {exc}")
        print(
            "[提示] 请检查：1) pymodbus 是否安装 2) host/port 是否可达 3) unit-id 是否正确。"
        )
    finally:
        if csv_file is not None:
            csv_file.close()
        print(f"结束。采样数量={sample_count}")


if __name__ == "__main__":
    main()
