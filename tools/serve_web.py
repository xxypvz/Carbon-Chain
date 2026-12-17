"""《碳链》网页版本地一键启动器。

用法（在项目根目录运行，或直接双击 start_web.bat）：
    python tools/serve_web.py                 # 自动构建 → 中继 → 静态服务 → 浏览器
    python tools/serve_web.py --no-open       # 不自动打开浏览器
    python tools/serve_web.py --rebuild       # 强制重新构建 build/web
    python tools/serve_web.py --port 8770 --relay-port 8765

行为：
- 静态目录为 build/web/；缺少 index.html（或传 --rebuild）时自动调用 build_web.py 构建；
- 8769 若已在提供本游戏页面则复用，被其他程序占用则从 8769 起顺延到空闲端口；
- 8765 若已有《碳链》中继（/health 返回 ok）则复用，否则启动 server/relay.py；
- 两者都无需本脚本启动时，打开浏览器后立即退出；否则保持运行直到 Ctrl+C。
"""

from __future__ import annotations

import argparse
import functools
import importlib.util
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_OUT_DIR = ROOT / "build" / "web"
BUILD_SCRIPT = ROOT / "tools" / "build_web.py"
RELAY_SCRIPT = ROOT / "server" / "relay.py"
DEFAULT_PORT = 8769
DEFAULT_RELAY_PORT = 8765
DEFAULT_RELAY_HOST = "127.0.0.1"
PORT_ATTEMPTS = 20
RELAY_START_TIMEOUT = 10.0
PAGE_MARKERS = ("cc-splash", "carbon_chain")

MIME_TYPES = {
    "": "application/octet-stream",
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".wasm": "application/wasm",
    ".whl": "application/octet-stream",
    ".apk": "application/octet-stream",
    ".gz": "application/gzip",
    ".data": "application/octet-stream",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".svg": "image/svg+xml",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".txt": "text/plain; charset=utf-8",
}


# ------------------------------------------------------------------ 探测


def _http_get(url: str, timeout: float = 1.0) -> str | None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            return resp.read(65536).decode("utf-8", errors="replace")
    except (OSError, urllib.error.URLError, ValueError):
        return None


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def serves_our_page(port: int, host: str = "127.0.0.1", timeout: float = 1.0) -> bool:
    body = _http_get(f"http://{host}:{int(port)}/index.html", timeout=timeout)
    if body is None:
        return False
    return all(marker in body for marker in PAGE_MARKERS)


def relay_ready(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    body = _http_get(f"http://{host}:{int(port)}/health", timeout=timeout)
    return body is not None and body.strip() == "ok"


def _can_bind(port: int, host: str = "127.0.0.1") -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((host, int(port)))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def choose_port(
    start: int, host: str = "127.0.0.1", attempts: int = PORT_ATTEMPTS
) -> tuple[int, bool]:
    """返回 (端口, 是否复用已有本游戏页面)；其他程序占用的端口自动跳过。"""
    for offset in range(max(1, int(attempts))):
        port = int(start) + offset
        if port_open(port, host):
            if serves_our_page(port, host):
                return port, True
            continue
        if _can_bind(port, host):
            return port, False
    raise RuntimeError(f"从 {start} 起连续 {attempts} 个端口都不可用")


def choose_relay_port(
    preferred: int,
    bind_host: str = DEFAULT_RELAY_HOST,
    probe_host: str = "127.0.0.1",
    attempts: int = PORT_ATTEMPTS,
) -> tuple[int, str]:
    """返回 (端口, 状态)：ready=已有中继可复用，free=空闲可启动。"""
    if relay_ready(preferred, probe_host):
        return int(preferred), "ready"
    if not port_open(preferred, probe_host) and _can_bind(preferred, bind_host):
        return int(preferred), "free"
    for offset in range(1, max(1, int(attempts)) + 1):
        port = int(preferred) + offset
        if not port_open(port, probe_host) and _can_bind(port, bind_host):
            return port, "free"
    raise RuntimeError(f"从 {preferred} 起连续 {attempts} 个中继端口都不可用")


# ------------------------------------------------------------------ 构建与服务


def ensure_build(force: bool = False) -> Path:
    index = WEB_OUT_DIR / "index.html"
    if index.is_file() and not force:
        return WEB_OUT_DIR
    if not BUILD_SCRIPT.is_file():
        raise FileNotFoundError(f"缺少构建脚本：{BUILD_SCRIPT}")
    spec = importlib.util.spec_from_file_location("cc_build_web", BUILD_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载 tools/build_web.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build_web()
    if not index.is_file():
        raise RuntimeError("构建完成但未找到 build/web/index.html")
    return WEB_OUT_DIR


class WebRequestHandler(SimpleHTTPRequestHandler):
    extensions_map = dict(MIME_TYPES)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass


class WebServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True


def make_server(
    root: Path, host: str = "127.0.0.1", port: int = DEFAULT_PORT
) -> WebServer:
    handler = functools.partial(WebRequestHandler, directory=str(root))
    return WebServer((host, int(port)), handler)


def start_relay(port: int, host: str = DEFAULT_RELAY_HOST) -> subprocess.Popen[bytes]:
    if not RELAY_SCRIPT.is_file():
        raise FileNotFoundError(f"缺少中继脚本：{RELAY_SCRIPT}")
    cmd = [sys.executable, str(RELAY_SCRIPT), "--host", host, "--port", str(int(port))]
    kwargs: dict[str, object] = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(
        cmd,
        cwd=str(ROOT),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **kwargs,
    )
    deadline = time.monotonic() + RELAY_START_TIMEOUT
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"中继进程提前退出（退出码 {proc.returncode}）")
        if relay_ready(port):
            return proc
        time.sleep(0.15)
    stop_process(proc)
    raise RuntimeError(f"中继启动超时（端口 {port}）")


def stop_process(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=3.0)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=2.0)
        except Exception:
            pass


