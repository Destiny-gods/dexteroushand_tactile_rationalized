from __future__ import annotations

from dataclasses import dataclass
from statistics import mean
from typing import Dict, List

try:
    from .modbus_client import SafeModbusClient
except ImportError:  # pragma: no cover
    # 兼容“非包方式”直接运行脚本的场景。
    from modbus_client import SafeModbusClient  # type: ignore


@dataclass(frozen=True)
class RegisterSpec:
    name: str
    address: int
    count: int
    signed_16: bool = False
    packed_u8: bool = False


# 基于用户手册与你提供的示例脚本整理。
STATE_SPECS: List[RegisterSpec] = [
    RegisterSpec("angle_act", 1546, 6, signed_16=False),
    RegisterSpec("force_act", 1582, 6, signed_16=True),
    RegisterSpec("current", 1594, 6, signed_16=False),
    RegisterSpec("err_code", 1606, 3, packed_u8=True),
    RegisterSpec("status_code", 1612, 3, packed_u8=True),
    RegisterSpec("temp", 1618, 3, packed_u8=True),
]


TACTILE_BLOCKS = {
    "little_finger": {"start_address": 3000, "total_bytes": 370},
    "ring_finger": {"start_address": 3370, "total_bytes": 370},
    "middle_finger": {"start_address": 3740, "total_bytes": 370},
    "index_finger": {"start_address": 4110, "total_bytes": 370},
    "thumb": {"start_address": 4480, "total_bytes": 420},
    "palm": {"start_address": 4900, "total_bytes": 224},
}


def decode_signed_16(word: int) -> int:
    return word - 65536 if word >= 32768 else word


def decode_u8_pairs(words: List[int], expected_len: int = 6) -> List[int]:
    out: List[int] = []
    for w in words:
        out.append(w & 0xFF)
        out.append((w >> 8) & 0xFF)
    return out[:expected_len]


def read_state_snapshot(client: SafeModbusClient) -> Dict[str, List[int]]:
    """读取一帧核心状态快照。"""
    snapshot: Dict[str, List[int]] = {}
    for spec in STATE_SPECS:
        words = client.read_holding_registers(spec.address, spec.count)
        if spec.packed_u8:
            snapshot[spec.name] = decode_u8_pairs(words, expected_len=6)
        elif spec.signed_16:
            snapshot[spec.name] = [decode_signed_16(v) for v in words]
        else:
            snapshot[spec.name] = words
    return snapshot


def read_tactile_words(client: SafeModbusClient, block_name: str) -> List[int]:
    """读取指定触觉分区原始寄存器字。"""
    if block_name not in TACTILE_BLOCKS:
        raise KeyError(f"未知触觉分区: {block_name}")
    block = TACTILE_BLOCKS[block_name]
    words = (block["total_bytes"] + 1) // 2
    return client.read_holding_registers(block["start_address"], words)


def summarize_words(words: List[int]) -> Dict[str, float]:
    """对触觉原始字做轻量统计摘要。"""
    if not words:
        return {"mean": 0.0, "max": 0.0, "min": 0.0, "nonzero": 0.0}
    return {
        "mean": float(mean(words)),
        "max": float(max(words)),
        "min": float(min(words)),
        "nonzero": float(sum(1 for v in words if v != 0)),
    }


def read_tactile_summary(client: SafeModbusClient) -> Dict[str, Dict[str, float]]:
    """读取全部触觉分区并返回摘要。"""
    out: Dict[str, Dict[str, float]] = {}
    for name in TACTILE_BLOCKS:
        words = read_tactile_words(client, name)
        out[name] = summarize_words(words)
    return out
