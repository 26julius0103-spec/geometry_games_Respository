"""Duel and team rules. Positions are centers in world coordinates."""
from dataclasses import dataclass,field
import pygame as pg
from .audio import CUES
from . import arsenal
from .skills import cast, aim, E_CD, SKILL_ITEMS, SKILL_COST, SMOKE_AGENTS, capacity
import random
from collections import deque
from .data import AGENTS, ARMORS, MAPS, WEAPONS

V = pg.Vector2
_LEGACY_KEYS = (
    (pg.K_w, pg.K_s, pg.K_a, pg.K_d, pg.K_SPACE, pg.K_r, pg.K_e, pg.K_q, pg.K_c, pg.K_x),
    (pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT, pg.K_RETURN, pg.K_m, pg.K_RCTRL, pg.K_o, -21, -22),
    tuple(range(-10,0)), tuple(range(-20,-10)),
)
# Keep the original duel bindings and give each additional seat disjoint key IDs.
KEYS = (_LEGACY_KEYS[0]+(pg.K_4,pg.K_f,pg.K_LSHIFT,pg.K_g),) + tuple(
    (_LEGACY_KEYS[i] if i<len(_LEGACY_KEYS) else tuple(range(-100*i,-100*i+10))) +
    tuple(range(-100*i-4,-100*i)) for i in range(1,10)
)


def bounds(pos, size=(30, 30)):
    r = pg.Rect((0, 0), size)
    r.center = round(pos.x), round(pos.y)
    return r


def unit(v):
    return v.normalize() if v else V()


class Fighter:
    def __init__(self, side, agent):
        self.side, self.agent = side, agent
        self.team = side % 2
        self.max_hp = 90 if agent == "sniper" else 100
        self.required = AGENTS[agent]["ultCooldownRounds"]
        self.credits = 800
        self.score = self.shield = self.charge = 0
        self.kills=self.deaths=self.assists=self.headshots=self.mvps=0
        self.base = "classic"
        self.rank=1
        self.stock=None
        self.world = (800,400)

    def reset(self):
        self.pos = V(760 if self.team else 40, 195)
        self.direction = V(-1 if self.team else 1, 0)
        self.hp = self.max_hp
        self.charge = 40 if self.agent in arsenal.ENERGY else min(self.required, self.charge + 1)
        self.guard=self.resonance=self.frenzy=self.angle=self.combo=0
        self.thrown=False
        self.contacts={}
        self.charging=self.overheat=0
        self.receipt=None
        self.equip(self.base)
        self.damage = self.cool = self.skill = self.slow = self.silence = 0
        self.ward = self.heal = self.haste = self.jam = self.cross = 0
        self.flight = self.strike = self.channel = 0
        self.force = self.saved_ammo = self.slam_cooldown = 0
        self.slam_owner = None
        self.thor_uses = 3
        self.hit_flash = 0
        self.round_kills=self.round_assists=self.objectives=self.dealt=0
        self.contributors=set()
        self.incoming=None
        self.incoming_ticks=0
        self.revive = self.aim = None
        self.enhanced = self.shifted = self.dash = 0
        self.cooldowns = [0,0]
        self.sprint = self.reveal = self.stealth = self.grace = 0
        self.blind = self.shake = self.panic = self.veil = 0
        self.grounded = self.burning = self.stun = self.laser = 0
        self.deagle = 7
        self.cadence = 0.0
        self.lucky = None
        self.placing = False
        self.anchor=None
        self.rail=0
        self.suppressed=self.rooted=self.drive=self.scanned=0
        self.warp_ticks=0
        self.warp_target=None
        self.history = deque(maxlen=211)

    @property
    def immune(self):
        return self.ward or self.flight or self.grace

    @property
    def disabled(self):
        return self.silence or self.stun or self.force or self.channel or self.laser or self.dash

    @property
    def move_factor(self):
        slow=min(.65 if self.slow else 1,.8 if self.burning else 1,.55 if self.grounded else 1)
        return slow*(1.5 if self.drive else 1.4 if self.rail and not self.grounded else 1.25 if self.sprint else 1.2 if self.haste or self.enhanced else 1)

    def equip(self, name, ammo=None):
        self.burst=self.recovery=0
        self.gun = name
        self.ammo = WEAPONS[name]["maxAmmo"] if ammo is None else ammo
        self.reload = 0

    @property
    def refund(self):
        if self.receipt==self.base==self.gun:
            return WEAPONS[self.base]["cost"]
        return 0

    def buy(self, name):
        if name in SKILL_ITEMS:
            i=SKILL_ITEMS.index(name)
            if self.stock is not None and self.stock[i]<capacity(self.agent,i) and self.credits>=SKILL_COST:
                self.credits-=SKILL_COST
                self.stock[i]+=1
            return
        if name not in WEAPONS and name not in ARMORS:
            return
        armor = name in ARMORS
        item = (ARMORS if armor else WEAPONS)[name]
        trade_in=0 if armor else self.refund
        if "cost" not in item or self.credits+trade_in < item["cost"]:
            return
        if armor:
            if self.shield >= item["amount"]:
                return
            self.shield = item["amount"]
        else:
            if self.base == name:
                return
            self.credits+=trade_in
            self.receipt=name if item["cost"] else None
            self.base = name
            self.equip(name)
        self.credits -= item["cost"]


