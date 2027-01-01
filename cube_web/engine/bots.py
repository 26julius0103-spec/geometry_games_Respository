"""Arena and defuse practice. Bots feed the same controls as human players."""
from collections import deque
import random
import pygame as pg
from .data import AGENTS, MAPS, WEAPONS
from .match import KEYS, V
from .skills import SMOKE_AGENTS


class Paths:
    """Shared routes with enough clearance for a 30px fighter."""
    step=25

    def __init__(self,m):
        self.walls=[r.inflate(36,36) for r in m.walls]
        self.small=m.mode!="defuse"
        self.step=10 if self.small else 25
        # A 30px cube fits the 40px arena lanes. Keep grid centers on those lanes.
        clearance=self.walls if self.small else [r.inflate(16,16) for r in self.walls]
        self.nodes={(x,y) for x in range(20,m.world[0]-15,self.step)
                     for y in range(20,m.world[1]-15,self.step)
                     if not any(r.collidepoint(x,y) for r in clearance)}
        self.fields={}

    def closest(self,pos):
        x,y=(round((a-20)/self.step)*self.step+20 for a in pos)
        if (x,y) in self.nodes:
            return x,y
        return min(self.nodes,key=pos.distance_squared_to)

    def toward(self,pos,goal):
        if not self.nodes:
            return pos.copy()
        if not any(r.clipline(pos,goal) for r in self.walls):
            return goal
        end=self.closest(goal)
        if end not in self.fields:
            if len(self.fields)>=24:
                self.fields.clear()
            field={end:end}
            queue=deque([end])
            d=self.step
            while queue:
                x,y=cell=queue.popleft()
                for n in ((x+d,y),(x-d,y),(x,y+d),(x,y-d)):
                    if n in self.nodes and n not in field:
                        field[n]=cell
                        queue.append(n)
            self.fields[end]=field
        field=self.fields[end]
        cell=self.closest(pos)
        dest=cell
        for _ in range(5):
            nxt=field.get(dest,dest)
            if nxt==dest or any(r.clipline(pos,nxt) for r in self.walls):
                break
            dest=nxt
        if dest==cell and pos.distance_to(cell)<7:
            dest=field.get(cell,cell)
        return V(dest)


