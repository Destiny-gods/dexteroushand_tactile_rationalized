from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import json
import math
import os
import sys
import time
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from adapter.modbus_client import ModbusSettings, SafeModbusClient
from adapter.register_codec import TACTILE_BLOCKS, read_state_snapshot, read_tactile_words
from adapter.safety_guard import ReadOnlySafetyGuard, SafetyThresholds


FORCE_CALIB_REGISTER = 1009  # GESTURE_FORCE_CLB


@dataclass
class RunningStat:
    n: int = 0
    mean: float = 0.0
    m2: float = 0.0

    def update(self, x: float) -> None:
        self.n += 1
        delta = x - self.mean
        self.mean += delta / self.n
        delta2 = x - self.mean
        self.m2 += delta * delta2

    def std(self) -> float:
        if self.n < 2:
            return 0.0
        return math.sqrt(self.m2 / (self.n - 1))


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="力 + 触觉逐点基准采集/校准脚本。")
    p.add_argument("--host", default="192.168.11.210")
    p.add_argument("--port", type=int, default=6000)
    p.add_argument("--unit-id", type=int, default=1)
    p.add_argument("--hz", type=float, default=5.0, help="采样频率，建议 2~10Hz")
    p.add_argument("--duration", type=float, default=20.0, help="校准前基准采样时长（秒）")
    p.add_argument("--post-duration", type=float, default=20.0, help="触发硬件校准后的采样时长（秒）")
    p.add_argument("--trigger-force-clb", action="store_true", help="是否写寄存器 1009=1 触发硬件力校准")
    p.add_argument("--clb-wait", type=float, default=2.0, help="触发硬件力校准后等待时间（秒）")
    p.add_argument("--tag", default="", help="会话标签")
    p.add_argument("--operator", default="", help="操作者")
    p.add_argument("--note", default="", help="备注")
    p.add_argument("--out-dir", default="", help="输出目录，默认 ./calibration_sessions")
    p.add_argument("--temp-alarm", type=int, default=70)
    p.add_argument("--temp-abort", type=int, default=80)
    p.add_argument("--force-alarm", type=int, default=3000)
    p.add_argument("--quiet", action="store_true", help="减少日志输出")
    return p.parse_args()


def now_str() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def ensure_session_dir(base_dir: str, tag: str) -> str:
    if not base_dir:
        base_dir = os.path.join(PROJECT_ROOT, "calibration_sessions")
    os.makedirs(base_dir, exist_ok=True)
    suffix = f"_{tag}" if tag else ""
    path = os.path.join(base_dir, f"calib_{now_str()}{suffix}")
    os.makedirs(path, exist_ok=True)
    return path


def init_force_stats() -> List[RunningStat]:
    return [RunningStat() for _ in range(6)]


def init_tactile_stats() -> Dict[str, List[RunningStat]]:
    stats: Dict[str, List[RunningStat]] = {}
    for block_name, block in TACTILE_BLOCKS.items():
        words = (block["total_bytes"] + 1) // 2
        stats[block_name] = [RunningStat() for _ in range(words)]
    return stats


def update_stats(
    force_stats: List[RunningStat],
    tactile_stats: Dict[str, List[RunningStat]],
    force_values: List[int],
    tactile_values: Dict[str, List[int]],
) -> None:
    for i, v in enumerate(force_values[:6]):
        force_stats[i].update(float(v))

    for block_name, words in tactile_values.items():
        block_stats = tactile_stats[block_name]
        upto = min(len(block_stats), len(words))
        for i in range(upto):
            block_stats[i].update(float(words[i]))


def export_force_stats(force_stats: List[RunningStat]) -> Dict[str, List[float]]:
    return {
        "mean": [round(s.mean, 6) for s in force_stats],
        "std": [round(s.std(), 6) for s in force_stats],
        "count": [s.n for s in force_stats],
    }


