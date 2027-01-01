"""
=============================================================================
GEOMETRY GAMES - WARFARE RTS ONLINE RELAY SERVER (Render.com Ready)
=============================================================================
- 6자리 방 코드 기반 방당 최대 12인 실시간 중계 서버 (aiohttp WebSocket + HTTP 헬스체크)
- Render.com 무료 웹 서비스에 GitHub 연결만으로 즉시 배포 가능
- 로컬 테스트: python relay_server.py  (기본 ws://127.0.0.1:8765/ws)
=============================================================================
"""

import asyncio
import json
import os
import random
import time
from aiohttp import web, WSMsgType

DEFAULT_PLAYERS = 4
MAX_PLAYERS = 12


class RelayRoom:
    def __init__(self, code, host_ws, host_name, max_players=DEFAULT_PLAYERS):
        self.max_players = max_players
        self.code = code
        self.host_ws = host_ws
        self.host_name = host_name
        self.guests = {}  # Host occupies slot 0, guests occupy 1..11.
        self.in_game = False
        self.created_at = time.time()


class RelayServer:
    def __init__(self):
        self.rooms = {}  # code -> RelayRoom

    def _gen_code(self):
        for _ in range(100):
            c = f"{random.randint(100000, 999999)}"
            if c not in self.rooms:
                return c
        return f"{random.randint(100000, 999999)}"

    async def _send_json(self, ws, obj):
        if ws is None or ws.closed:
            return False
        try:
            await ws.send_str(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
            return True
        except Exception:
            return False

    async def _send_bytes(self, ws, data):
        if ws is None or ws.closed:
            return False
        try:
            await ws.send_bytes(data)
            return True
        except Exception:
            return False

    async def handle_health(self, request):
        return web.Response(
            text=f"GEOMETRY GAMES Relay Server Online | Active Rooms: {len(self.rooms)} | Max Players: {MAX_PLAYERS}",
            content_type="text/plain",
        )

    async def handle_ws(self, request):
        ws = web.WebSocketResponse(max_msg_size=8 * 1024 * 1024, heartbeat=20.0)
        await ws.prepare(request)

        role = None  # "host" | "guest"
        room = None
        my_slot = None

        try:
            # 첫 메시지로 create_room 또는 join_room 수신
            first_msg = await asyncio.wait_for(ws.receive(), timeout=10.0)
            if first_msg.type != WSMsgType.TEXT:
                await ws.close()
                return ws

            hello = json.loads(first_msg.data)
            htype = hello.get("type")

            if htype == "create_room":
                hname = str(hello.get("name", "호스트")).strip()[:16] or "호스트"
                code = self._gen_code()
                capacity = hello.get("max_players", DEFAULT_PLAYERS)
                if type(capacity) is not int or not 2 <= capacity <= MAX_PLAYERS:
                    await self._send_json(ws, {"type": "rejected", "reason": f"방 정원은 2~{MAX_PLAYERS}명으로 설정하세요."})
                    await ws.close()
                    return ws
                room = RelayRoom(code, ws, hname, capacity)
                self.rooms[code] = room
                role = "host"
                my_slot = 0
                await self._send_json(ws, {"type": "room_created", "code": code, "slot": 0, "max_players": capacity})

            elif htype == "join_room":
                code = str(hello.get("code", "")).strip()
                gname = str(hello.get("name", "플레이어")).strip()[:16] or "플레이어"
                room = self.rooms.get(code)
                if room is None or room.host_ws.closed:
                    await self._send_json(ws, {"type": "rejected", "reason": f"방 코드 [{code}]를 찾을 수 없습니다."})
                    await ws.close()
                    return ws
                if room.in_game:
                    await self._send_json(ws, {"type": "rejected", "reason": "이미 게임이 진행 중인 방입니다."})
                    await ws.close()
                    return ws
                assigned = None
                for sl in range(1, room.max_players):
                    if sl not in room.guests or room.guests[sl].closed:
                        assigned = sl
                        break
                if assigned is None:
                    await self._send_json(ws, {"type": "rejected", "reason": f"방이 가득 찼습니다. (최대 {room.max_players}인)"})
                    await ws.close()
                    return ws
                room.guests[assigned] = ws
                role = "guest"
                my_slot = assigned
                await self._send_json(ws, {"type": "joined_ok", "code": code, "slot": assigned, "max_players": room.max_players})
                await self._send_json(room.host_ws, {"type": "guest_joined", "slot": assigned, "name": gname})
            else:
                await ws.close()
                return ws

            # 메인 중계 루프
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except Exception:
                        continue
                    mtype = data.get("type")
                    if role == "host":
                        if mtype == "set_in_game":
                            room.in_game = bool(data.get("val", True))
                        elif mtype == "to_slot":
                            sl = int(data.get("slot", -1))
                            gws = room.guests.get(sl)
                            if gws and not gws.closed:
                                await self._send_json(gws, {"type": "from_host", "payload": data.get("payload")})
                        elif mtype == "broadcast":
                            payload = data.get("payload")
                            for sl, gws in list(room.guests.items()):
                                if not gws.closed:
                                    await self._send_json(gws, {"type": "from_host", "payload": payload})
                        elif mtype == "kick_slot":
                            sl = int(data.get("slot", -1))
                            gws = room.guests.pop(sl, None)
                            if gws and not gws.closed:
                                await self._send_json(gws, {"type": "kicked", "reason": "호스트가 방에서 내보냈습니다."})
                                await gws.close()
                    elif role == "guest":
                        if mtype == "to_host":
                            if room and not room.host_ws.closed:
                                await self._send_json(
                                    room.host_ws,
                                    {"type": "from_guest", "slot": my_slot, "payload": data.get("payload")},
                                )

                elif msg.type == WSMsgType.BINARY:
                    # 바이너리 스냅샷 프레임: 호스트 -> 모든 게스트 고속 브로드캐스트
                    if role == "host" and room:
                        raw = msg.data
                        for sl, gws in list(room.guests.items()):
                            if not gws.closed:
                                await self._send_bytes(gws, raw)

                elif msg.type in (WSMsgType.ERROR, WSMsgType.CLOSE):
                    break

        except Exception:
            pass
        finally:
            if room is not None:
                if role == "host":
                    self.rooms.pop(room.code, None)
                    for sl, gws in list(room.guests.items()):
                        if not gws.closed:
                            await self._send_json(gws, {"type": "host_closed", "reason": "호스트가 방을 닫았습니다."})
                            try:
                                await gws.close()
                            except Exception:
                                pass
                    room.guests.clear()
                elif role == "guest" and my_slot is not None:
                    if room.guests.get(my_slot) is ws:
                        del room.guests[my_slot]
                        if not room.host_ws.closed:
                            await self._send_json(room.host_ws, {"type": "guest_left", "slot": my_slot})
        return ws


def create_app():
    srv = RelayServer()
    app = web.Application()
    app.router.add_get("/", srv.handle_health)
    app.router.add_get("/ws", srv.handle_ws)
    from cube_web import app as cube
    app.router.add_get("/cube/ws",cube.socket)
    app.cleanup_ctx.append(cube.runner)
    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    print(f"[GEOMETRY GAMES] Relay Server starting on 0.0.0.0:{port} (/ws)")
    web.run_app(create_app(), host="0.0.0.0", port=port)
