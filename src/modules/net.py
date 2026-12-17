"""联机客户端网络层：最小 WebSocket 客户端 + 中继客户端。

桌面/局域网用 WsConnection（socket/ssl，手写 RFC 6455 握手与帧），由后台线程负责
建连与收包；网页版（pygbag）用 JsWsConnection 包装浏览器 WebSocket（web/cc_net.js
注入的 window.ccNet），完全在主线程轮询——pygbag 的绿线程不会真正并发，若用
threading.Event 等同步原语会阻塞单线程事件循环。RelayClient 在主线程每帧调用
poll_events() 取事件（网页下同时推进连接状态机），不阻塞画面。
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import ssl
import struct
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_FRAME_BYTES = 1 << 20
RECV_CHUNK = 4096

Sink = Callable[[str, Any], None]


def parse_ws_url(url: str) -> tuple[bool, str, int, str]:
    """解析 ws:// 或 wss:// 地址，返回 (是否加密, 主机, 端口, 路径)。"""
    raw = (url or "").strip()
    if "://" not in raw:
        raise ValueError("missing scheme")
    scheme, rest = raw.split("://", 1)
    scheme = scheme.lower()
    if scheme not in ("ws", "wss"):
        raise ValueError("unsupported scheme")
    secure = scheme == "wss"
    default_port = 443 if secure else 80
    slash = rest.find("/")
    if slash >= 0:
        hostport, path = rest[:slash], rest[slash:]
    else:
        hostport, path = rest, "/"
    if "@" in hostport:
        hostport = hostport.rsplit("@", 1)[1]
    if hostport.startswith("["):
        end = hostport.find("]")
        if end < 0:
            raise ValueError("bad host")
        host = hostport[1:end]
        tail = hostport[end + 1 :]
        if tail.startswith(":"):
            port = int(tail[1:]) if tail[1:] else default_port
        elif tail:
            raise ValueError("bad host")
        else:
            port = default_port
    elif ":" in hostport:
        host, _, port_text = hostport.rpartition(":")
        port = int(port_text) if port_text else default_port
    else:
        host, port = hostport, default_port
    if not host:
        raise ValueError("missing host")
    if not 0 < port < 65536:
        raise ValueError("bad port")
    return secure, host, port, path or "/"


def encode_msg(obj: dict[str, Any]) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def decode_msg(text: str) -> dict[str, Any] | None:
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return None
    return obj if isinstance(obj, dict) else None


def mask_payload(payload: bytes, mask: bytes) -> bytes:
    """RFC 6455 掩码：用大整数异或一次完成整段字节变换。"""
    size = len(payload)
    if not size:
        return b""
    key = (mask * (size // 4 + 1))[:size]
    return (int.from_bytes(payload, "big") ^ int.from_bytes(key, "big")).to_bytes(
        size, "big"
    )


def encode_client_frame(
    opcode: int, payload: bytes, mask: bytes | None = None
) -> bytes:
    """编码客户端发出的帧（FIN=1，必须掩码）。"""
    if mask is None:
        mask = os.urandom(4)
    size = len(payload)
    header = bytearray()
    header.append(0x80 | (opcode & 0x0F))
    if size < 126:
        header.append(0x80 | size)
    elif size < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", size))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", size))
    return bytes(header) + mask + mask_payload(payload, mask)


