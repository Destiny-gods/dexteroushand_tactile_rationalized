from __future__ import annotations

import argparse
import socket
import sys


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Modbus TCP 快速连通性诊断。")
    p.add_argument("--host", default="192.168.11.210")
    p.add_argument("--port", type=int, default=6000)
    p.add_argument("--timeout", type=float, default=2.0)
    return p.parse_args()


def main() -> None:
    args = parse_args()
    print(f"Python 版本: {sys.version}")

    try:
        import pymodbus  # noqa: F401
        print("pymodbus: 正常")
    except Exception as exc:
        print(f"pymodbus: 异常 ({exc})")
        return

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(args.timeout)
    try:
        s.connect((args.host, args.port))
        print(f"TCP 连接: 成功 -> {args.host}:{args.port}")
    except Exception as exc:
        print(f"TCP 连接: 失败 -> {args.host}:{args.port} ({exc})")
    finally:
        s.close()


if __name__ == "__main__":
    main()