def export_tactile_stats(tactile_stats: Dict[str, List[RunningStat]]) -> Dict[str, Dict[str, List[float]]]:
    out: Dict[str, Dict[str, List[float]]] = {}
    for block_name, stats in tactile_stats.items():
        out[block_name] = {
            "mean": [round(s.mean, 6) for s in stats],
            "std": [round(s.std(), 6) for s in stats],
            "count": [s.n for s in stats],
        }
    return out


def block_level_summary(tactile_export: Dict[str, Dict[str, List[float]]]) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for block_name, block in tactile_export.items():
        means = block.get("mean", [])
        stds = block.get("std", [])
        if not means:
            out[block_name] = {
                "point_count": 0.0,
                "mean_of_means": 0.0,
                "max_mean": 0.0,
                "mean_of_stds": 0.0,
            }
            continue
        out[block_name] = {
            "point_count": float(len(means)),
            "mean_of_means": float(sum(means) / len(means)),
            "max_mean": float(max(means)),
            "mean_of_stds": float(sum(stds) / len(stds)) if stds else 0.0,
        }
    return out


def summarize_phase(
    phase_name: str,
    force_export: Dict[str, List[float]],
    tactile_export: Dict[str, Dict[str, List[float]]],
    sample_count: int,
    duration_s: float,
    warning_count: int,
    abort_count: int,
) -> Dict[str, object]:
    actual_hz = sample_count / duration_s if duration_s > 0 else 0.0
    return {
        "phase": phase_name,
        "sample_count": sample_count,
        "duration_s": round(duration_s, 6),
        "actual_hz": round(actual_hz, 6),
        "warning_count": warning_count,
        "abort_count": abort_count,
        "force": force_export,
        "tactile_block_summary": block_level_summary(tactile_export),
    }


def run_phase(
    client: SafeModbusClient,
    guard: ReadOnlySafetyGuard,
    duration: float,
    hz: float,
    quiet: bool,
    phase_name: str,
) -> Tuple[Dict[str, List[float]], Dict[str, Dict[str, List[float]]], Dict[str, object]]:
    force_stats = init_force_stats()
    tactile_stats = init_tactile_stats()
    interval = 1.0 / max(hz, 0.1)
    warning_count = 0
    abort_count = 0
    sample_count = 0
    t_start = time.time()

    while (time.time() - t_start) < duration:
        loop_begin = time.time()

        core = read_state_snapshot(client)
        should_abort, warnings = guard.evaluate(core)
        if warnings:
            warning_count += 1
        if should_abort:
            abort_count += 1

        tactile_raw: Dict[str, List[int]] = {}
        for block_name in TACTILE_BLOCKS:
            tactile_raw[block_name] = read_tactile_words(client, block_name)

        update_stats(
            force_stats=force_stats,
            tactile_stats=tactile_stats,
            force_values=core.get("force_act", []),
            tactile_values=tactile_raw,
        )
        sample_count += 1

        if not quiet:
            force_abs_max = max((abs(v) for v in core.get("force_act", [])), default=0)
            print(
                f"[{phase_name}] sample={sample_count} force_abs_max={force_abs_max} warnings={len(warnings)} abort={int(should_abort)}"
            )

        elapsed = time.time() - loop_begin
        sleep_s = interval - elapsed
        if sleep_s > 0:
            time.sleep(sleep_s)

    phase_duration = time.time() - t_start
    force_export = export_force_stats(force_stats)
    tactile_export = export_tactile_stats(tactile_stats)
    phase_summary = summarize_phase(
        phase_name=phase_name,
        force_export=force_export,
        tactile_export=tactile_export,
        sample_count=sample_count,
        duration_s=phase_duration,
        warning_count=warning_count,
        abort_count=abort_count,
    )
    return force_export, tactile_export, phase_summary


def force_delta(pre: List[float], post: List[float]) -> List[float]:
    n = min(len(pre), len(post))
    return [round(post[i] - pre[i], 6) for i in range(n)]