def websocket_accept(key: str) -> str:
    digest = hashlib.sha1((key + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


class _ConnectionBase:
    """两种连接共用的关闭上报（只上报一次）。"""

    _sink: Sink

    def _init_report(self) -> None:
        self._report_lock = threading.Lock()
        self._close_reported = False

    def _report_closed(self) -> None:
        with self._report_lock:
            if self._close_reported:
                return
            self._close_reported = True
        self._safely("closed", None)

    def _safely(self, kind: str, payload: Any) -> None:
        try:
            self._sink(kind, payload)
        except Exception:
            pass


class WsConnection(_ConnectionBase):
    """桌面/局域网用的最小 WebSocket 客户端：阻塞握手 + 后台线程收包。"""

    def __init__(self, url: str, sink: Sink, timeout: float = 5.0) -> None:
        self.url = url
        self._sink = sink
        self.timeout = float(timeout)
        self._sock: socket.socket | None = None
        self._buf = bytearray()
        self._send_lock = threading.Lock()
        self._closed = False
        self._thread: threading.Thread | None = None
        self._init_report()

    # ------------------------------------------------------------------ 连接

    def open(self) -> None:
        secure, host, port, path = parse_ws_url(self.url)
        try:
            sock = socket.create_connection((host, port), timeout=self.timeout)
        except OSError as exc:
            raise ConnectionError(str(exc)) from exc
        try:
            sock.settimeout(self.timeout)
            if secure:
                ctx = ssl.create_default_context()
                sock = ctx.wrap_socket(sock, server_hostname=host)
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            default_port = 443 if secure else 80
            host_header = host if port == default_port else f"{host}:{port}"
            if ":" in host and not host.startswith("["):
                host_header = (
                    f"[{host}]" if port == default_port else f"[{host}]:{port}"
                )
            request = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host_header}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            )
            sock.sendall(request.encode("ascii"))
            buf = bytearray()
            while b"\r\n\r\n" not in buf:
                chunk = sock.recv(RECV_CHUNK)
                if not chunk:
                    raise ConnectionError("connection closed during handshake")
                buf.extend(chunk)
                if len(buf) > 16384:
                    raise ConnectionError("handshake response too large")
            head, _, rest = bytes(buf).partition(b"\r\n\r\n")
            lines = head.decode("iso-8859-1").split("\r\n")
            status = lines[0].split(" ", 2)
            if len(status) < 2 or status[1] != "101":
                raise ConnectionError(f"unexpected status: {lines[0]}")
            headers: dict[str, str] = {}
            for line in lines[1:]:
                if ":" in line:
                    name, value = line.split(":", 1)
                    headers[name.strip().lower()] = value.strip()
            if headers.get("sec-websocket-accept") != websocket_accept(key):
                raise ConnectionError("bad Sec-WebSocket-Accept")
            self._buf = bytearray(rest)
            self._sock = sock
            sock.settimeout(None)
        except Exception:
            try:
                sock.close()
            except OSError:
                pass
            raise

    def start_reader(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._rx_loop, name="cc-ws-rx", daemon=True
        )
        self._thread.start()

    # ------------------------------------------------------------------ 接收

    def _recv_exact(self, size: int) -> bytes:
        while len(self._buf) < size:
            sock = self._sock
            if sock is None:
                raise ConnectionError("socket closed")
            try:
                chunk = sock.recv(max(RECV_CHUNK, size - len(self._buf)))
            except OSError as exc:
                raise ConnectionError(str(exc)) from exc
            if not chunk:
                raise ConnectionError("connection closed")
            self._buf.extend(chunk)
        data = bytes(self._buf[:size])
        del self._buf[:size]
        return data

    def _read_frame(self) -> tuple[bool, int, bytes]:
        head = self._recv_exact(2)
        fin = bool(head[0] & 0x80)
        opcode = head[0] & 0x0F
        masked = bool(head[1] & 0x80)
        length = head[1] & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._recv_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._recv_exact(8))[0]
        if length > MAX_FRAME_BYTES:
            raise ConnectionError("frame too large")
        mask = self._recv_exact(4) if masked else None
        payload = self._recv_exact(length) if length else b""
        if mask is not None:
            payload = mask_payload(payload, mask)
        return fin, opcode, payload

    def _read_message(self) -> tuple[int, bytes] | None:
        """读一条完整数据消息，顺带处理控制帧；收到关闭返回 None。"""
        opcode: int | None = None
        chunks = bytearray()
        while True:
            fin, op, payload = self._read_frame()
            if op == 0x8:
                self._send_frame(0x8, payload[:2] if payload else b"")
                return None
            if op == 0x9:
                self._send_frame(0xA, payload)
                continue
            if op == 0xA:
                continue
            if op == 0x0:
                if opcode is None:
                    return None
                chunks.extend(payload)
                if fin:
                    return opcode, bytes(chunks)
                continue
            if op in (0x1, 0x2):
                if fin:
                    return op, payload
                opcode = op
                chunks = bytearray(payload)
                continue
            return None

    def _rx_loop(self) -> None:
        try:
            while not self._closed:
                message = self._read_message()
                if message is None:
                    break
                opcode, payload = message
                if opcode != 0x1:
                    continue
                try:
                    text = payload.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                data = decode_msg(text)
                if data is not None:
                    self._safely("message", data)
        except (ConnectionError, OSError, ValueError):
            pass
        finally:
            self._report_closed()

    # ------------------------------------------------------------------ 发送/关闭

    def _send_frame(self, opcode: int, payload: bytes) -> bool:
        with self._send_lock:
            sock = self._sock
            if sock is None or self._closed:
                return False
            try:
                sock.sendall(encode_client_frame(opcode, payload))
                return True
            except OSError:
                return False

    def send_text(self, text: str) -> bool:
        return self._send_frame(0x1, text.encode("utf-8"))

    def close(self, code: int = 1000) -> None:
        with self._send_lock:
            was_closed = self._closed
            self._closed = True
            sock = self._sock
            if sock is not None and not was_closed:
                try:
                    sock.sendall(encode_client_frame(0x8, struct.pack("!H", int(code))))
                except OSError:
                    pass
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        self._sock = None
        if self._thread is None:
            self._report_closed()


