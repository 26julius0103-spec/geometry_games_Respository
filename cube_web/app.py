"""Standalone room directory and 60 Hz Cube Fighters host."""
import asyncio, json, logging, math, os, random, secrets, sys, time
from pathlib import Path
from aiohttp import web, WSMsgType
from .engine.match import Match, KEYS, V
from .engine.defuse import Defuse
from .engine.data import AGENTS, MAPS
from .engine.bots import BotSession, Paths
from .engine import arsenal, weapon_fx

ROOT=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parents[1]))/"web"
ROOMS={}
CLIENTS=set()
LIMIT=int(os.getenv("CUBE_LIMIT","12"))

def xy(p):
    return [round(p.x),round(p.y)] if p is not None else None

def sight(p):
    angle=50 if p.veil else 75 if p.panic else 120
    return angle,34 if angle<120 else 75

def sees(m,p,pos):
    if p.blind:
        return False
    v=pos-p.pos
    angle,near=sight(p)
    if v.length_squared()>near*near and p.direction.dot(v)<v.length()*math.cos(math.radians(angle/2)):
        return False
    for b,r,_ in m.zones:
        if b.kind=="smoke" and (p.pos+v*max(0,min(1,(b.pos-p.pos).dot(v)/max(1,v.length_squared())))).distance_squared_to(b.pos)<r*r:
            return False
    return bool(p.flight) or not any(w.clipline(p.pos,pos) for w in m.walls)

def visible(m,p,q):
    return p.team==q.team or (not p.blind and (bool(q.reveal or q.silence) or (not q.stealth and sees(m,p,q.pos))))

