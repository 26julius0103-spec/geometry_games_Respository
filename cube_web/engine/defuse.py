"""Objective rules. All timers, pickups and positions replay in seat order."""
from .skills import E_CD
import pygame as pg
from .match import Match, KEYS, V, bounds


ANCHOR_RANGE=320


# Stretch approaches by 9/8 while keeping the planting footprint compact.
SIZES={6:(2016,1134),8:(2520,1386),10:(3024,1700)}
PLANT,DISARM,FUSE=240,420,2400
BUY_TICKS=25*60
STATIONS={
    "bind":((152,442),(1440,442)),
    "maze":((665,374),(935,407)),
    "electro":((633,546),(958,546)),
}
RAIL_PERIOD=8*60
FERRY_WAIT=10*60


def plan(arena,size):
    """The roof outlines, collision boxes and radar share the same edges."""
    w,h=size
    def rect(x,y,a,b):
        left,top=round(w*x/1600),round(h*y/900)
        return pg.Rect(left,top,round(w*(x+a)/1600)-left,round(h*(y+b)/900)-top)
    sites,blocks={"bind":harbor,"maze":market,"electro":reactor}[arena](rect)
    for site in sites:
        center=site.center
        site.size=round(site.w*8/9),round(site.h*8/9)
        site.center=center
    return sites,[(kind,rect(*box)) for kind,*box in blocks]


def harbor(rect):
    sites=[rect(140,174,252,180),rect(1208,174,252,180)]
    # Perimeter, defender gallery, and two wings framing the upper mid entrance.
    blocks=[
        ("edge",0,0,228,128),("edge",1372,0,228,128),
        ("edge",0,128,48,347),("edge",1552,128,48,450),
        ("edge",0,475,102,118),("edge",0,593,62,125),
        ("edge",0,718,144,182),("edge",1456,728,144,172),
        ("edge",1480,578,120,150),
        ("roof",228,0,250,34),("roof",1122,0,250,30),
        ("roof",460,156,204,130),("roof",936,156,204,78),
        ("roof",404,156,56,78),
        ("garden",48,128,78,122),("garden",1474,263,78,110),
        # A long bends around a courtyard. B main splits around an island.
        ("roof",352,474,88,80),
        ("roof",254,666,307,62),("roof",440,554,121,112),
        ("roof",1160,386,122,153),
        ("roof",1056,650,290,78),("roof",1056,539,104,111),
        ("garden",1308,520,78,48),
        ("garden",144,833,480,67),("garden",976,833,480,67),
        ("landmark",746,308,108,92),
        ("tower",595,286,69,48),("tower",936,330,68,68),
        ("garden",324,110,80,64),("roof",1140,112,68,122),
        ("roof",48,250,76,80),
    ]
    blocks.extend([("roof",202,378,238,96),("roof",1282,386,104,48),
                   ("roof",440,422,185,132),("roof",1004,376,156,163),
                   ("tower",561,554,135,96),("tower",945,539,111,94),
                   ("garden",48,330,62,46)])
    return sites,blocks


def market(rect):
    # Switchback approach to the north courtyard, south bazaar behind a row of shops.
    sites=[rect(226,166,256,184),rect(1190,335,262,184)]
    return sites,[
        ("edge",0,0,224,246),("edge",224,0,340,66),
        ("edge",0,246,74,444),("edge",0,690,338,210),
        ("edge",338,842,290,58),("edge",968,842,408,58),
        ("edge",1376,636,224,264),("edge",1490,306,110,330),
        ("edge",1128,0,472,128),("garden",1410,128,190,178),
        ("roof",74,246,152,116),("roof",482,156,150,164),
        ("roof",632,156,72,74),("roof",922,126,112,180),
        ("roof",1034,222,210,84),("garden",1352,222,58,84),
        ("roof",210,460,272,106),("roof",482,422,98,144),
        ("garden",338,690,44,62),
        ("roof",510,656,160,92),("tower",670,590,64,158),
        ("landmark",718,304,108,96),("garden",826,304,96,52),
        ("roof",836,492,214,128),("roof",950,620,100,115),
        ("roof",1050,492,50,64),("roof",1210,556,166,80),
        ("garden",1250,732,126,110),
    ]


