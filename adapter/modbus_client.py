from __future__ import annotations

from dataclasses import dataclass
import time
from typing import List, Optional

try:
    # pymodbus 3.x 及以上
    from pymodbus.client import ModbusTcpClient  # type: ignore
except Exception:  # pragma: no cover
    # pymodbus 2.x 兼容导入
    from pymodbus.client.sync import ModbusTcpClient  # type: ignore


class ModbusReadError(RuntimeError):
    """Modbus 多次重试后仍读取失败时抛出。"""


@dataclass
class ModbusSettings:
    host: str = "192.168.11.210"
    port: int = 6000
    unit_id: int = 1
    timeout_s: float = 1.0
    retries: int = 3
    reconnect_backoff_s: float = 0.2
    verbose: bool = True
    allow_writes: bool = False


class SafeModbusClient:
    """
    只读 Modbus TCP 客户端封装。

    说明：
    - 默认仅做保持寄存器读取。
    - 如需写寄存器，必须在配置中显式开启 `allow_writes=True`。
    - 设计目标是“默认安全、显式授权写入”。
    """

    def __init__(self, settings: ModbusSettings) -> None:
        self.settings = settings
        self._client: Optional[ModbusTcpClient] = None

    def connect(self) -> None:
        if self.settings.verbose:
            print(
                f"[modbus] connecting to {self.settings.host}:{self.settings.port} "
                f"(unit_id={self.settings.unit_id})"
            )
        self._client = ModbusTcpClient(
            self.settings.host,
            port=self.settings.port,
            timeout=self.settings.timeout_s,
        )
        if not self._client.connect():
            raise ConnectionError(
                f"连接 Modbus TCP 失败: {self.settings.host}:{self.settings.port}"
            )
        if self.settings.verbose:
            print("[modbus] connected")

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
        self._client = None

    def __enter__(self) -> "SafeModbusClient":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def read_holding_registers(self, address: int, count: int) -> List[int]:
        """
        从 `address` 开始读取 `count` 个寄存器，内部自动分块与重试。
        """
        if count <= 0:
            return []

        if self._client is None:
            raise RuntimeError("客户端未连接。")

        remaining = count
        cursor = address
        out: List[int] = []
        while remaining > 0:
            chunk = min(125, remaining)  # FC03 常见单次最大读取数量
            out.extend(self._read_chunk(cursor, chunk))
            cursor += chunk
            remaining -= chunk
        return out

    def write_registers(self, address: int, values: List[int]) -> None:
        """
        写入寄存器（需要 settings.allow_writes=True）。
        """
        if not self.settings.allow_writes:
            raise PermissionError("当前客户端未开启写权限（allow_writes=False）。")
        if self._client is None:
            raise RuntimeError("客户端未连接。")
        if not values:
            return
        if len(values) > 123:
            raise ValueError("单次写入寄存器数量过大，建议 <= 123。")

        payload = [int(v) & 0xFFFF for v in values]
        response = self._write_with_compat(address, payload)
        if response is None:
            raise ModbusReadError("写寄存器响应为空。")
        if hasattr(response, "isError") and response.isError():
            raise ModbusReadError(f"写寄存器失败: {response}")

    def write_single_register(self, address: int, value: int) -> None:
        """
        写单寄存器便捷函数（需要 settings.allow_writes=True）。
        """
        self.write_registers(address, [value])

    def _read_chunk(self, address: int, count: int) -> List[int]:
        last_error: Optional[Exception] = None
        for _ in range(self.settings.retries):
            try:
                response = self._read_with_compat(address, count)
                if response is None:
                    raise ModbusReadError("Modbus 响应为空。")
                if hasattr(response, "isError") and response.isError():
                    raise ModbusReadError(f"Modbus 错误响应: {response}")
                registers = getattr(response, "registers", None)
                if registers is None:
                    raise ModbusReadError("响应中缺少 'registers' 字段。")
                if len(registers) != count:
                    raise ModbusReadError(
                        f"读取数量不匹配: 期望={count}, 实际={len(registers)}"
                    )
                return list(registers)
            except Exception as exc:  # pragma: no cover - 真实硬件运行路径
                last_error = exc
                self._reconnect()
                time.sleep(self.settings.reconnect_backoff_s)
        raise ModbusReadError(
            f"读取失败: address={address}, count={count}, error={last_error}"
        )

    def _read_with_compat(self, address: int, count: int):
        """
        同时兼容 pymodbus v2/v3 参数名：
        - v3: slave=
        - v2: unit=
        """
        assert self._client is not None
        for kwargs in (
            {"slave": self.settings.unit_id},
            {"unit": self.settings.unit_id},
            {},
        ):
            try:
                return self._client.read_holding_registers(
                    address=address,
                    count=count,
                    **kwargs,
                )
            except TypeError:
                continue
        return None

    def _write_with_compat(self, address: int, values: List[int]):
        """
        同时兼容 pymodbus v2/v3 写寄存器参数名。
        """
        assert self._client is not None
        for kwargs in (
            {"slave": self.settings.unit_id},
            {"unit": self.settings.unit_id},
            {},
        ):
            try:
                return self._client.write_registers(
                    address=address,
                    values=values,
                    **kwargs,
                )
            except TypeError:
                continue
        return None

    def _reconnect(self) -> None:
        if self.settings.verbose:
            print("[modbus] reconnecting...")
        try:
            self.close()
        finally:
            self.connect()
