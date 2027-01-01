"""Combat shared by the three survival weapon agents. All durations use 60 Hz."""
import math
from . import weapon_fx as fx
import pygame as pg
from .skills import aim

V=pg.Vector2
ENERGY=("core","solar")
GUNS=("flux","napalm")
RED="#ff3964"
GOLD="#ffdb56"


def clear_path(m,start,end):
    return not any(w.clipline(start,end) for w in m.walls)


def special(m,p,index,point,face):
    from .match import Shot
    if p.agent=="blade":
        if index:
            p.dash,p.dash_vector=9,face*15
            p.cool=max(24,p.cool)
            p.swept=set()
            sweep(m,p)
        else:
            p.thrown=True
            m.shots.append(Shot(p,"sword",p.pos.copy(),face*16,(14,14),RED,20,38))
    elif p.agent=="core":
        if index:
            p.sprint=180
        else:
            m.shots.append(Shot(p,"heat",p.pos.copy(),V(),(12,12),"#ff7438",25,30,target=point))
    elif index:
        m.shots.append(Shot(p,"sunflash",p.pos.copy(),V(),(12,12),GOLD,life=24,target=point))
    else:
        wall=pg.Rect(0,0,20,182) if abs(face.x)>=abs(face.y) else pg.Rect(0,0,182,20)
        wall.center=point
        wall.clamp_ip(pg.Rect((0,0),m.world))
        m.flames.append([p,wall,300,{}])
        m.area(p,"sunburn",point,74,300,GOLD)


def sweep(m,p):
    for q in m.enemies(p):
        if q.side not in p.swept and q.pos.distance_to(p.pos)<=78 and clear_path(m,p.pos,q.pos):
            p.swept.add(q.side)
            p.contacts[q.side]=25
            m.hurt(q,20,p,"진홍의 쇄도")


def release(m,p):
    from .match import unit
    p.guard=0
    m.area(p,"pulse",p.pos,90,15,RED)
    m.cue("dash",p.pos)
    for q in m.enemies(p):
        d=q.pos-p.pos
        if not q.immune and d.length()<=90 and d.dot(p.direction)>=0 and clear_path(m,p.pos,q.pos):
            q.force,q.impulse,q.ignore_mid=8,unit(d or p.direction)*9,False
            m.hurt(q,10,p,"회전 결계")


def switch(m,p):
    if p.gun in GUNS:
        p.charge=p.ammo if p.gun=="flux" else 0
        p.equip(p.base,p.saved_ammo)
        p.overheat=0
    elif p.charge:
        p.saved_ammo=p.ammo
        p.overheat=300 if p.charge==100 else 0
        p.equip("napalm" if p.overheat else "flux",p.charge)
        p.charge=0
    else:
        return
    p.cool=max(p.cool,12)
    m.cue("prime" if p.overheat else "equip",p.pos)


def ultimate(m,p,pointer):
    from .match import Shot
    if p.agent=="core":
        switch(m,p)
    elif p.charge>=p.required:
        if p.agent=="blade":
            if p.thrown or p.guard:
                return
            p.rank=min(4,p.rank+1)
            p.frenzy=360
            m.note(p,f"회전검 {p.rank}단계")
        else:
            m.shots.append(Shot(p,"sunstrike",aim(p,pointer),V(),(125,125),GOLD,85,72))
        m.ability(p,3)
        p.charge=0


def tick(m,p):
    if p.agent in ENERGY:
        if p.gun in GUNS:
            if p.overheat:
                p.overheat-=1
            if p.suppressed or (p.gun=="napalm" and not p.overheat):
                switch(m,p)
        elif p.charge<100:
            p.charging+=1
            if p.charging>=30:
                p.charge+=1
                p.charging=0
    elif p.agent=="blade":
        if p.suppressed:
            p.guard=0
            return
        if p.guard:
            p.guard-=1
            if not p.guard:
                release(m,p)
        level=4 if p.frenzy else p.rank
        speed=fx.orbit_speed(level,bool(p.frenzy))
        p.angle=(p.angle+speed*(1.8 if p.resonance and not p.frenzy else 1)/60)%360
        if not (p.thrown or p.guard or p.dash):
            for q in m.enemies(p):
                d=q.pos-p.pos
                if d.length()>radius(p)+15 or q.immune or not clear_path(m,p.pos,q.pos):
                    continue
                if p.contacts.get(q.side,0)>0:
                    continue
                # Resolve a crossing once per sword, capped per target.
                inner,outer=orbit_radii(p)
                points=fx.orbit_points(p.pos,p.angle,inner,outer,*fx.rings(level))
                if d.length()<24 or any(pos.distance_squared_to(q.pos)<=26**2 for pos,_,_ in points):
                    p.contacts[q.side]=25 if p.frenzy else 32 if p.resonance else 44
                    m.hurt(q,30 if p.frenzy else 10,p,"진홍의 쾌속회전검" if p.frenzy else "공명하는 궤도")
        for side in p.contacts:
            p.contacts[side]=max(0,p.contacts[side]-1)
        p.frenzy=max(0,p.frenzy-1)
        p.resonance=max(0,p.resonance-1)


