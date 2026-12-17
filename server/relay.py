"""《碳链》联机中继服务器：纯标准库 asyncio WebSocket（RFC 6455）。

只按 6 位房间码把文本消息转发给同房间的另一端：不运行游戏规则、不落盘、无账号。
启动：python server/relay.py [--host 0.0.0.0] [--port 8765]
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import logging
import os
import secrets
import struct
import threading
from typing import Any

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
ROOM_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
ROOM_CODE_LEN = 6
MAX_ROOMS = 500
MAX_MESSAGE_BYTES = 65536
HANDSHAKE_TIMEOUT = 10.0
LOG = logging.getLogger("carbon-chain-relay")


class _ProtocolError(Exception):
    """违反 RFC 6455 的帧，携带应回送的关闭码。"""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = int(code)


class _Conn:
    """一条已握手的客户端连接及其所在房间/角色。"""

    __slots__ = ("reader", "writer", "lock", "room", "role", "closed")

    def __init__(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self.reader = reader
        self.writer = writer
        self.lock = asyncio.Lock()
        self.room: str | None = None
        self.role: str | None = None
        self.closed = False


def normalize_room_code(value: Any) -> str | None:
    """把客户端输入的房间码归一为 6 位大写字母数字；非法返回 None。"""
    if not isinstance(value, str):
        return None
    code = value.strip().upper()
    if len(code) != ROOM_CODE_LEN or not code.isascii() or not code.isalnum():
        return None
    return code


class RelayServer:
    """房间中继：每房最多 2 人（host/guest），消息只在对端之间转发。"""

    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self.host = host
        self.port = int(port)
        self.rooms: dict[str, dict[str, _Conn | None]] = {}
        self._server: asyncio.AbstractServer | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._start_error: BaseException | None = None
        self._writers: set[asyncio.StreamWriter] = set()

    # ------------------------------------------------------------------ 生命周期

    @property
    def room_count(self) -> int:
        return len(self.rooms)

    @property
    def url(self) -> str:
        host = "127.0.0.1" if self.host in ("0.0.0.0", "", "::") else self.host
        return f"ws://{host}:{self.port}"

    def start_in_background(self) -> int:
        """在后台线程启动事件循环与服务，返回实际监听端口（port=0 时随机）。"""
        if self._thread is not None and self._thread.is_alive():
            return self.port
        self._ready.clear()
        self._start_error = None
        self._thread = threading.Thread(
            target=self._thread_main, name="carbon-chain-relay", daemon=True
        )
        self._thread.start()
        if not self._ready.wait(timeout=5.0):
            raise RuntimeError("relay server failed to start in time")
        if self._start_error is not None:
            raise RuntimeError(f"relay server failed to start: {self._start_error}")
        return self.port

    def stop(self) -> None:
        loop = self._loop
        thread = self._thread
        if loop is not None:
            try:
                loop.call_soon_threadsafe(loop.stop)
            except RuntimeError:
                pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5.0)
        self._thread = None
        self._loop = None
        self._server = None
        self._writers.clear()
        self.rooms.clear()

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self.start_async())
            self._ready.set()
            loop.run_forever()
        except BaseException as exc:  # noqa: BLE001 - 把启动失败告诉调用线程
            self._start_error = exc
            self._ready.set()
        finally:
            try:
                pending = [task for task in asyncio.all_tasks(loop) if not task.done()]
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(
                        asyncio.gather(*pending, return_exceptions=True)
                    )
                if self._server is not None:
                    self._server.close()
                    try:
                        loop.run_until_complete(
                            asyncio.wait_for(self._server.wait_closed(), 2.0)
                        )
                    except Exception:
                        pass
                for writer in list(self._writers):
                    try:
                        writer.close()
                    except Exception:
                        pass
                self._writers.clear()
            finally:
                loop.close()

    # ------------------------------------------------------------------ asyncio 入口

    async def start_async(self) -> int:
        """在当前事件循环里开始监听，返回实际端口。"""
        self._loop = asyncio.get_running_loop()
        self._server = await asyncio.start_server(
            self._handle_client, self.host, self.port
        )
        sockets = self._server.sockets or []
        if sockets:
            self.port = int(sockets[0].getsockname()[1])
        return self.port

    async def serve_forever(self) -> None:
        await self.start_async()
        assert self._server is not None
        async with self._server:
            await self._server.serve_forever()

    async def close_async(self) -> None:
        self._server = None
        for conn in self._all_conns():
            try:
                await self._send_close(conn, 1001)
            except Exception:
                pass
        for writer in list(self._writers):
            try:
                writer.close()
            except Exception:
                pass
        self._writers.clear()
        self.rooms.clear()

    def _all_conns(self) -> list[_Conn]:
        conns: list[_Conn] = []
        for entry in self.rooms.values():
            for conn in entry.values():
                if conn is not None:
                    conns.append(conn)
        return conns

    # ------------------------------------------------------------------ 连接处理

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        conn = _Conn(reader, writer)
        self._writers.add(writer)
        try:
            ok = await self._handshake(reader, writer)
            if ok:
                await self._pump(conn)
        except (ConnectionError, asyncio.IncompleteReadError, asyncio.CancelledError):
            pass
        except Exception:  # noqa: BLE001 - 客户端异常不应带崩整个中继
            LOG.exception("relay client handler error")
        finally:
            try:
                await self._detach(conn)
            except Exception:
                pass
            self._writers.discard(writer)
            try:
                writer.close()
                await asyncio.wait_for(writer.wait_closed(), 2.0)
            except Exception:
                pass

    async def _handshake(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> bool:
        """完成 HTTP 升级握手；/health 返回 200 ok，非 WebSocket 请求回 426。"""
        try:
            raw = await asyncio.wait_for(
                reader.readuntil(b"\r\n\r\n"), timeout=HANDSHAKE_TIMEOUT
            )
        except (
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
            asyncio.TimeoutError,
            ConnectionError,
        ):
            return False
        if len(raw) > 8192:
            return False
        try:
            text = raw.decode("iso-8859-1")
        except Exception:
            return False
        lines = text.split("\r\n")
        request = lines[0].split(" ")
        if len(request) < 2 or request[0].upper() != "GET":
            await self._send_http(writer, "400 Bad Request", "Bad Request")
            return False
        path = request[1].split("?", 1)[0]
        headers: dict[str, str] = {}
        for line in lines[1:]:
            if ":" not in line:
                continue
            name, value = line.split(":", 1)
            headers[name.strip().lower()] = value.strip()
        upgrade = headers.get("upgrade", "").lower()
        key = headers.get("sec-websocket-key", "")
        if path == "/health" and "websocket" not in upgrade:
            await self._send_http(writer, "200 OK", "ok")
            return False
        if "websocket" not in upgrade or not key:
            await self._send_http(writer, "426 Upgrade Required", "WebSocket required")
            return False
        accept = base64.b64encode(
            hashlib.sha1((key + WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
        writer.write(
            b"HTTP/1.1 101 Switching Protocols\r\n"
            b"Upgrade: websocket\r\n"
            b"Connection: Upgrade\r\n"
            + f"Sec-WebSocket-Accept: {accept}\r\n\r\n".encode("ascii")
        )
        await writer.drain()
        return True

    @staticmethod
    async def _send_http(writer: asyncio.StreamWriter, status: str, body: str) -> None:
        payload = body.encode("utf-8")
        head = (
            f"HTTP/1.1 {status}\r\n"
            "Content-Type: text/plain; charset=utf-8\r\n"
            f"Content-Length: {len(payload)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("ascii")
        try:
            writer.write(head + payload)
            await writer.drain()
        except ConnectionError:
            pass

    async def _pump(self, conn: _Conn) -> None:
        """循环读取客户端帧（文本消息、分片、ping/pong/close）并分发。"""
        frag_opcode: int | None = None
        frag_buf = bytearray()
        while not conn.closed:
            try:
                frame = await self._read_frame(conn.reader)
            except _ProtocolError as exc:
                await self._send_close(conn, exc.code)
                break
            if frame is None:
                break
            fin, opcode, payload = frame
            if opcode == 0x8:
                code = 1000
                if len(payload) >= 2:
                    code = struct.unpack("!H", payload[:2])[0]
                await self._send_close(conn, code)
                break
            if opcode == 0x9:
                await self._send_frame(conn, 0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode == 0x0:
                if frag_opcode is None:
                    await self._send_close(conn, 1002)
                    break
                frag_buf.extend(payload)
                if len(frag_buf) > MAX_MESSAGE_BYTES:
                    await self._send_close(conn, 1009)
                    break
                if fin:
                    await self._dispatch(conn, frag_opcode, bytes(frag_buf))
                    frag_opcode = None
                    frag_buf.clear()
                continue
            if opcode in (0x1, 0x2):
                if fin:
                    await self._dispatch(conn, opcode, payload)
                else:
                    frag_opcode = opcode
                    frag_buf = bytearray(payload)
                continue
            await self._send_close(conn, 1002)
            break

    @staticmethod
    async def _read_frame(
        reader: asyncio.StreamReader,
    ) -> tuple[bool, int, bytes] | None:
        """读一帧并解掩码；对端正常关闭返回 None，协议错误抛 _ProtocolError。"""
        try:
            head = await reader.readexactly(2)
        except (asyncio.IncompleteReadError, ConnectionError):
            return None
        b1, b2 = head[0], head[1]
        fin = bool(b1 & 0x80)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        try:
            if length == 126:
                length = struct.unpack("!H", await reader.readexactly(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", await reader.readexactly(8))[0]
            if length > MAX_MESSAGE_BYTES:
                raise _ProtocolError(1009)
            if not masked:
                raise _ProtocolError(1002)
            mask = await reader.readexactly(4)
            payload = await reader.readexactly(length) if length else b""
        except (asyncio.IncompleteReadError, ConnectionError):
            return None
        if length:
            payload = bytes(
                byte ^ mask[index & 3] for index, byte in enumerate(payload)
            )
        return fin, opcode, payload

    # ------------------------------------------------------------------ 收发

    async def _send_frame(self, conn: _Conn, opcode: int, payload: bytes) -> None:
        """发送一帧（服务端不掩码）。"""
        async with conn.lock:
            if conn.closed:
                return
            header = bytearray()
            header.append(0x80 | opcode)
            size = len(payload)
            if size < 126:
                header.append(size)
            elif size < 65536:
                header.append(126)
                header.extend(struct.pack("!H", size))
            else:
                header.append(127)
                header.extend(struct.pack("!Q", size))
            try:
                conn.writer.write(bytes(header) + payload)
                await conn.writer.drain()
            except (ConnectionError, RuntimeError):
                conn.closed = True

    async def _send_close(self, conn: _Conn, code: int) -> None:
        await self._send_frame(conn, 0x8, struct.pack("!H", int(code)))

    async def _send_json(self, conn: _Conn, obj: dict[str, Any]) -> None:
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        await self._send_frame(conn, 0x1, text.encode("utf-8"))

    # ------------------------------------------------------------------ 协议

    async def _dispatch(self, conn: _Conn, opcode: int, data: bytes) -> None:
        if opcode != 0x1:
            return
        try:
            msg = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            await self._send_json(conn, {"t": "error", "code": "bad_request"})
            return
        if not isinstance(msg, dict):
            await self._send_json(conn, {"t": "error", "code": "bad_request"})
            return
        kind = msg.get("t")
        if kind == "create":
            await self._on_create(conn)
        elif kind == "join":
            await self._on_join(conn, msg.get("room"))
        elif kind == "to_peer":
            peer = self._peer_of(conn)
            if peer is None:
                await self._send_json(conn, {"t": "error", "code": "no_peer"})
            else:
                await self._send_json(peer, {"t": "peer", "data": msg.get("data")})
        elif kind == "leave":
            await self._detach(conn)
        elif kind == "ping":
            await self._send_json(conn, {"t": "pong"})
        else:
            await self._send_json(conn, {"t": "error", "code": "bad_request"})

    def _new_room_code(self) -> str | None:
        if len(self.rooms) >= MAX_ROOMS:
            return None
        for _ in range(64):
            code = "".join(secrets.choice(ROOM_ALPHABET) for _ in range(ROOM_CODE_LEN))
            if code not in self.rooms:
                return code
        return None

    async def _on_create(self, conn: _Conn) -> None:
        if conn.room is not None:
            await self._send_json(conn, {"t": "error", "code": "already_in_room"})
            return
        code = self._new_room_code()
        if code is None:
            await self._send_json(conn, {"t": "error", "code": "server_full"})
            return
        self.rooms[code] = {"host": conn, "guest": None}
        conn.room = code
        conn.role = "host"
        await self._send_json(conn, {"t": "created", "room": code})
        LOG.info("room %s created", code)

    async def _on_join(self, conn: _Conn, raw_room: Any) -> None:
        if conn.room is not None:
            await self._send_json(conn, {"t": "error", "code": "already_in_room"})
            return
        code = normalize_room_code(raw_room)
        if code is None:
            await self._send_json(conn, {"t": "error", "code": "bad_request"})
            return
        entry = self.rooms.get(code)
        if entry is None or entry.get("host") is None:
            await self._send_json(conn, {"t": "error", "code": "room_not_found"})
            return
        if entry.get("guest") is not None:
            await self._send_json(conn, {"t": "error", "code": "room_full"})
            return
        entry["guest"] = conn
        conn.room = code
        conn.role = "guest"
        await self._send_json(conn, {"t": "joined", "room": code})
        host = entry.get("host")
        if host is not None:
            await self._send_json(host, {"t": "peer_joined"})
        LOG.info("room %s joined", code)

    def _peer_of(self, conn: _Conn) -> _Conn | None:
        if conn.room is None:
            return None
        entry = self.rooms.get(conn.room)
        if entry is None:
            return None
        if conn.role == "host":
            return entry.get("guest")
        if conn.role == "guest":
            return entry.get("host")
        return None

    async def _detach(self, conn: _Conn) -> None:
        """离开/断线：通知对端 peer_left；房主离开销毁房间，加入者离开房间保留。"""
        code = conn.room
        role = conn.role
        conn.room = None
        conn.role = None
        if code is None:
            return
        entry = self.rooms.get(code)
        if entry is None:
            return
        if role == "host" and entry.get("host") is conn:
            guest = entry.get("guest")
            self.rooms.pop(code, None)
            if guest is not None:
                guest.room = None
                guest.role = None
                await self._send_json(guest, {"t": "peer_left"})
            LOG.info("room %s closed", code)
        elif role == "guest" and entry.get("guest") is conn:
            entry["guest"] = None
            host = entry.get("host")
            if host is not None:
                await self._send_json(host, {"t": "peer_left"})


async def _run(args: argparse.Namespace) -> None:
    relay = RelayServer(args.host, args.port)
    port = await relay.start_async()
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "", "::") else args.host
    LOG.info(
        "[carbon-chain-relay] listening on ws://%s:%d (health http://%s:%d/health)",
        args.host,
        port,
        display_host,
        port,
    )
    assert relay._server is not None
    try:
        async with relay._server:
            await relay._server.serve_forever()
    finally:
        await relay.close_async()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Carbon Chain online relay server (WebSocket, stdlib only)"
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("HOST", "0.0.0.0"),
        help="listen address (default 0.0.0.0, env HOST)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "8765")),
        help="listen port (default 8765, env PORT)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="[%(asctime)s] %(message)s", datefmt="%H:%M:%S"
    )
    try:
        asyncio.run(_run(args))
    except KeyboardInterrupt:
        LOG.info("[carbon-chain-relay] stopped")


if __name__ == "__main__":
    main()