class BotSession:
    count=10
    side=0
    connected=True
    bots=True

    def __init__(self,c,side):
        self.human=side
        self.rng=random.Random()
        c.net=self
        c.side=side
        c.clear_input()
        c.select("defuse")
        c.turn=side
        c.spin=0
        c.names=[f"BOT {i+1}" for i in range(10)]
        c.names[side]=c.nickname or "플레이어"

    def close(self):
        self.connected=False

    def action(self,c,cmd):
        op=cmd[0]
        if op=="rematch" and c.match and c.match.phase=="won":
            c.select("defuse")
            c.turn=c.side
            c.spin=0
            return
        if op=="ping":
            c.receive_ping(c.side,*cmd[1:])
            return
        if c.page=="pick":
            if op=="vote" and cmd[2] in MAPS:
                c.votes=[cmd[2]]*10
            elif op=="pick" and cmd[1] in AGENTS:
                agents=[k for k in AGENTS if k!=cmd[1]]
                self.rng.shuffle(agents)
                c.selected=agents[:10]
                c.selected[c.side]=cmd[1]
            elif op=="start" and all(c.selected):
                c.open_shop(c.votes[c.side])
                self.prepare(c.match)
            return
        if not c.match or c.match.phase!="shop":
            return
        if op in ("buy","sell") and len(cmd)==3 and cmd[1]==c.side and not self.ready[c.side]:
            if c.match.trade(c.side,op,cmd[2]):
                c.mix.play("buy")
        elif op=="ready":
            self.ready[c.side]=True
            c.start_battle()

    def prepare(self,m,humans=()):
        self.ready=[True]*10
        self.ready[self.human]=False
        self.frame=0
        self.focus={}
        self.routes={}
        self.site=self.rng.randrange(2)
        self.navigation=Paths(m)
        self.barriers=(False,())
        for p in m.players:
            if p.side==self.human or p.side in humans:
                continue
            for gun in (self.rng.choice(("phantom","vandal")),"spectre","ghost"):
                cost=WEAPONS[gun]["cost"]
                if p.credits>=cost>WEAPONS[p.base]["cost"]:
                    p.buy(gun)
                    break
            p.buy("heavy" if p.credits>=1000 else "light")
            if p.agent in (*SMOKE_AGENTS,"aero","thor","blaze","gravity","death","hawk","sniper","aura","warden","blade","core"):
                p.buy("skill_x")
            if p.agent in ("aero","sniper","hawk","gravity","thor","void","death","warden","blade","core"):
                p.buy("skill_c")

    def goal(self,m,p):
        rank=p.side//2
        if m.mode!="defuse":
            # Patrol firing lanes on our own side of the movable border.
            lane=(self.frame//105+rank*2)%5
            depth=(85,145,65,175,110)[lane]
            x=m.mid+(depth if p.team else -depth)
            return V(max(30,min(770,x)),(200,65,320,170,240)[lane])
        offsets=((-88,48),(86,45),(-70,-64),(64,-60),(0,68))
        # Rotate cover positions while guarding. Leave the carrier and defuser on target.
        guard=V(offsets[(rank+self.frame//145)%len(offsets)])
        if m.planted:
            if p.team!=m.attack:
                return m.bomb
            return m.bomb+guard
        if p.team==m.attack:
            if m.carrier is None:
                return m.bomb
            if m.carrier.side==self.human:
                self.site=min(range(2),key=lambda i:m.carrier.pos.distance_squared_to(m.sites[i].center))
            site=V(m.sites[self.site].center)
            return site if m.carrier is p else site+guard
        # Send one defender through mid and rotate the others between sites.
        if rank==1 and self.frame>600 and self.frame%1200<600:
            return V(m.world[0]*(.42 if self.frame%600<300 else .58),m.world[1]*.55)
        site=(rank+self.frame//1050)%2
        return V(m.sites[site].center)+guard

    def target(self,m,p):
        if p.blind or p.veil:
            return None
        for q in sorted(m.enemies(p),key=lambda q:p.pos.distance_squared_to(q.pos)):
            delta=q.pos-p.pos
            if (q.stealth and not q.reveal) or (m.mode=="defuse" and (abs(delta.x)>395 or abs(delta.y)>198)):
                continue
            if any(w.clipline(p.pos,q.pos) for w in m.walls):
                continue
            if any(b.kind=="smoke" and (p.pos+delta*max(0,min(1,(b.pos-p.pos).dot(delta)/max(1,delta.length_squared())))).distance_to(b.pos)<r
                   for b,r,_ in m.zones):
                continue
            return q
        return None

    def control(self,m,p,keys):
        k=KEYS[p.side]
        enemy=self.target(m,p)
        defuse=m.mode=="defuse"
        stock=p.stock if p.stock is not None else (1,1)
        camera=m.camera(p) if defuse else V()
        if p.placing:
            keys.add(k[4])
            return p.pos+p.direction*100-camera
        if defuse and m.can_work(p) and (not m.planted or m.worker in (None,p)) and (
                not enemy or m.worker is p or m.time<510):
            keys.add(k[10])
            return None
        goal=self.goal(m,p)
        if not defuse or self.frame%6==p.side%6 or p.side not in self.routes:
            self.routes[p.side]=self.navigation.toward(p.pos,goal)
        delta=self.routes[p.side]-p.pos
        if p.pos.distance_to(goal)>11 and (not enemy or (defuse and (m.carrier is p or m.planted)) or self.frame%100<45):
            if abs(delta.x)>4:
                keys.add(k[3 if delta.x>0 else 2])
            if abs(delta.y)>4:
                keys.add(k[1 if delta.y>0 else 0])
        if not enemy:
            self.focus.pop(p.side,None)
            item=m.nearby(p) if defuse and m.drops and self.frame%15==0 else None
            if item and item[2] and WEAPONS[item[1]]["cost"]>WEAPONS[p.base]["cost"]:
                keys.add(k[11])
            elif p.ammo<=WEAPONS[p.gun]["maxAmmo"]//3:
                keys.add(k[5])
            return None
        previous,since=self.focus.get(p.side,(None,0))
        if previous!=enemy.side:
            self.focus[p.side]=(enemy.side,self.frame)
            since=self.frame
        if self.frame-since>=12+p.side%6:
            keys.add(k[4])
            if p.agent=="core" and p.gun==p.base and p.charge>=20:
                keys.add(k[7])
            elif p.agent=="core" and p.gun==p.base and not p.skill:
                keys.add(k[6])
            elif p.agent=="solar":
                if p.charge>=100:
                    keys.add(k[7])
                elif p.charge>=30 and not p.cooldowns[0]:
                    keys.add(k[8])
                elif p.charge>=25 and p.pos.distance_to(enemy.pos)>165 and not p.cooldowns[1]:
                    keys.add(k[9])
            elif p.agent=="blade":
                if p.charge>=p.required and p.pos.distance_to(enemy.pos)<230:
                    keys.add(k[7])
                elif stock[1] and not p.cooldowns[1] and p.pos.distance_to(enemy.pos)<205:
                    keys.add(k[9])
                elif not p.skill and p.hp<55:
                    keys.add(k[6])
            elif p.charge>=p.required and p.agent in ("aero","aura","sniper","gravity","death","thor","warden"):
                keys.add(k[7])
            elif p.agent=="space" and not p.skill:
                if not defuse or p.anchor is None or m.anchor_action(p)=="회수" or (p.hp<55 and p.pos.distance_to(p.anchor)>50):
                    keys.add(k[6])
            elif not p.skill and p.agent in ("hawk","blaze","gravity","thor","warden"):
                keys.add(k[6])
            if stock[0] and not p.cooldowns[0] and self.frame-since>=22 and (p.agent!="blade" or p.pos.distance_to(enemy.pos)>205):
                keys.add(k[8])
            elif stock[1] and not p.cooldowns[1] and p.agent in SMOKE_AGENTS and p.hp<60:
                keys.discard(k[4])
                keys.add(k[9])
            elif stock[1] and p.agent in ("aero","thor","gravity","death","hawk","sniper","warden","core") and not p.cooldowns[1]:
                keys.add(k[9])
            if stock[1] and not p.cooldowns[1] and ((p.agent=="blaze" and p.hp<75) or (p.agent=="aura" and p.pos.distance_to(enemy.pos)<95)):
                keys.add(k[9])
        spread=8+p.pos.distance_to(enemy.pos)*.078
        error=V(self.rng.uniform(-spread,spread),self.rng.uniform(-spread,spread))
        return enemy.pos+error-camera

    def update(self,c,dt):
        m=c.match
        if not m or m.phase not in ("shop","battle"):
            return
        c.acc=min(6,c.acc+dt*60)
        while c.acc>=1 and m.phase=="shop":
            c.acc-=1
            keys={KEYS[c.side][i] for i,k in enumerate(KEYS[0]) if k in c.keys or k in c.taps}
            c.taps.clear()
            pointers=[None]*10
            pointers[c.side]=c.pointer
            for p in m.players:
                if p.side==c.side:
                    continue
                # Spread the squad along the exits during the buy phase.
                k=KEYS[p.side]
                dx=p.pos.x-m.world[0]/2
                if abs(dx)<(abs(p.side//2-2)*96):
                    keys.add(k[2 if dx<0 else 3])
                if abs(p.pos.y-m.gate_y(p.team))>28:
                    keys.add(k[0 if p.team==m.attack else 1])
            m.prepare_tick(keys,pointers)
            if not m.prep:
                self.ready[c.side]=True
                c.start_battle()
        while c.acc>=1 and m.phase=="battle":
            c.acc-=1
            self.frame+=1
            walls=(bool(m.clear),tuple(tuple(r) for r,_ in m.barriers))
            if walls!=self.barriers:
                self.navigation=Paths(m)
                self.routes.clear()
                self.barriers=walls
            held=c.keys|c.taps
            if c.mouse_fire:
                held.add(pg.K_SPACE)
            keys={KEYS[c.side][i] for i,key in enumerate(KEYS[0]) if key in held}
            c.taps.clear()
            pointers=[None]*10
            pointers[c.side]=c.pointer
            for p in m.players:
                if p.side!=c.side and p.hp>0:
                    pointers[p.side]=self.control(m,p,keys)
            m.tick(keys,pointers)
            if m.phase!="battle":
                won=m.result.startswith(("레드","블루")[c.side%2])
                c.mix.play("win" if won else "lose")
                c.clear_input()
                if m.phase=="shop":
                    self.prepare(m)