def orbit_radii(p):
    maximum=radius(p)
    return (round(maximum/1.5) if p.frenzy or p.rank>=3 else maximum),maximum


def radius(p):
    return 26 if p.guard else 93 if p.frenzy else 78 if p.dash else 54 if p.resonance else 44


def projectile(m,b,enemies):
    from .match import bounds,unit
    p=b.owner
    if b.kind=="sword":
        if p.hp<=0:
            return False
        if b.life>0:
            for _ in range(4):
                dest=b.pos+b.vel/4
                box=bounds(dest,b.size)
                if box.collidelist(m.walls)>=0 or not pg.Rect((0,0),m.world).contains(box):
                    b.life=0
                    break
                b.pos=dest
                for q in enemies:
                    if q.side not in b.struck and box.colliderect(bounds(q.pos)):
                        b.struck.add(q.side)
                        m.hurt(q,20,p,"궤도 사출")
            b.life=max(0,b.life-1)
        elif p.pos.distance_to(b.pos)<=23:
            p.thrown=False
            return False
        else:
            b.pos+=unit(p.pos-b.pos)*23
        return True
    if b.target is not None:
        b.pos+=(b.target-b.pos)/b.life
    b.life-=1
    if b.life:
        return True
    flash=b.kind=="sunflash"
    strike=b.kind=="sunstrike"
    r=145 if flash else 125 if strike else 88
    m.area(p,"sunburst" if strike else "pulse",b.pos,r,22,b.color)
    m.cue("pop" if flash else "boom",b.pos)
    for q in ([p,*enemies] if flash else enemies):
        if q.hp<=0 or q.immune or b.pos.distance_to(q.pos)>r:
            continue
        if not strike and not clear_path(m,b.pos,q.pos):
            continue
        if flash:
            q.blind=max(q.blind,96)
        else:
            m.hurt(q,b.damage,p,"태양빛 궤도 일격" if strike else "열압탄")
    return False


def draw(s,p):
    if p.agent=="blade" and not (p.thrown or p.suppressed):
        level=4 if p.frenzy else p.rank
        fx.orbit(s,p.pos,p.angle,level,bool(p.frenzy),*orbit_radii(p),size=.38 if p.guard else .61)
        if p.resonance:
            pg.draw.circle(s,GOLD,p.pos,radius(p)+3,1)
        if p.guard:
            pg.draw.lines(s,"#ffccdf",False,[p.pos+p.direction.rotate(a)*35 for a in range(-60,61,5)],5)
    elif p.gun in GUNS:
        level=4 if p.overheat else 1
        perp=p.direction.rotate(90)
        recoil=max(0,p.recovery-14)*.7
        grip=p.pos+perp*8+p.direction*(9-recoil)
        tip=fx.vulcan(s,grip,p.direction,perp,level,pg.time.get_ticks(),recoil,p.overheat)
        fx.muzzle(s,tip,level,"machinegun",fx.ORANGE,p.recovery-16)
        if p.overheat:
            pg.draw.arc(s,"#ff7733",pg.Rect(p.pos.x-26,p.pos.y-26,52,52),0,math.tau*p.overheat/300,4)


def draw_impact(s,b,r,life):
    if b.kind=="sunburst":
        for d in fx.solar_rays((72+22-life)*260/60,4):
            fx.beam(s,b.pos,b.pos+d*r,(255,215,50),max(2,life//2))
    fx.explosion(s,b.pos,dict(max_radius=r,timer=life,max_timer=b.life,
                             color=b.color,sub_color=fx.YELLOW,rings=3 if b.kind=="sunburst" else 2))


def draw_shot(s,b):
    if b.kind=="sword":
        direction=b.vel if b.life else b.owner.pos-b.pos
        fx.wave(s,b.pos,direction.normalize() if direction else V(1,0),7,b.owner.rank,(255,45,75))
    elif b.kind=="sunstrike":
        pg.draw.circle(s,"#fd6941",b.pos,125,3)
        pg.draw.circle(s,GOLD,b.pos,max(1,round(125*b.life/72)),2)
        for d in fx.solar_rays((72-b.life)*260/60,4):
            tip=b.pos+d*125
            fx.beam(s,b.pos+d*(90*min(1,b.life/36)),tip,(255,215,50),3)
        if b.life<10:
            fx.beam(s,b.pos-V(0,500),b.pos,(255,215,50),16)
    elif b.kind=="sunflash":
        direction=b.target-b.pos
        fx.laser(s,b.pos,direction.normalize() if direction else V(0,1),6,2,GOLD)
    elif b.weapon in GUNS:
        hot=b.weapon=="napalm"
        fx.tracer(s,b.pos,b.vel.normalize(),6 if hot else 5,4 if hot else 1,
                  (255,130,40) if hot else (195,95,255))
    else:
        pg.draw.circle(s,"#773219",b.pos,10)
        pg.draw.circle(s,b.color,b.pos,8)
        pg.draw.circle(s,"white",b.pos,4)