def tactile_delta_summary(
    pre_tactile: Dict[str, Dict[str, List[float]]],
    post_tactile: Dict[str, Dict[str, List[float]]],
) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for block_name, pre_block in pre_tactile.items():
        post_block = post_tactile.get(block_name, {})
        pre_means = pre_block.get("mean", [])
        post_means = post_block.get("mean", [])
        n = min(len(pre_means), len(post_means))
        if n == 0:
            out[block_name] = {"mean_abs_delta": 0.0, "max_abs_delta": 0.0}
            continue
        deltas = [abs(post_means[i] - pre_means[i]) for i in range(n)]
        out[block_name] = {
            "mean_abs_delta": float(sum(deltas) / len(deltas)),
            "max_abs_delta": float(max(deltas)),
        }
    return out


def main() -> None:
    args = parse_args()
    session_dir = ensure_session_dir(args.out_dir, args.tag)
    meta_path = os.path.join(session_dir, "calibration_meta.json")
    report_path = os.path.join(session_dir, "calibration_report.json")
    offsets_path = os.path.join(session_dir, "tactile_offset_reference.json")

    meta = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "operator": args.operator,
        "tag": args.tag,
        "note": args.note,
        "args": vars(args),
    }
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"校准会话目录: {session_dir}")
    print("注意：触发硬件力校准前，请确保手掌张开且手指不接触物体。")

    settings = ModbusSettings(
        host=args.host,
        port=args.port,
        unit_id=args.unit_id,
        verbose=not args.quiet,
        allow_writes=args.trigger_force_clb,
    )
    guard = ReadOnlySafetyGuard(
        SafetyThresholds(
            temperature_alarm_c=args.temp_alarm,
            temperature_abort_c=args.temp_abort,
            force_abs_alarm=args.force_alarm,
        )
    )

    report: Dict[str, object] = {"meta_path": meta_path, "phases": []}
    pre_force: Dict[str, List[float]] = {}
    pre_tactile: Dict[str, Dict[str, List[float]]] = {}

    with SafeModbusClient(settings) as client:
        # 阶段一：校准前基准采样
        pre_force, pre_tactile, pre_summary = run_phase(
            client=client,
            guard=guard,
            duration=args.duration,
            hz=args.hz,
            quiet=args.quiet,
            phase_name="pre",
        )
        report["phases"].append(pre_summary)

        post_force: Optional[Dict[str, List[float]]] = None
        post_tactile: Optional[Dict[str, Dict[str, List[float]]]] = None

        # 可选：触发硬件力校准
        if args.trigger_force_clb:
            print(f"触发硬件力校准：写寄存器 {FORCE_CALIB_REGISTER}=1")
            client.write_single_register(FORCE_CALIB_REGISTER, 1)
            print(f"等待 {args.clb_wait}s 让硬件完成校准...")
            time.sleep(max(0.0, args.clb_wait))

            post_force, post_tactile, post_summary = run_phase(
                client=client,
                guard=guard,
                duration=args.post_duration,
                hz=args.hz,
                quiet=args.quiet,
                phase_name="post",
            )
            report["phases"].append(post_summary)

            report["force_mean_delta_post_minus_pre"] = force_delta(
                pre=pre_force.get("mean", []),
                post=post_force.get("mean", []),
            )
            report["tactile_mean_delta_summary"] = tactile_delta_summary(
                pre_tactile=pre_tactile,
                post_tactile=post_tactile,
            )

        # 输出“推荐偏置参考”
        # 规则：如存在 post，则推荐使用 post；否则使用 pre。
        tactile_offset_ref = {
            "source_phase": "post" if args.trigger_force_clb else "pre",
            "offset_mean_per_block": (post_tactile if post_tactile is not None else pre_tactile),
        }
        with open(offsets_path, "w", encoding="utf-8") as f:
            json.dump(tactile_offset_ref, f, ensure_ascii=False, indent=2)

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"校准报告: {report_path}")
    print(f"触觉偏置参考: {offsets_path}")
    if args.trigger_force_clb:
        print("已完成：校准前后对比（pre/post）。")
    else:
        print("已完成：仅校准前基准采样（pre）。")


if __name__ == "__main__":
    main()