@dataclass
class Shot:
    owner: Fighter
    kind: str
    pos: V
    vel: V
    size: tuple
    color: str
    damage: int = 0
    life: int = -1
    hp: int = 50
    landed: bool = False
    bonus: str = ""
    target: pg.Vector2 | None = None
    weapon: str = ""
    struck: set = field(default_factory=set,compare=False)

    def aim_at(self,pointer):
        """Freeze a world-space destination without retaining the live cursor."""
        if pointer is not None:
            self.target=V(pointer)
            self.vel=unit(self.target-self.pos)*self.vel.length()
        return self

    @property
    def radius(self):
        return 40+(240-self.life)*.5 if self.landed else 40


class RoundOver(Exception):
    """Stop processing the current tick immediately, even on nested damage."""


class Match:
    def __init__(self, agents, arena, mode, sound=None):
        self.players = [Fighter(i, a) for i, a in enumerate(agents)]
        self.world = (800,400)
        self.arena, self.mode, self.sound = arena, mode, sound
        self.goal = 5 if mode == "quick" else 15
        self.cover = [pg.Rect(w["x"], w["y"], w["w"], w["h"]) for w in MAPS[arena]["walls"]]
        self.rng=random.Random()
        self.feed=deque(maxlen=12)
        self.serial=0
        self.summary=None
        self.round = 0
        self.result = ""
        self.new_round()

    @property
    def walls(self):
        return [] if self.clear else self.cover+[w for w,_ in self.barriers]

    def new_round(self):
        self.round += 1
        self.pings={}
        self.next_ping={}
        self.mid, self.clear, self.time = 400, 0, 6000
        self.barriers,self.flames=[],[]
        self.extended=False
        self.freeze=0
        self.phase = "shop"
        self.shots, self.zones, self.notes = [], [], []
        self.previous = set()
        for p in self.players:
            p.reset()
            if len(self.players)==4:
                p.pos.y = 52 if p.side<2 else 348

    def trade(self,side,op,item):
        if self.phase!="shop" or not isinstance(item,str):
            return False
        p=self.players[side]
        if op=="sell":
            if item!=p.base or not p.refund:
                return False
            p.credits+=p.refund
            p.receipt=None
            p.base="classic"
            p.equip(p.base)
            return True
        if op!="buy":
            return False
        before=(p.credits,p.base)
        p.buy(item)
        return before!=(p.credits,p.base)

    def cue(self,name,point=None,level=1):
        if self.sound:
            self.sound(name,point,level)

    def ability(self,p,index):
        self.cue(CUES[p.agent][index],p.pos,.72)

    def finish(self, winner):
        winners = [p for p in self.players if winner and p.team==winner.team]
        for p in winners:
            p.score += 1
        def impact(p):
            return p.round_kills*100+p.round_assists*40+p.objectives*70+p.dealt*.25
        star=max(winners,key=impact,default=None)
        if star and impact(star)>0:
            star.mvps+=1
        else:
            star=None
        self.summary=(self.round,winner.team if winner else None,
                      (star.side,star.round_kills,star.round_assists,star.objectives) if star else None)
        self.result = f"P{winner.side+1} 승리" if winner else "무승부"
        if winner and len(self.players)>2:
            self.result = ("레드 팀" if winner.team==0 else "블루 팀")+" 승리"
        if winner and winner.score >= self.goal:
            self.phase = "won"
        else:
            for p in self.players:
                p.credits = min(9000, p.credits + (3000 if p in winners else 1900))
                lost_gear = p.hp<=0 if self.mode=="defuse" else p not in winners
                if lost_gear:
                    p.base, p.shield = "classic", 0
            self.new_round()
        raise RoundOver

    def enemies(self, p):
        return [q for q in self.players if q.team != p.team and q.hp>0]

    def other(self, p):
        # The fuse keeps running even after every attacker is dead.
        return min(self.enemies(p),key=lambda q:q.pos.distance_squared_to(p.pos),default=self.players[1-p.team])

    def eliminate(self, p, attacker):
        p.hp = 0
        if not any(q.team==p.team and q.hp>0 for q in self.players):
            self.finish(attacker)

    def note(self, p, text):
        self.notes.append([p.pos.copy(), text, 40, p.side])

    def hurt(self, p, damage, attacker=None, source="스킬", head=False, incoming=None):
        if p.hp<=0 or (attacker and attacker.team==p.team) or p.immune:
            return
        if p.guard and attacker and not p.suppressed:
            attack=incoming if incoming is not None else attacker.pos-p.pos
            if unit(attack).dot(p.direction)>=.5:
                damage=max(1,round(damage*.5))
        if p.agent=="aero":
            p.stealth=0
        source_player=attacker
        attacker = attacker or self.other(p)
        if source_player and damage>0:
            attacker.dealt+=min(damage,p.shield+p.hp-int(bool(p.heal)))
            p.contributors.add(attacker.side)
            direction=incoming if incoming is not None else attacker.pos-p.pos
            if direction:
                p.incoming=unit(direction)
                p.incoming_ticks=33
        self.cue("break" if 0<p.shield<=damage else "hit",p.pos,.73)
        attacker.damage += damage
        absorbed = min(p.shield, damage)
        p.shield -= absorbed
        p.hp -= damage - absorbed
        if p.heal:
            p.hp = max(1, p.hp)
        if p.hp <= 0:
            if p.revive is None:
                p.deaths+=1
                killer=source_player.side if source_player else None
                if source_player:
                    attacker.kills+=1
                    attacker.round_kills+=1
                    attacker.headshots+=int(head)
                for side in p.contributors-{killer}:
                    self.players[side].assists+=1
                    self.players[side].round_assists+=1
                self.serial+=1
                self.feed.append((self.serial,killer,p.side,source if source_player else "감전",head))
                self.cue("kill",p.pos,.55)
                self.eliminate(p, attacker)
                return
            p.contributors.clear()
            p.pos, p.revive = p.revive, None
            self.cue("heal",p.pos)
            p.hp=50 if p.agent=="blaze" else 60
            p.grace=60 if p.agent=="blaze" else 0
            p.force=p.stun=p.channel=p.dash=0
            self.unstick(p)
            self.note(p,f"부활 HP {p.hp}")

    def destination(self, p, delta, cross=False):
        v = p.pos + delta
        v.x = max(15, min(self.world[0]-15, v.x))
        v.y = max(15, min(self.world[1]-15, v.y))
        if not cross and self.mode!="defuse":
            v.x = min(v.x, self.mid-15) if p.pos.x < self.mid else max(v.x, self.mid+15)
        if bounds(v).collidelist(self.walls) != -1:
            if self.phase=="battle" and not self.freeze and self.arena == "electro" and bounds(v).collidelist(self.cover)>=0:
                self.hurt(p, 1)
            return p.pos
        return v

    def unstick(self, p):
        if bounds(p.pos).collidelist(self.walls) == -1:
            return
        for d in range(1, 401):
            for axis in (V(1,0), V(-1,0), V(0,1), V(0,-1)):
                dest = p.pos + axis*d
                if 15 <= dest.x <= self.world[0]-15 and 15 <= dest.y <= self.world[1]-15 and bounds(dest).collidelist(self.walls) == -1:
                    p.pos = dest
                    return

    def area(self,p,kind,point,radius,life,color):
        self.zones.append([Shot(p,kind,point.copy(),V(),(0,0),color,life=life),radius,life])

    def timers(self,p):
        p.hit_flash=max(0,p.hit_flash-1)
        p.incoming_ticks=max(0,p.incoming_ticks-1)
        p.recovery=max(0,p.recovery-1)
        if not p.recovery:
            p.burst=0
        for i in (0,1):
            p.cooldowns[i]=max(0,p.cooldowns[i]-1)
        for attr in ("suppressed","rooted","drive","scanned","rail","sprint","reveal","cool","skill","slow","silence","ward","jam","cross",
                     "haste","strike","slam_cooldown","stealth","grace","blind","shake","panic","veil","stun",
                     "enhanced","grounded","burning"):
            if getattr(p,attr):
                setattr(p,attr,max(0,getattr(p,attr)-1))
        if p.reload:
            p.reload-=1
            if not p.reload:
                p.ammo=WEAPONS[p.gun]["maxAmmo"]
        if p.heal:
            p.heal-=1
            p.hp=min(p.max_hp,round(p.hp+.2,3))
        if p.channel:
            p.channel-=1
            if not p.channel and not p.grounded:
                p.pos=p.target.copy()
                self.unstick(p)
        if p.laser:
            p.laser-=1
            if not p.laser:
                self.shots.append(Shot(p,"beam",p.pos.copy(),p.ray*1000,(18,18),"#008cff",80,9))
        if p.flight:
            p.flight=0 if p.grounded else p.flight-1
            if p.flight and not p.strike:
                p.strike=21
                self.shots.append(Shot(p,"bolt",p.pos.copy(),V(),(82.5,82.5),"#6699ff",20,18))
            if not p.flight:
                self.unstick(p)
        if p.force:
            p.force-=1
            before=p.pos.copy()
            p.pos=self.destination(p,p.impulse,p.ignore_mid)
            if p.ignore_mid and p.slam_owner and p.impulse and p.pos==before and p.hp>0:
                p.force=0
                p.slam_cooldown=45
                self.note(p,"벽 충돌!")
                self.hurt(p,50,p.slam_owner,"중력 충돌")
            if not p.force:
                p.slam_owner=None
        if p.hp>0 and p.dash:
            p.dash-=1
            if not p.grounded:
                p.pos=self.destination(p,p.dash_vector,p.cross)
                if p.agent=="blade" and p.hp>0 and not p.suppressed:
                    arsenal.sweep(self,p)

    def move(self,p,keys,pointer):
        up,down,left,right=KEYS[p.side][:4]
        direction=V((right in keys)-(left in keys),(down in keys)-(up in keys))
        if not (p.rooted or p.force or p.stun or p.channel or p.dash or p.laser):
            d=unit(direction)*(8 if p.flight else 9)*p.move_factor
            if self.mode=="defuse":
                d*=.24 if p.walking else .54
            if p.flight:
                p.pos+=d
                p.pos.update(max(15,min(self.world[0]-15,p.pos.x)),max(15,min(self.world[1]-15,p.pos.y)))
            elif d:
                p.pos=self.destination(p,V(d.x,0),p.cross)
                if p.hp>0:
                    p.pos=self.destination(p,V(0,d.y),p.cross)
        face=V(pointer)-p.pos if pointer is not None else direction
        if face and not p.laser:
            p.direction=unit(face)

    def control(self,p,keys,pointer=None):
        fire,reload,skill,ult,c_key,x_key=KEYS[p.side][4:10]
        if p.aim is not None:
            if p.disabled:
                p.aim=None
                return
            if ult in keys and ult not in self.previous and p.charge>=p.required and not p.grounded:
                self.ultimate(p,pointer)
                return
            if pointer is not None:
                p.aim=aim(p,pointer)
            elif skill in keys:
                up,down,left,right=KEYS[p.side][:4]
                delta=V((right in keys)-(left in keys),(down in keys)-(up in keys))
                p.aim=aim(p,p.aim+unit(delta)*18)
            if skill not in keys:
                point,p.aim=p.aim,None
                self.cue("thunder",point)
                self.shots.append(Shot(p,"bolt",point,V(),(55,55),"#6699ff",0,7))
                for q in self.enemies(p):
                    if q.pos.distance_to(point)<55:
                        self.hurt(q,45,p,"낙뢰")
            return
        self.move(p,keys,pointer)
        if p.hp<=0 or p.disabled or p.flight:
            return
        if p.placing:
            if p.agent not in SMOKE_AGENTS or (self.mode=="defuse" and not p.stock[1]):
                p.placing=False
                return
            if fire in keys and fire not in self.previous:
                self.area(p,"smoke",aim(p,pointer),100,420,"#50556a")
                if self.mode=="defuse":
                    p.stock[1]-=1
                    self.cue("cloak",p.pos)
                else:
                    self.ability(p,1)
                    p.cooldowns[1]=1200
                p.placing=False
            elif x_key in keys and x_key not in self.previous:
                p.placing=False
            return
        gun=WEAPONS[p.gun]
        if reload in keys and not p.reload and p.gun==p.base and p.ammo<gun["maxAmmo"]:
            p.reload=gun["reloadTime"]
            self.cue("reload",p.pos,.7)
        if self.mode!="normal" and not p.ward and not p.suppressed:
            for i,key in enumerate((c_key,x_key)):
                if key in keys and key not in self.previous and not (p.agent=="timer" and i==0):
                    cast(self,p,i,pointer)
            if self.freeze or p.placing or p.disabled:
                return
            if skill in keys and (p.agent=="aero" or skill not in self.previous):
                self.use_skill(p,pointer)
            if p.hp>0 and ult in keys and ult not in self.previous and not (p.disabled or p.ward):
                self.ultimate(p,pointer)
        if fire in keys and not p.warp_ticks and p.hp>0 and p.aim is None and not (p.reload or p.disabled or p.ward or p.flight):
            self.shoot(p,WEAPONS[p.gun])

    def shoot(self,p,gun):
        if not p.ammo:
            self.cue("empty",p.pos)
            self.cue("reload",p.pos,.7)
            p.reload=gun["reloadTime"]
            return
        if p.cool>0:
            return
        bullet=Shot(p,gun.get("bulletType","bullet"),p.pos.copy(),unit(p.direction)*gun["speed"],
                    (gun["width"],gun["height"]),gun["color"],gun["damage"])
        bullet.weapon=p.gun
        # Fixed alternating spray keeps replays identical on every client.
        if p.burst:
            angle=(.55,-.76,.86,-.62,1,-.94,.7,-1)[(p.burst-1)%8]
            bullet.vel.rotate_ip(angle*min(3.6,p.burst*.53))
        p.burst+=1
        p.recovery=19
        bullet.bonus=p.lucky or ""
        p.lucky=None
        self.shots.append(bullet)
        self.cue("odin" if p.gun in arsenal.GUNS else p.gun,p.pos)
        rate=(1.25 if p.haste or p.enhanced else 1.2 if p.sprint else 1)*(.7 if p.jam else 1)
        interval=gun["cooldown"]/rate+p.cadence
        p.cool=max(1,round(interval))
        p.cadence=interval-p.cool
        p.ammo-=1
        if p.gun=="deagle":
            p.deagle=p.ammo
        if not p.ammo and p.gun!=p.base:
            p.overheat=0
            p.equip(p.base,p.saved_ammo)

    def use_skill(self,p,pointer=None):
        if p.suppressed or (p.rooted and p.agent in ("aero","death","void","timer")):
            return
        a=p.agent
        if a=="solar":
            return
        if a=="blade":
            if p.guard:
                arsenal.release(self,p)
                return
            if p.thrown:
                return
        if a=="core" and (p.gun in arsenal.GUNS or p.charge>=100):
            return
        if a in ("hawk","blaze"):
            for shot in self.shots:
                if shot.owner is p and shot.kind in ("fire","recon"):
                    self.explode(shot)
                    self.shots.remove(shot)
                    return
        if a=="thor" and not p.thor_uses:
            return
        if p.skill or (p.grounded and a in ("void","death","aero")):
            return
        if a=="sniper" and (p.gun=="awp" or not p.deagle):
            return
        if a=="space" and self.mode=="defuse":
            self.use_anchor(p)
            return
        self.ability(p,2)
        p.skill=15 if a=="aero" and p.haste else E_CD[a]*60
        if a=="blade":
            p.guard=120
        elif a=="core":
            p.charge=min(100,p.charge+20)
            self.note(p,"에너지 충전")
        elif a=="warden":
            self.shots.append(Shot(p,"emp",p.pos.copy(),V(),(14,14),"#ffb33a",life=30,target=aim(p,pointer)))
        elif a=="aero":
            p.dash,p.dash_vector=15,p.direction*10
        elif a=="death":
            for _ in range(14 if p.enhanced else 9):
                dest=self.destination(p,p.direction*15)
                if dest==p.pos or p.hp<=0:
                    break
                p.pos=dest
            for q in self.enemies(p):
                if p.hp>0 and p.pos.distance_to(q.pos)<=(135 if p.enhanced else 85):
                    self.hurt(q,999,p,"사신 돌진")
        elif a=="void":
            p.pos=self.destination(p,p.direction*180,p.cross)
            q=self.other(p) if self.enemies(p) else None
            if q and not q.immune:
                q.jam=180
        elif a=="aura":
            p.ward=120
            p.slow=p.silence=p.jam=p.panic=p.blind=p.veil=p.shake=p.grounded=p.burning=0
        elif a=="space":
            p.shifted=720
            self.move_border(250 if p.team else 550)
        elif a=="timer":
            pos,hp=p.history[0] if p.history else (p.pos,p.hp)
            p.pos,p.hp=pos.copy(),hp
            self.unstick(p)
            self.note(p,"되감기")
        elif a=="thor":
            p.thor_uses-=1
            p.aim=aim(p,pointer) if pointer is not None else p.pos.copy()
        elif a=="sniper":
            if p.gun=="deagle":
                p.equip(p.base,p.saved_ammo)
            else:
                p.saved_ammo=p.ammo
                p.equip("deagle",p.deagle)
        else:
            info=AGENTS[a]
            self.shots.append(Shot(p,info["type"],p.pos.copy(),p.direction*(20 if a=="hawk" else 12),
                                   (16,16),info["color"]).aim_at(pointer if a in ("hawk","blaze") else None))

    def move_border(self,mid):
        self.mid=mid
        for q in self.players:
            if not q.cross and not q.flight:
                q.pos.x=max(q.pos.x,mid+15) if q.team else min(q.pos.x,mid-15)
                self.unstick(q)

    def ultimate(self,p,pointer=None):
        if p.suppressed or (p.rooted and p.agent in ("thor","void")):
            return
        a=p.agent
        if a in ("blade","core","solar"):
            arsenal.ultimate(self,p,pointer)
            return
        if a=="gravity":
            for b in self.shots:
                if b.owner is p and b.kind=="hole":
                    self.shots.remove(b)
                    self.collapse(b)
                    return
        if p.charge<p.required or (p.grounded and a in ("thor","void")):
            return
        if a=="void" and self.mode=="defuse" and len(self.players)==10:
            self.begin_warp(p,pointer)
            return
        self.ability(p,3)
        p.charge=0
        self.note(p,"궁극기")
        if a=="warden":
            wave=Shot(p,"lockwave",p.pos.copy(),unit(p.direction)*19,(128,128),"#ffb33a",life=48)
            self.shots.append(wave)
        elif a=="hawk":
            p.laser,p.ray=48,p.direction.copy()
        elif a=="death":
            for y in (-20,20):
                self.shots.append(Shot(p,"reaper",p.pos+V(0,y),V(),(20,20),"#dd76ff",999,720,60))
            p.enhanced=720
        elif a=="aero":
            p.haste=1800
        elif a in ("blaze","timer"):
            p.revive=aim(p,pointer) if a=="blaze" and pointer is not None else p.pos.copy()
            if a=="timer":
                if self.mode=="defuse":
                    p.haste=max(p.haste,300)
                else:
                    p.cross=7200
        elif a=="aura":
            p.heal=600
        elif a=="void":
            p.pos=aim(p,pointer) if pointer is not None else self.destination(p,p.direction*690,True)
            self.unstick(p)
            p.hp=min(p.max_hp,p.hp+30)
        elif a=="gravity":
            self.shots.append(Shot(p,"hole",p.pos.copy(),p.direction*8,(10,10),"#bc8cf2",50,30).aim_at(pointer))
        elif a=="space":
            self.clear=240
        elif a=="sniper":
            if p.gun==p.base:
                p.saved_ammo=p.ammo
            p.equip("awp")
        elif a=="thor":
            p.aim=None
            p.flight,p.strike=300,0

    def collapse(self,b):
        self.cue("boom",b.pos)
        self.area(b.owner,"pulse",b.pos,b.radius,18,b.color)
        for t in self.enemies(b.owner):
            if t.slam_owner is b.owner and t.ignore_mid:
                t.force=0
                t.slam_owner=None
            if t.pos.distance_to(b.pos)<b.radius:
                self.hurt(t,b.damage,b.owner,"블랙홀")

    def explode(self,b):
        fire=b.kind=="fire"
        self.cue("fire" if fire else "pulse",b.pos,.7)
        self.area(b.owner,b.kind,b.pos,120 if fire else 150,300 if fire else 40,b.color)
        for target in self.enemies(b.owner):
            if not fire and not target.immune and target.pos.distance_to(b.pos)<150:
                target.slow,target.silence=180,90
                self.note(target,"무력화")

    def projectile(self,b):
        enemies=self.enemies(b.owner)
        if b.kind in ("sword","heat","sunflash","sunstrike"):
            return arsenal.projectile(self,b,enemies)
        if b.kind in ("emp","drone","lockwave"):
            from .warden import advance
            return advance(self,b,enemies)
        if not enemies and b.kind in ("pull","reaper"):
            return False
        if b.kind=="beam":
            if b.life==9:
                self.cue("laser",b.pos)
                for q in enemies:
                    delta=q.pos-b.pos
                    if delta.dot(b.vel)>=0 and abs(delta.cross(unit(b.vel)))<=24:
                        self.hurt(q,80,b.owner,"레이저")
            b.life-=1
            return b.life>0
        if b.kind=="bolt":
            b.life-=1
            if not b.life and b.damage:
                self.cue("thunder",b.pos)
                for q in enemies:
                    if b.pos.distance_to(q.pos)<b.size[0]:
                        self.hurt(q,b.damage,b.owner,"낙뢰")
            return b.life>0
        if b.kind=="clone":
            b.life-=1
            v=b.pos+b.vel
            if not pg.Rect((0,0),self.world).contains(bounds(v)) or bounds(v).collidelist(self.walls)>=0:
                b.vel*=-1
            else:
                b.pos=v
            return b.life>0 and b.hp>0
        if b.kind=="reaper":
            b.life-=1
            t=min(enemies,key=lambda q:q.pos.distance_squared_to(b.pos))
            delta=t.pos-b.pos
            for v in sorted((V(delta.x,0),V(0,delta.y)),key=V.length_squared,reverse=True):
                dest=b.pos+unit(v)*3.5
                if v and bounds(dest,b.size).collidelist(self.walls)<0:
                    b.pos=dest
                    break
            if bounds(b.pos,b.size).colliderect(bounds(t.pos)):
                self.hurt(t,b.damage,b.owner,"사신")
                b.hp-=10
            return b.hp>0 and b.life>0

        steps=int(b.vel.length()/5)+1
        step=b.vel/steps
        reached=False
        for _ in range(steps):
            reached=b.target is not None and b.pos.distance_squared_to(b.target)<=step.length_squared()+1e-8
            if reached:
                b.pos.update(b.target)
            else:
                b.pos+=step
            box=bounds(b.pos,b.size)
            wall=box.collidelist(self.walls)>=0
            if b.kind=="awp" or b.bonus=="pierce":
                wall=not self.clear and any(box.colliderect(w) for w,_ in self.barriers)
            edge=not pg.Rect((0,0),self.world).contains(box)
            t=next((q for q in enemies if box.colliderect(bounds(q.pos))),None)
            if b.kind=="hole":
                if wall or edge or reached or b.landed:
                    break
                continue
            if b.kind=="flash" and (wall or edge or t or reached):
                self.cue("pop",b.pos,.55)
                self.area(b.owner,"pulse",b.pos,145,18,b.color)
                # Keep direct hits for enemies. Close impacts also blind the caster.
                if t and not wall and not edge and not t.immune:
                    t.blind=max(t.blind,120)
                caster=b.owner
                if caster.hp>0 and not caster.immune and caster.pos.distance_to(b.pos)<=145:
                    caster.blind=max(caster.blind,120)
                return False
            if b.kind in ("fire","recon","scan") and (wall or edge or reached or (t and b.target is None)):
                if b.kind=="scan":
                    self.area(b.owner,"scan",b.pos,210,240,"#00cfef")
                else:
                    self.explode(b)
                return False
            if wall or edge:
                return False
            if b.target is not None:
                # Ground-targeted rounds pass fighters without triggering direct-hit logic.
                continue
            if b.damage:
                for _,w,_,holes in self.flames:
                    if box.colliderect(w):
                        axis=1 if w.h>w.w else 0
                        holes[int(b.pos[axis])//32]=42
                for r in self.shots:
                    if r.owner.team!=b.owner.team and r.kind in ("clone","reaper") and r.hp>0 and box.colliderect(bounds(r.pos,r.size)):
                        r.hp-=b.damage
                        return False
            if b.kind=="pull":
                q=min(enemies,key=lambda q:q.pos.distance_squared_to(b.pos))
                if b.pos.distance_to(q.pos)<45:
                    if not q.immune:
                        q.force,q.impulse,q.ignore_mid=10,-b.vel*.8,False
                        q.stun=36
                    return False
            elif t:
                if t.immune:
                    return False
                if b.kind in ("knife","track") or b.bonus=="mark":
                    duration={"knife":240,"track":300}.get(b.kind,180)
                    t.reveal=max(t.reveal,duration)
                damage=b.damage
                if b.kind=="bullet" and t.agent=="sniper":
                    damage=int(damage*.85+.5)
                head=b.kind in ("bullet","deagle","awp") and b.pos.y<t.pos.y-5
                if head:
                    self.cue("head",b.owner.pos)
                    damage={"deagle":95,"awp":200}.get(b.kind,round(damage*1.6))
                before=t.hp+t.shield
                source=WEAPONS[b.weapon]["name"] if b.weapon else {"knife":"단검","track":"추적 화살"}.get(b.kind,"총격")
                if b.owner.agent=="blade" and b.weapon and self.mode!="normal":
                    b.owner.combo+=1
                    if b.owner.combo==3:
                        b.owner.combo=0
                        b.owner.resonance=240
                        self.note(b.owner,"궤도 공명")
                self.hurt(t,damage,b.owner,source,head,-b.vel)
                if b.weapon=="napalm":
                    self.area(b.owner,"napalm_blast",b.pos,50,8,"#ff8034")
                    for q in enemies:
                        if q is not t and b.pos.distance_to(q.pos)<=50 and arsenal.clear_path(self,b.pos,q.pos):
                            self.hurt(q,6,b.owner,"네이팜")
                if self.mode=="defuse" and damage>0 and t.hp+t.shield<before and b.owner.hp>0:
                    b.owner.hit_flash=16 if t.hp<=0 else 9
                return False
        if b.kind=="hole":
            if not b.landed:
                if b.target is None:
                    b.life-=1
                if wall or edge or reached or not b.life:
                    b.landed,b.vel,b.life=True,V(),240
                    b.target=None
                return True
            b.life-=1
            if b.life<=0:
                self.collapse(b)
                return False
            for t in enemies:
                if not (t.immune or t.slam_cooldown) and b.pos.distance_to(t.pos)<b.radius:
                    t.force,t.impulse,t.ignore_mid=2,unit(b.pos-t.pos)*3,True
                    t.slam_owner=b.owner
            return True
        return True

    def terrain(self):
        for barrier in self.barriers:
            barrier[1]-=1
        self.barriers=[v for v in self.barriers if v[1]>0]
        for flame in self.flames:
            owner,w,life,holes=flame
            for key in list(holes):
                holes[key]-=1
                if not holes[key]:
                    del holes[key]
            if life%12==0:
                for q in self.enemies(owner):
                    axis=1 if w.h>w.w else 0
                    if w.colliderect(bounds(q.pos)) and int(q.pos[axis])//32 not in holes:
                        self.hurt(q,3,owner,"화염벽")
            flame[2]-=1
        self.flames=[v for v in self.flames if v[2]>0]
        for zone in self.zones:
            b,radius,life=zone
            for q in self.enemies(b.owner):
                if q.immune or b.pos.distance_to(q.pos)>=radius:
                    continue
                if b.kind=="fire":
                    q.burning=2
                    if life%15==0:
                        self.hurt(q,5,b.owner,"화염 지대")
                elif b.kind=="sunburn" and life%15==0:
                    self.hurt(q,2,b.owner,"작열 지대")
                elif b.kind=="gravity":
                    q.grounded=2
                elif b.kind=="scan":
                    q.reveal=max(q.reveal,2)
            zone[2]-=1
        self.zones=[z for z in self.zones if z[2]>0]

    def tick(self, keys, pointers=(None,)*10):
        if self.phase!="battle":
            return
        try:
            for p in self.players:
                if p.hp>0 and p.agent=="timer" and not self.freeze:
                    p.history.append((p.pos.copy(),p.hp))
            # Resolve time stop before any player can attack, regardless of seat.
            if not self.freeze and self.mode!="normal":
                for p in self.players:
                    key=KEYS[p.side][8]
                    if p.agent=="timer" and key in keys and key not in self.previous:
                        cast(self,p,0,pointers[p.side])
            if self.freeze:
                for p in self.players:
                    if self.freeze<90 and p.agent=="timer" and p.cooldowns[0]:
                        p.cooldowns[0]-=1
                    if p.hp>0:
                        self.move(p,keys,pointers[p.side])
                self.freeze-=1
                self.previous=keys.copy()
                return
            self.time-=1
            if self.mode=="defuse" and self.planted:
                self.fuse_sound()
            elif self.mode!="practice" and 0<self.time<=600 and self.time%60==0:
                self.cue("warn",level=.48)
            if not self.time and self.mode=="defuse":
                self.expire()
            if not self.time:
                totals=[sum(p.damage for p in self.players if p.team==team) for team in (0,1)]
                self.finish(None if totals[0]==totals[1] else self.players[int(totals[1]>totals[0])])
            if self.clear:
                self.clear-=1
                if not self.clear:
                    for p in self.players:
                        self.unstick(p)
            for p in self.players:
                if p.shifted:
                    p.shifted-=1
                    if not p.shifted:
                        self.move_border(400)
                if p.hp>0:
                    self.timers(p)
                    if p.hp>0 and self.mode!="normal":
                        arsenal.tick(self,p)
            for p in self.players:
                if p.hp>0:
                    self.control(p,keys,pointers[p.side])
            if self.mode=="defuse":
                self.objectives(keys)
            self.previous=keys.copy()
            self.shots=[b for b in self.shots if b.hp>0 and self.projectile(b)]
            self.terrain()
            self.notes=[(pos,text,life-1,i) for pos,text,life,i in self.notes if life>1]
        except RoundOver:
            return

