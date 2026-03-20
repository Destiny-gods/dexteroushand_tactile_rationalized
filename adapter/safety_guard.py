from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass
class SafetyThresholds:
    temperature_alarm_c: int = 70
    temperature_abort_c: int = 80
    force_abs_alarm: int = 3000


class ReadOnlySafetyGuard:
    """
    只读侧安全监测器。

    该守卫不会发送任何控制命令，只输出告警与中止建议。
    """

    def __init__(self, thresholds: SafetyThresholds | None = None) -> None:
        self.thresholds = thresholds or SafetyThresholds()

    def evaluate(self, snapshot: Dict[str, List[int]]) -> Tuple[bool, List[str]]:
        warnings: List[str] = []
        should_abort = False

        temps = snapshot.get("temp", [])
        err_code = snapshot.get("err_code", [])
        force_act = snapshot.get("force_act", [])

        if any(v != 0 for v in err_code):
            warnings.append(f"检测到非零故障码: {err_code}")
            should_abort = True

        if temps:
            tmax = max(temps)
            if tmax >= self.thresholds.temperature_abort_c:
                warnings.append(
                    f"温度超过中止阈值: max={tmax}C >= {self.thresholds.temperature_abort_c}C"
                )
                should_abort = True
            elif tmax >= self.thresholds.temperature_alarm_c:
                warnings.append(
                    f"温度超过告警阈值: max={tmax}C >= {self.thresholds.temperature_alarm_c}C"
                )

        if force_act:
            fmax = max(abs(v) for v in force_act)
            if fmax >= self.thresholds.force_abs_alarm:
                warnings.append(
                    f"受力超过告警阈值: |force|max={fmax} >= {self.thresholds.force_abs_alarm}"
                )

        return should_abort, warnings
