"""Warden mechanics use only replicated inputs and tick counters."""
import math
import pygame as pg

SCAN=180
EMP=136
GOLD="#ffb33a"
TEAL="#53f3ec"
INK="#122334"

def advance(m,b,enemies):
    if b.kind=="drone":
        b.pos.move_towards_ip(b.target,10)
        if b.life%30==0:
            for q in enemies:
                if not q.immune and q.pos.distance_squared_to(b.pos)<=SCAN**2:
                    q.scanned=30
                    q.reveal=max(q.reveal,q.scanned)
        b.life-=1
        return b.life>0
    if b.kind=="emp":
        b.pos+=(b.target-b.pos)/b.life
        b.life-=1
        if b.life:
            return True
        m.area(b.owner,"pulse",b.pos,EMP,24,GOLD)
        m.cue("pulse",b.pos)
        for q in enemies:
            if q.immune or q.pos.distance_squared_to(b.pos)>EMP**2:
                continue
            q.suppressed=241
            q.aim=None
            q.placing=False
            q.channel=q.warp_ticks=0
            q.warp_target=None
            m.note(q,"스킬 봉쇄")
        return False
    # Each wave can bind a target only once, even while passing through it.
    if not b.vel:
        return False
    end=b.pos+b.vel
    if any(w.clipline(b.pos,end) for w in m.walls):
        return False
    b.pos=end
    for q in enemies:
        delta=q.pos-b.pos
        if q.immune or q.side in b.struck:
            continue
        direction=b.vel.normalize()
        if abs(delta.dot(direction))<=19 and abs(delta.cross(direction))<=78:
            if any(w.clipline(b.pos,q.pos) for w in m.walls):
                continue
            b.struck.add(q.side)
            q.rooted=301
            q.channel=q.dash=q.warp_ticks=0
            q.warp_target=None
            m.note(q,"이동 구속")
            m.cue("freeze",q.pos,.55)
    b.life-=1
    return b.life>0 and pg.Rect((0,0),m.world).collidepoint(b.pos)


def draw_shot(s,b):
    pos=b.pos
    if b.kind=="drone":
        r=round(SCAN*(1-b.life%30/30))
        pg.draw.circle(s,TEAL,pos,r,1)
        pos=pos+(0,round(3*math.sin(b.life*.16))-10)
        for a in (-1,1):
            rotor=pos+(a*14,-4)
            pg.draw.circle(s,INK,rotor,7)
            pg.draw.circle(s,TEAL,rotor,6,2)
            pg.draw.line(s,INK,rotor,pos,4)
        pg.draw.circle(s,INK,pos,9)
        pg.draw.circle(s,GOLD,pos,5)
        pg.draw.circle(s,TEAL,pos,3)
    elif b.kind=="emp":
        air=pos+(0,-58*math.sin(math.pi*b.life/30))
        pg.draw.circle(s,INK,pos,4)
        pg.draw.circle(s,INK,air,10)
        pg.draw.circle(s,GOLD,air,8,3)
        pg.draw.circle(s,"white",air,3)
        pg.draw.circle(s,GOLD,b.target,EMP,1)
    else:
        f=b.vel.normalize()
        n=f.rotate(90)
        for offset,color,w in ((14,INK,8),(7,GOLD,6),(0,"white",3)):
            start=pos-f*offset
            pg.draw.lines(s,color,False,[start+n*d-f*(d*d/180) for d in range(-64,65,8)],w)


def draw_status(s,p):
    if p.rooted:
        pg.draw.circle(s,GOLD,p.pos,26,3)
        for d in ((25,0),(-25,0),(0,25),(0,-25)):
            pg.draw.circle(s,INK,p.pos+d,5)
            pg.draw.circle(s,GOLD,p.pos+d,3)
    if p.suppressed:
        pos=p.pos+(0,-46)
        pg.draw.circle(s,INK,pos,9)
        pg.draw.circle(s,GOLD,pos,8,2)
        pg.draw.line(s,GOLD,pos+(-5,-5),pos+(5,5),2)