class Room:
    def __init__(self,size,arena):
        self.id=secrets.token_hex(6)
        self.size,self.arena=size,arena
        self.users=[]
        self.match=None
        self.sounds=[]
        self.ai=None

    def info(self):
        return dict(id=self.id,host=self.users[0].name,size=self.size,map=self.arena,
                    count=len(self.users),active=bool(self.match))

    def cue(self,key,*args,**kw):
        if len(self.sounds)<10:
            self.sounds.append(key)

    def start(self,fill=False):
        if not self.users or any(u.agent is None for u in self.users):
            return
        if len(self.users)!=self.size and not fill:
            return
        roster=[u.agent for u in self.users]
        missing=self.size-len(roster)
        roster+=random.sample([k for k in AGENTS if k not in roster],missing)
        self.match=(Defuse(roster,self.arena,self.cue) if self.size>=6 else
                    Match(roster,self.arena,"quick",self.cue))
        self.ai=None
        if missing:
            self.ai=BotSession.__new__(BotSession)
            self.ai.rng=random.Random()
            self.ai.human=0
        self.prepare()

    def prepare(self):
        self.buy=1500 if self.size>=6 else 600
        for u in self.users:
            u.ready=False
            u.held=u.taps=0
        if self.ai:
            self.ai.prepare(self.match,range(len(self.users)))

    def step(self):
        m=self.match
        if not m or m.phase=="won":
            return
        down=set()
        targets=[None]*10
        for i,u in enumerate(self.users):
            bits=(u.held|u.taps) if time.monotonic()-u.stamp<.6 else 0
            down.update(k for j,k in enumerate(KEYS[i]) if bits & (1<<j))
            u.taps=0
            targets[i]=u.point
        if m.phase=="shop":
            self.buy-=1
            if self.size>=6:
                for p in m.players[len(self.users):]:
                    k=KEYS[p.side]
                    if abs(p.pos.y-m.gate_y(p.team))>30:
                        down.add(k[0 if p.team==m.attack else 1])
                    offset=(p.side//2-(self.size//2-1)/2)*105
                    dx=m.world[0]/2+offset-p.pos.x
                    if abs(dx)>6:
                        down.add(k[3 if dx>0 else 2])
                m.prepare_tick(down,targets)
            else:
                # Allow movement inside each starting strip without firing during buy time.
                for p in m.players:
                    k=KEYS[p.side]
                    if p.side>=len(self.users):
                        staging_y=(135 if p.side<2 else 265)
                        if abs(p.pos.y-staging_y)>5:
                            down.add(k[1 if p.pos.y<staging_y else 0])
                    m.move(p,down,targets[p.side])
                    p.pos.x=max(705,p.pos.x) if p.team else min(95,p.pos.x)
            if self.buy<=0 or all(u.ready for u in self.users):
                m.phase="battle"
                m.prep=0
                self.cue("equip")
            return
        if self.ai:
            ai=self.ai
            ai.frame+=1
            walls=(bool(m.clear),tuple(tuple(r) for r,_ in m.barriers))
            if ai.barriers!=walls:
                ai.navigation=Paths(m)
                ai.routes.clear()
                ai.barriers=walls
            for p in m.players[len(self.users):]:
                if p.hp>0:
                    targets[p.side]=ai.control(m,p,down)
        m.tick(down,targets)
        if m.phase=="shop":
            self.prepare()

    def frame(self,user):
        i=self.users.index(user)
        if not self.match:
            return dict(screen="waiting",room=self.info(),me=i,users=[[u.name,u.agent] for u in self.users])
        m=self.match
        p=m.players[i]
        follow=p if p.hp>0 else next((q for q in m.players if q.hp>0 and q.team==p.team),p)
        origin=m.camera(follow) if self.size>=6 else V()
        players=[]
        blades=[]
        for q in m.players:
            if q.hp<=0 or not visible(m,follow,q):
                continue
            name=self.users[q.side].name if q.side<len(self.users) else "BOT "+str(q.side+1)
            players.append([q.side,q.agent,name,*xy(q.pos),round(q.hp),round(q.direction.as_polar()[1]),bool(q.immune),bool(q.stealth),
                q.max_hp,q.shield,q.heal,q.drive,q.flight,q.laser,bool(q.silence or q.reveal),q.warp_ticks])
            if q.agent=="blade" and not (q.thrown or q.suppressed):
                rings=weapon_fx.rings(4 if q.frenzy else q.rank)
                blades.extend(xy(pt) for pt,_,_ in weapon_fx.orbit_points(q.pos,q.angle,*arsenal.orbit_radii(q),*rings))
        detail={}
        angle,near=sight(follow)
        view=[follow.side,*xy(follow.pos),round(follow.direction.as_polar()[1],2),angle,near,bool(follow.flight)]
        incoming=round(p.incoming.as_polar()[1]) if p.incoming_ticks and p.incoming and not p.blind else None
        if self.size>=6:
            detail=dict(clear=bool(m.clear),barriers=[] if m.clear else [list(r) for r,_ in m.barriers],
                enabled=[not m.ferry_wait if self.arena=="bind" else p.side not in m.well_users if self.arena=="maze" else j==m.active_rail for j in range(len(m.stations))],
                attack=m.attack,sites=[list(r) for r in m.sites],bomb=xy(m.bomb) if m.bomb is not None and (p.team==m.attack or m.planted or sees(m,follow,m.bomb)) else None,planted=m.planted,
                carrier=m.carrier.side if m.carrier and m.carrier.team==p.team else None,
                progress=m.progress/(420 if m.planted else 240) if m.worker is p else 0,
                can=m.can_work(p),drops=[xy(d[0]) for d in m.drops if sees(m,follow,d[0])],stations=[xy(q) for q in m.stations],
                gate=m.gate_y(p.team),anchor=xy(p.anchor),warping=p.warp_ticks)
        return dict(screen="play",map=self.arena,me=i,origin=xy(origin),world=m.world,players=players,
            view=view,incoming=incoming,phase=m.phase,ready=user.ready,round=m.round,score=[q.score for q in m.players[:2]],goal=m.goal,
            timer=math.ceil((self.buy if m.phase=="shop" else m.time)/60),mid=m.mid if self.size<6 else None,
            hp=max(0,round(p.hp)),shield=p.shield,gun=p.gun,ammo=p.ammo,reloading=bool(p.reload),cash=p.credits,
            blades=blades,placing=p.placing,rooted=p.rooted,suppressed=p.suppressed,
            refund=p.refund,agent=p.agent,blind=follow.blind,stock=p.stock,cd=[*p.cooldowns,p.skill],
            charge=p.charge,required=p.required,frags=p.kills,aim=xy(p.aim),freeze=m.freeze,
            walls=[list(r) for r in m.walls],fire=[list(a[1]) for a in m.flames],holes=[list(a[3]) for a in m.flames],
            shots=[[*xy(b.pos),b.color,max(3,b.size[0]//2),b.kind,*xy(b.vel),b.life,b.radius if b.landed else 0,
                    xy(b.target) if b.owner is p else None,b.owner.team] for b in m.shots
                    if b.owner.team==follow.team or b.kind in ("hole","bolt","sunstrike") or sees(m,follow,b.pos)],
            zones=[[*xy(b.pos),r,b.color,b.kind,life] for b,r,life in m.zones],sounds=self.sounds[:],**detail)

class User:
    def __init__(self):
        self.name="Pilot"
        self.agent=None
        self.room=None
        self.message=""
        self.held=self.taps=0
        self.point=[400,200]
        self.stamp=0
        self.ready=False
        self.dirty=True

    def leave(self):
        room=self.room
        if not room:
            return
        room.users.remove(self)
        self.room=None
        if room.match:
            room.match=room.ai=None
            for u in room.users:
                u.message="A player left. Match closed."
        if not room.users:
            ROOMS.pop(room.id,None)
        for u in CLIENTS:
            u.dirty=True

    def command(self,d):
        if not isinstance(d,dict):
            return
        op=d.get("op")
        if op=="leave":
            return self.leave()
        if op=="list":
            self.dirty=True
            return
        r=self.room
        if not r:
            if op not in ("create","join"):
                return
            self.name="".join(ch for ch in str(d.get("name",""))[:16] if ch.isascii() and (ch.isalnum() or ch in " _-")).strip() or "Pilot"
            self.agent=None
            if op=="create":
                size,arena=d.get("size"),d.get("map")
                if type(size)!=int or size not in (2,4,6,8,10) or not isinstance(arena,str) or arena not in MAPS:
                    return
                if len(ROOMS)>=LIMIT:
                    self.message="Server full. Try another room."
                    self.dirty=True
                    return
                r=Room(size,arena)
                ROOMS[r.id]=r
            else:
                r=ROOMS.get(str(d.get("id")))
                if not r or r.match or len(r.users)>=r.size:
                    self.message="That room is no longer available."
                    self.dirty=True
                    return
            self.room=r
            r.users.append(self)
        elif not r.match:
            if op=="start" and self is r.users[0]:
                r.start(d.get("fill") is True)
            elif op=="agent" and isinstance(d.get("agent"),str) and d["agent"] in AGENTS:
                self.agent=d["agent"]
        elif op=="input":
            mask,x,y=d.get("mask"),d.get("x"),d.get("y")
            if all(type(a)==int for a in (mask,x,y)) and 0<=mask<16384 and 0<=x<=800 and 0<=y<=400:
                self.taps|=mask & ~self.held
                self.held,self.point,self.stamp=mask,[x,y],time.monotonic()
            return
        elif op=="ready" and r.match.phase=="shop":
            self.ready=True
            return
        elif op in ("buy","sell"):
            r.match.trade(r.users.index(self),op,d.get("item"))
            return
        elif op=="again" and r.match.phase=="won" and self is r.users[0]:
            r.match=r.ai=None
        else:
            return
        for u in CLIENTS:
            u.dirty=True

async def sender(ws,u):
    while not ws.closed:
        r=u.room
        if u.dirty or (r and r.match):
            u.dirty=False
            packet=r.frame(u) if r else dict(screen="lobby",rooms=[x.info() for x in ROOMS.values() if x.users and not x.match])
            if u.message:
                packet["notice"]=u.message
                u.message=""
            await asyncio.wait_for(ws.send_json(packet),3)
        await asyncio.sleep(.04 if r else .18)

async def socket(req):
    if len(CLIENTS)>=LIMIT*12:
        raise web.HTTPServiceUnavailable()
    ws=web.WebSocketResponse(heartbeat=20,max_msg_size=2048)
    await ws.prepare(req)
    u=User()
    CLIENTS.add(u)
    task=asyncio.create_task(sender(ws,u))
    task.add_done_callback(lambda _: asyncio.create_task(ws.close()))
    stamp,count=time.monotonic(),0
    try:
        async for msg in ws:
            if msg.type!=WSMsgType.TEXT:
                break
            if time.monotonic()-stamp>=1:
                stamp,count=time.monotonic(),0
            count+=1
            if count>150:
                break
            try:
                u.command(json.loads(msg.data))
            except ValueError:
                break
    finally:
        CLIENTS.discard(u)
        u.leave()
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
    return ws

async def simulation():
    tick=0
    deadline=time.monotonic()
    while True:
        tick+=1
        for room in list(ROOMS.values()):
            try:
                if tick%4==0:
                    room.sounds.clear()
                room.step()
            except Exception:
                logging.exception("Room simulation stopped")
                room.match=room.ai=None
                for u in room.users:
                    u.dirty=True
                    u.message="Round interrupted. Please restart."
        deadline=max(deadline+1/60,time.monotonic()-.05)
        await asyncio.sleep(max(0,deadline-time.monotonic()))

async def runner(app):
    task=asyncio.create_task(simulation())
    yield
    task.cancel()
    await asyncio.gather(task,return_exceptions=True)