def reactor(rect):
    # A long reactor core splits mid into independent west and east galleries.
    sites=[rect(116,326,260,186),rect(1074,178,260,186)]
    return sites,[
        ("edge",0,0,396,110),("edge",0,110,116,402),
        ("edge",0,512,210,388),("edge",210,830,386,70),
        ("edge",1004,830,596,70),("edge",1518,0,82,830),
        ("edge",1240,0,278,78),("edge",1360,78,158,180),
        ("roof",222,206,286,120),("tower",508,206,80,84),
        ("roof",394,430,166,138),("roof",320,568,240,150),
        ("tower",706,282,188,96),("landmark",706,378,188,154),
        ("tower",706,532,188,102),
        ("roof",986,122,88,144),("roof",894,122,92,78),
        ("roof",1022,374,354,110),("tower",1022,484,106,94),
        ("roof",1240,580,136,132),("roof",1012,676,228,36),
        ("tower",116,110,106,96),
    ]


def layout(arena,size):
    sites,blocks=plan(arena,size)
    return sites,[r for _,r in blocks]


class Defuse(Match):
    def __init__(self,agents,arena,sound=None):
        self.reason=""
        super().__init__(agents,arena,"defuse",sound)
        self.goal=7

    def new_round(self):
        super().new_round()
        self.world=SIZES[len(self.players)]
        w,h=self.world
        self.sites,self.cover=layout(self.arena,self.world)
        self.attack=int(self.round>6)
        self.prep=BUY_TICKS
        self.gate_fade=0
        self.stations=[V(round(x*w/1600),round(y*h/900)) for x,y in STATIONS[self.arena]]
        self.station_clock=0
        self.ferry_wait=0
        self.well_users=set()
        self.carrier=self.players[self.attack+2*((self.round-1)%(len(self.players)//2))]
        self.planted=False
        self.bomb=None
        self.drops=[]
        self.worker=None
        self.progress=0
        for p in self.players:
            p.world=self.world
            p.stock=[0,0]
            p.walking=False
            x=w/2+(p.side//2-(len(self.players)//2-1)/2)*58
            attacking=p.team==self.attack
            p.pos.update(x,h-53 if attacking else 53)
            p.direction.update(0,-1 if attacking else 1)
            if self.round==7:
                p.credits,p.shield,p.base=800,0,"classic"
                p.equip(p.base)

    def gate_y(self,team):
        depth=round(self.world[1]*.18)
        return self.world[1]-depth if team==self.attack else depth

    def prepare_tick(self,keys,pointers):
        # The round clock, damage, abilities and shooting stay dormant until release.
        for p in self.players:
            p.walking=KEYS[p.side][12] in keys
            pointer=pointers[p.side]
            self.move(p,keys,None if pointer is None else self.camera(p)+pointer)
            self.swap_weapon(p,keys)
        self.previous=keys.copy()
        self.prep-=1
        if self.prep in (180,120,60):
            self.cue("warn",level=.38)

    def destination(self,p,delta,cross=False):
        if self.phase!="shop":
            return super().destination(p,delta,cross)
        target=p.pos+delta
        gate=self.gate_y(p.team)
        lo,hi=(gate+15,self.world[1]-15) if p.team==self.attack else (15,gate-15)
        target.update(max(15,min(self.world[0]-15,target.x)),max(lo,min(hi,target.y)))
        return p.pos if bounds(target).collidelist(self.cover)>=0 else target

    def camera(self,p):
        return V(max(0,min(self.world[0]-800,round(p.pos.x)-400)),
                 max(0,min(self.world[1]-400,round(p.pos.y)-200)))

    def anchor_action(self,p):
        if p.anchor is None:
            return "설치"
        if p.pos.distance_to(p.anchor)>ANCHOR_RANGE:
            return "회수"
        return "복귀" if self.warp_valid(p.anchor) else "막힘"

    def use_anchor(self,p):
        if p.rooted or p.grounded:
            return
        action=self.anchor_action(p)
        if action=="설치":
            if not self.warp_valid(p.pos) or bounds(p.pos).collidelist(self.cover)>=0:
                self.note(p,"설치 불가")
                return
            p.anchor=p.pos.copy()
            self.ability(p,2)
        elif action=="막힘":
            self.note(p,"복귀 지점 막힘")
            return
        else:
            if action=="복귀":
                self.cue("warp",p.pos)
                p.pos=p.anchor
                p.cool=max(p.cool,24)
                p.skill=E_CD[p.agent]*60
            else:
                p.skill=240
            p.anchor=None
            self.cue("warp",p.pos)
        self.note(p,"앵커 "+action)

    def station_at(self,p):
        if (self.phase!="battle" or self.freeze or p.hp<=0 or p.flight or p.disabled
                or p.placing or p.warp_ticks or p.aim is not None):
            return None
        for i,point in enumerate(self.stations):
            if self.arena=="electro":
                if bounds(point,(84,130)).collidepoint(p.pos):
                    return i
            elif self.within(p,point,53):
                return i
        return None

    @property
    def active_rail(self):
        return self.station_clock//RAIL_PERIOD%2

    def use_station(self,p):
        i=self.station_at(p)
        if i is None:
            return False
        if self.arena=="bind" and not self.ferry_wait and not (p.grounded or p.rooted):
            exit_pos=self.stations[1-i]
            if not self.warp_valid(exit_pos) or any(
                    q.hp>0 and q is not p and bounds(q.pos).colliderect(bounds(exit_pos))
                    for q in self.players):
                self.note(p,"선착장 막힘")
                return True
            self.ferry_wait=FERRY_WAIT
            self.cue("warp",p.pos)
            p.pos=exit_pos.copy()
            self.cue("warp",p.pos)
            self.note(p,"B 부두 도착" if i==0 else "A 부두 도착")
            return True
        if self.arena=="maze" and p.side not in self.well_users and p.hp<p.max_hp:
            self.well_users.add(p.side)
            hp=p.hp
            p.hp=min(p.max_hp,p.hp+20)
            self.note(p,f"우물 +{p.hp-hp:g} HP")
            self.cue("heal",p.pos)
            return True
        return False

    def terrain(self):
        super().terrain()
        self.station_clock+=1
        self.ferry_wait=max(0,self.ferry_wait-1)
        if self.arena=="electro":
            for p in self.players:
                if not p.grounded and self.station_at(p)==self.active_rail:
                    if not p.rail:
                        self.cue("pulse",p.pos,.42)
                    p.rail=73

    def warp_valid(self,pos):
        return (pos is not None and 15<=pos.x<=self.world[0]-15 and 15<=pos.y<=self.world[1]-15
                and bounds(pos).collidelist(self.walls)==-1)

    def begin_warp(self,p,point):
        if not self.warp_valid(point) or self.warp_blocked(p):
            return
        p.warp_target=point.copy()
        p.warp_ticks=60
        self.cue("cloak",p.pos,.65)

    def warp_blocked(self,p):
        return p.hp<=0 or p.suppressed or p.rooted or p.disabled or p.grounded or p.blind or p.placing or p.ward or p.charge<p.required

    def tick(self,keys,pointers=(None,)*10):
        if self.gate_fade:
            self.gate_fade-=1
        aim=[]
        for p in self.players:
            p.walking=KEYS[p.side][12] in keys
            point=pointers[p.side]
            # Only the 5v5 Void Q tap uses whole-map coordinates.
            if (point is not None and p.agent=="void" and len(self.players)==10
                    and KEYS[p.side][7] in keys and not p.warp_ticks):
                aim.append(V(point[0]*self.world[0]//800,point[1]*self.world[1]//400))
            else:
                aim.append(None if point is None else self.camera(p)+point)
        if self.freeze:
            self.worker=None
            self.progress=0
        super().tick(keys,aim)

    def win(self,team,reason):
        self.reason=reason
        self.finish(self.players[team])

    def expire(self):
        if self.planted:
            self.cue("boom",self.bomb)
            self.win(self.attack,"폭발")
        self.win(1-self.attack,"시간 초과")

    def eliminate(self,p,attacker):
        p.hp=0
        p.anchor=None
        ammo=p.ammo if p.gun==p.base else p.saved_ammo
        self.drops.append((self.drop_position(p),p.base,ammo))
        if self.carrier is p:
            self.bomb=self.drop_position(p)
            self.carrier=None
        if self.worker is p:
            self.worker=None
            self.progress=0
        if any(q.hp>0 and q.team==p.team for q in self.players):
            return
        if not self.planted or p.team!=self.attack:
            self.win(1-p.team,"상대 전멸")

    def drop_position(self,p):
        # Flight and Space's ultimate can put a player inside permanent cover.
        point=p.pos.copy()
        for radius in range(0,401,5):
            for dx,dy in ((0,1),(0,-1),(1,0),(-1,0)):
                pos=point+V(dx,dy)*radius
                box=bounds(pos)
                if pg.Rect((0,0),self.world).contains(box) and box.collidelist(self.cover)<0:
                    return pos
        return point

    def within(self,p,pos,radius):
        return (p.pos.distance_squared_to(pos)<=radius**2
                and not any(w.clipline(p.pos,pos) for w in self.walls))

    def nearby(self,p):
        return min((item for item in self.drops if self.within(p,item[0],55)),
                   key=lambda item:(p.pos.distance_squared_to(item[0]),item[1]=="classic"),default=None)

    def can_work(self,p):
        if p.hp<=0 or p.warp_ticks or p.disabled or p.immune or p.aim is not None or p.placing or bounds(p.pos).collidelist(self.cover)>=0:
            return False
        if self.planted:
            return p.team!=self.attack and self.within(p,self.bomb,58)
        return p is self.carrier and any(r.collidepoint(p.pos) for r in self.sites)

    def control(self,p,keys,pointer=None):
        if not p.warp_ticks and p.agent=="void" and len(self.players)==10 and KEYS[p.side][5] in keys and KEYS[p.side][7] in keys:
            return
        if p.warp_ticks:
            if KEYS[p.side][5] in keys or self.warp_blocked(p) or not self.warp_valid(p.warp_target):
                p.warp_ticks=0
                p.warp_target=None
                self.note(p,"전이 취소")
                return
            p.warp_ticks-=1
            if not p.warp_ticks:
                self.ability(p,3)
                p.pos,p.warp_target=p.warp_target,None
                p.charge=0
                p.hp=min(p.max_hp,p.hp+30)
                self.cue("warp",p.pos)
                self.note(p,"장거리 전이")
            return
        use=KEYS[p.side][10]
        if use in keys and self.can_work(p):
            p.reload=0
            p.stealth=0
            return
        if use in keys and use not in self.previous and self.use_station(p):
            return
        self.swap_weapon(p,keys)
        super().control(p,keys,pointer)

    def swap_weapon(self,p,keys):
        pick,_,drop=KEYS[p.side][11:14]
        if p.aim is None and not (p.disabled or p.flight or p.placing) and p.gun==p.base:
            item=self.nearby(p) if pick in keys and pick not in self.previous else None
            if item:
                self.drops.remove(item)
                if p.base!="classic" or item[1]=="classic":
                    self.drops.append((self.drop_position(p),p.base,p.ammo))
                p.receipt=None
                _,p.base,ammo=item
                p.equip(p.base,ammo)
                self.cue("equip",p.pos)
            elif drop in keys and drop not in self.previous and p.base!="classic":
                self.drops.append((self.drop_position(p),p.base,p.ammo))
                p.receipt=None
                p.base="classic"
                p.equip(p.base)
                self.cue("equip",p.pos)

    def fuse_sound(self):
        # Tick on the simulation clock, so time stops also pause the sound.
        interval=90 if self.time>1200 else 60 if self.time>600 else 30 if self.time>180 else 15
        if self.time>0 and self.time%interval==0:
            self.cue("fuse_tick",self.bomb if self.time>600 else None,.85 if self.time>600 else .62)

    def work_sound(self):
        # Short one-shots never leave a looping channel behind on interruption.
        point=self.bomb if self.planted else self.worker.pos
        if self.progress==1:
            self.cue("disarm_start" if self.planted else "plant_start",point)
        elif self.planted:
            if self.progress%60 in (19,46) and self.progress<DISARM-20:
                self.cue("disarm_turn" if self.progress%60==19 else "disarm_click",point,.78)
        elif self.progress%60 in (25,43) and self.progress<PLANT-20:
            self.cue("plant_key" if self.progress%60==25 else "plant_tap",point,.84)

    def objectives(self,keys):
        if self.bomb is not None and not self.planted:
            for p in self.players:
                if p.team==self.attack and p.hp>0 and not p.flight and self.within(p,self.bomb,42):
                    self.carrier,self.bomb=p,None
                    self.cue("equip",p.pos)
                    break
        candidates=[p for p in self.players if KEYS[p.side][10] in keys and self.can_work(p)]
        if self.worker not in candidates:
            self.progress=0
            self.worker=next(iter(candidates),None)
        if self.worker is None:
            return
        self.progress+=1
        self.work_sound()
        if self.planted:
            if self.progress>=DISARM:
                self.worker.objectives+=1
                self.cue("disarm_done")
                self.win(1-self.attack,"해체 성공")
        elif self.progress>=PLANT:
            self.worker.objectives+=1
            self.bomb=self.worker.pos.copy()
            self.planted=True
            self.time=FUSE
            self.carrier=self.worker=None
            self.progress=0
            self.cue("plant_done")