class JsWsConnection:
    """网页版（pygbag）连接：包装 window.ccNet（web/cc_net.js 注入）。

    不使用线程/Event：begin_open() 只发起 WebSocket 连接，主线程每帧调用 poll()
    取回 ("open"|"error"|"close"|"message", payload) 事件列表，全程非阻塞。
    """

    def __init__(self, url: str, sink: Sink, timeout: float = 5.0) -> None:
        self.url = url
        self.timeout = float(timeout)
        self._closed = False
        self._opened = False
        self._failed = False
        self._shim: Any = None

    @staticmethod
    def _shim_from_window() -> Any:
        try:
            import platform as em_platform  # pygbag 提供的 emscripten platform
        except ImportError:
            return None
        window = getattr(em_platform, "window", None)
        return getattr(window, "ccNet", None) if window is not None else None

    def begin_open(self) -> None:
        """发起浏览器 WebSocket 连接（立即返回，结果由 poll 上报）。"""
        if self._closed:
            raise ConnectionError("connection closed")
        shim = self._shim_from_window()
        if shim is None:
            self._closed = True
            raise ConnectionError("window.ccNet unavailable")
        self._shim = shim
        try:
            shim.connect(self.url)
        except Exception as exc:
            self._closed = True
            raise ConnectionError(str(exc)) from exc

    def poll(self) -> list[tuple[str, Any]]:
        """取回浏览器端累积的事件；不阻塞，可在每帧调用。"""
        if self._closed or self._shim is None:
            return []
        try:
            raw = str(self._shim.poll() or "")
        except Exception:
            raw = ""
        out: list[tuple[str, Any]] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            data = decode_msg(line)
            if data is None:
                continue
            marker = data.get("t")
            if marker == "__open":
                if not self._opened and not self._failed:
                    self._opened = True
                    out.append(("open", None))
            elif marker == "__error":
                if not self._opened and not self._failed:
                    self._failed = True
                    out.append(("error", None))
            elif marker == "__close":
                if not self._opened:
                    if not self._failed:
                        self._failed = True
                        out.append(("error", None))
                    continue
                self._opened = False
                self._failed = True
                out.append(("close", None))
                break
            else:
                out.append(("message", data))
        return out

    def send_text(self, text: str) -> bool:
        if self._closed or self._shim is None:
            return False
        try:
            self._shim.send(str(text))
            return True
        except Exception:
            return False

    def close(self, code: int = 1000) -> None:
        if self._closed:
            return
        self._closed = True
        shim = self._shim
        self._shim = None
        if shim is not None:
            try:
                shim.close()
            except Exception:
                pass