def _cleanup(
    server: WebServer | None, relay_proc: subprocess.Popen[bytes] | None
) -> None:
    if server is not None:
        try:
            server.shutdown()
        except Exception:
            pass
        try:
            server.server_close()
        except Exception:
            pass
    stop_process(relay_proc)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="《碳链》网页版本地启动器")
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="静态服务起始端口（默认 8769）"
    )
    parser.add_argument(
        "--relay-port",
        type=int,
        default=DEFAULT_RELAY_PORT,
        help="联机中继端口（默认 8765）",
    )
    parser.add_argument(
        "--relay-host",
        default=DEFAULT_RELAY_HOST,
        help="中继监听地址（默认 127.0.0.1，局域网联机可用 0.0.0.0）",
    )
    parser.add_argument("--no-open", action="store_true", help="启动后不自动打开浏览器")
    parser.add_argument("--rebuild", action="store_true", help="强制重新构建 build/web")
    args = parser.parse_args(argv)

    print("[碳链] 检查网页版构建…")
    try:
        ensure_build(force=args.rebuild)
    except Exception as exc:
        print(f"[碳链] 构建失败：{exc}", file=sys.stderr)
        return 1

    try:
        web_port, reuse_web = choose_port(args.port)
    except Exception as exc:
        print(f"[碳链] 找不到可用静态端口：{exc}", file=sys.stderr)
        return 1
    try:
        relay_port, relay_state = choose_relay_port(args.relay_port, args.relay_host)
    except Exception as exc:
        print(f"[碳链] 找不到可用中继端口：{exc}", file=sys.stderr)
        return 1
    if relay_port != args.relay_port:
        print(
            f"[碳链] 端口 {args.relay_port} 被其他程序占用，联机中继改用 {relay_port}"
        )
        print(f"[碳链] 联机时如需手动填写，服务器地址为 ws://127.0.0.1:{relay_port}")

    server: WebServer | None = None
    relay_proc: subprocess.Popen[bytes] | None = None
    server_thread: threading.Thread | None = None
    try:
        if reuse_web:
            print(f"[碳链] 复用已在运行的网页服务：http://127.0.0.1:{web_port}/")
        else:
            server = make_server(WEB_OUT_DIR, port=web_port)
            server_thread = threading.Thread(
                target=server.serve_forever,
                kwargs={"poll_interval": 0.2},
                daemon=True,
            )
            server_thread.start()
            print(f"[碳链] 静态服务已启动：http://127.0.0.1:{web_port}/")
        if relay_state == "ready":
            print(f"[碳链] 复用已在运行的联机中继：ws://127.0.0.1:{relay_port}")
        else:
            relay_proc = start_relay(relay_port, args.relay_host)
            print(f"[碳链] 联机中继已启动：ws://127.0.0.1:{relay_port}")
    except Exception as exc:
        print(f"[碳链] 启动失败：{exc}", file=sys.stderr)
        _cleanup(server, relay_proc)
        return 1

    url = f"http://127.0.0.1:{web_port}/"
    if not args.no_open:
        try:
            webbrowser.open(url)
        except Exception:
            print(f"[碳链] 未能自动打开浏览器，请手动访问：{url}")
    if server is None and relay_state == "ready":
        return 0

    print("[碳链] 正在运行，按 Ctrl+C 可停止（关闭本窗口会同时停止本次启动的服务）")
    relay_reported = False
    try:
        while True:
            time.sleep(0.4)
            if relay_proc is not None and relay_proc.poll() is not None:
                relay_proc = None
                if not relay_reported:
                    print("[碳链] 联机中继进程已退出")
                    relay_reported = True
            if server is not None and (
                server_thread is None or not server_thread.is_alive()
            ):
                break
            if server is None and relay_proc is None:
                break
    except KeyboardInterrupt:
        print("\n[碳链] 正在停止…")
    finally:
        _cleanup(server, relay_proc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