def default_connection_factory(url: str, sink: Sink, timeout: float) -> Any:
    if sys.platform == "emscripten":
        return JsWsConnection(url, sink, timeout)
    return WsConnection(url, sink, timeout)


class RelayClient:
    """中继客户端：桌面版后台线程建连/收包；网页版（emscripten）纯主线程轮询。

    事件均为 dict 且带 "type"：
    connected / connect_failed / disconnected / created / joined / peer_joined /
    peer / peer_left / error / pong / ...（中继消息的 t 直接作为 type）。
    poll_events() 在主线程每帧调用；网页模式下它同时驱动连接状态机与超时判定。
    """

    def __init__(
        self,
        connection_factory: Callable[[str, Sink, float], Any] | None = None,
        timeout: float = 5.0,
        use_threads: bool | None = None,
    ) -> None:
        self._factory = connection_factory or default_connection_factory
        self.timeout = float(timeout)
        if use_threads is None:
            # pygbag 的绿线程不会真正并发，网络 I/O 只能由主线程每帧推进
            use_threads = sys.platform != "emscripten"
        self._threaded = bool(use_threads)
        self._lock = threading.Lock()
        self._events: list[dict[str, Any]] = []
        self._conn: Any = None
        self._conn_id = 0
        self._state = "idle"
        self._intent: dict[str, Any] | None = None
        self._deadline = 0.0

    # ------------------------------------------------------------------ 状态

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def is_open(self) -> bool:
        with self._lock:
            return self._state == "open" and self._conn is not None

    def poll_events(self) -> list[dict[str, Any]]:
        if not self._threaded:
            self._pump_polled()
        with self._lock:
            events = self._events
            self._events = []
        return events

    # ------------------------------------------------------------------ 连接

    def connect(
        self,
        url: str,
        intent: dict[str, Any] | None = None,
        purpose: str = "session",
    ) -> None:
        """连接中继；成功后自动发送 intent 首包（创建/加入房间）。"""
        self.close()
        with self._lock:
            self._conn_id += 1
            conn_id = self._conn_id
            self._state = "connecting"
            self._intent = dict(intent) if intent else None
            self._events.clear()
            purpose = purpose  # 仅保留给调试/扩展
            self._purpose = purpose
        if not self._threaded:
            self._begin_polled_connect(conn_id, url)
            return
        thread = threading.Thread(
            target=self._connect_worker,
            args=(conn_id, url),
            name="cc-net-connect",
            daemon=True,
        )
        thread.start()

    def create_room(self, url: str) -> None:
        self.connect(url, {"t": "create"}, purpose="lobby")

    def join_room(self, url: str, code: str) -> None:
        self.connect(
            url, {"t": "join", "room": str(code).strip().upper()}, purpose="lobby"
        )

    # ------------------------------------------------------------------ 网页轮询模式

    def _begin_polled_connect(self, conn_id: int, url: str) -> None:
        """网页模式：只发起连接并登记连接对象，结果由 poll_events 推进。"""
        conn = None
        try:
            conn = self._factory(
                url,
                lambda kind, payload: self._on_conn_event(conn_id, kind, payload),
                self.timeout,
            )
            conn.begin_open()
        except Exception:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
            with self._lock:
                if conn_id == self._conn_id:
                    self._state = "closed"
                    self._events.append({"type": "connect_failed"})
            return
        stale = False
        with self._lock:
            if conn_id != self._conn_id:
                stale = True
            else:
                self._conn = conn
                self._deadline = time.monotonic() + self.timeout
        if stale:
            try:
                conn.close()
            except Exception:
                pass

    def _polled_drop(self, conn: Any, conn_id: int) -> None:
        """网页模式：连接失败/断开/超时，统一收尾并投递事件。"""
        with self._lock:
            if conn_id != self._conn_id or self._conn is not conn:
                event_type = None
            elif self._state == "connecting":
                event_type = "connect_failed"
            elif self._state == "open":
                event_type = "disconnected"
            else:
                event_type = None
            if conn_id == self._conn_id and self._conn is conn:
                self._state = "closed"
                self._conn = None
                self._intent = None
                if event_type:
                    self._events.append({"type": event_type})
        try:
            conn.close()
        except Exception:
            pass

    def _pump_polled(self) -> None:
        with self._lock:
            conn = self._conn
            conn_id = self._conn_id
            state = self._state
            deadline = self._deadline
        if conn is None:
            return
        if state == "connecting" and time.monotonic() > deadline:
            self._polled_drop(conn, conn_id)
            return
        try:
            items = conn.poll()
        except Exception:
            items = []
        for kind, payload in items:
            if kind == "message":
                if isinstance(payload, dict):
                    self._on_conn_event(conn_id, "message", payload)
                continue
            if kind == "open":
                intent: dict[str, Any] | None = None
                with self._lock:
                    if (
                        conn_id != self._conn_id
                        or self._conn is not conn
                        or self._state != "connecting"
                    ):
                        continue
                    self._state = "open"
                    intent, self._intent = self._intent, None
                    self._events.append({"type": "connected"})
                if intent is not None:
                    try:
                        conn.send_text(encode_msg(intent))
                    except Exception:
                        pass
                continue
            # error / close / closed：未打开视为连接失败，已打开视为断开
            self._polled_drop(conn, conn_id)
            return

    # ------------------------------------------------------------------ 桌面线程模式

    def _connect_worker(self, conn_id: int, url: str) -> None:
        conn = None
        try:
            conn = self._factory(
                url,
                lambda kind, payload: self._on_conn_event(conn_id, kind, payload),
                self.timeout,
            )
            conn.open()
        except Exception:
            with self._lock:
                if conn_id == self._conn_id:
                    self._state = "closed"
                    self._events.append({"type": "connect_failed"})
            return
        with self._lock:
            stale = conn_id != self._conn_id
            if not stale:
                self._conn = conn
                self._state = "open"
                self._intent, intent = None, self._intent
                self._events.append({"type": "connected"})
        if stale:
            try:
                conn.close()
            except Exception:
                pass
            return
        try:
            conn.start_reader()
            if intent is not None:
                conn.send_text(encode_msg(intent))
        except Exception:
            pass

    def _on_conn_event(self, conn_id: int, kind: str, payload: Any) -> None:
        with self._lock:
            if conn_id != self._conn_id:
                return
            if kind == "message" and isinstance(payload, dict):
                name = payload.get("t")
                if not isinstance(name, str) or name == "pong":
                    return
                event: dict[str, Any] = {"type": name}
                for key, value in payload.items():
                    if key != "t":
                        event[key] = value
                self._events.append(event)
            elif kind == "closed":
                if self._state in ("open", "connecting"):
                    self._state = "closed"
                    self._conn = None
                    self._events.append({"type": "disconnected"})

    # ------------------------------------------------------------------ 发送/关闭

    def _send(self, obj: dict[str, Any]) -> bool:
        with self._lock:
            conn = self._conn
            state = self._state
        if conn is None or state != "open":
            return False
        try:
            return bool(conn.send_text(encode_msg(obj)))
        except Exception:
            return False

    def send_raw(self, obj: dict[str, Any]) -> bool:
        return self._send(obj)

    def send_to_peer(self, data: dict[str, Any]) -> bool:
        return self._send({"t": "to_peer", "data": data})

    def leave(self) -> None:
        self._send({"t": "leave"})
        self.close()

    def close(self) -> None:
        with self._lock:
            self._conn_id += 1
            conn = self._conn
            self._conn = None
            self._state = "closed"
            self._events.clear()
            self._intent = None
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
