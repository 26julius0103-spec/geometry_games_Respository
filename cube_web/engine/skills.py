"""Timers in the simulation run at 60 Hz. Display cooldowns in seconds."""
import pygame as pg

V=pg.Vector2
SKILLS={
 "hawk":(("정찰 화살",15,"넓은 범위 4초 탐지"),("위치 추적 화살",18,"피해 10 · 5초 추적")),
 "aero":(("은신",16,"2초 · 피격 시 해제"),("정보 획득 단검",14,"피해 15 · 4초 노출")),
 "blaze":(("불의 벽",18,"6초 · 초당 15 · 총격으로 틈 생성"),("체력 회복",20,"즉시 HP +20")),
 "aura":(("파괴 불가 벽",20,"10초간 이동과 사격 차단"),("근거리 넉백",12,"밀어내기 · 피해 5")),
 "void":(("피해망상",16,"2.5초간 잔상과 시야 왜곡"),("연막",20,"X 후 좌클릭 · 7초 지속")),
 "gravity":(("초신성 섬광",16,"2초 실명 · 근거리 자신 포함"),("중력 장판",18,"5초 · 45% 감속 · 도약 차단")),
 "death":(("영혼의 장막",15,"3초간 적 시야 축소"),("분신",18,"5초 · HP 40 · 피해 없음")),
 "space":(("순간이동",14,"0.3초 후 중거리 이동"),("연막",20,"X 후 좌클릭 · 7초 지속")),
 "timer":(("시간 정지",22,"1.5초간 이동만 가능"),("시간 연장",0,"제한시간 +10초")),
 "sniper":(("은신",16,"3초간 은신 · 조용한 이동"),("럭키샷",20,"관통 / 표식 / HP +25")),
 "blade":(("궤도 사출",10,"관통 20 · 돌아올 때까지 궤도 비움"),("진홍의 쇄도",12,"돌진 135 · 근접 피해 20")),
 "core":(("열압탄",14,"지정 위치 폭발 · 피해 25"),("열 배출",16,"3초간 이동속도 +25%")),
 "solar":(("태양열 장벽",5,"30% · 5초 화염벽과 작열 지대"),("태양 섬광",4,"25% · 1.6초 실명 · 자신 포함")),
 "warden":(("정찰 드론",18,"지정 위치로 비행 · 6초간 적 위치 공유"),("기동 변신",16,"4초간 이동속도 +50%")),
 "thor":(("번개 섬광",16,"1.8초 실명 · 자신 포함"),("속도 강화",16,"4초 · 이속 +25% · 연사 +20%")),
}
SKILL_ITEMS=("skill_c","skill_x")
SKILL_COST=200
SMOKE_AGENTS=("void","space")


# Maximum purchases per defuse round, in C / X order.
SKILL_LIMITS={
    "hawk":    (3,2),
    "aero":    (2,3),
    "blaze":   (1,2),
    "aura":    (1,3),
    "void":    (1,2),
    "gravity": (2,1),
    "death":   (1,2),
    "space":   (2,2),
    "timer":   (1,1),
    "sniper":  (2,1),
    "thor":    (2,2),
    "warden":  (1,2),
    "blade": (2,2), "core": (2,1), "solar": (0,0),
}


def capacity(agent,index):
    return SKILL_LIMITS[agent][index]


E_CD=dict(hawk=15,aero=6,blaze=15,aura=18,void=14,gravity=13,death=16,space=18,timer=16,sniper=12,thor=10,warden=16,blade=15,core=20,solar=0)


def skill_time(frames):
    return f"{frames/60:.2f}".rstrip("0").rstrip(".")+"초" if frames else "준비"


def skill_status(p):
    if p.agent=="core" and (p.gun!=p.base or p.charge==100):
        return "잠김"
    if p.agent=="solar":
        return "태양열 "+str(p.charge)+"%"
    if p.agent=="blade" and p.guard:
        return "재입력 · 반격"
    if p.agent!="thor":
        return skill_time(p.skill)
    if p.aim is not None:
        return f"조준 중 · 떼면 낙뢰 ({p.thor_uses}/3)"
    if not p.thor_uses:
        return "소진 0/3"
    return f"{skill_time(p.skill)} ({p.thor_uses}/3)"


def aim(p,pointer):
    v=V(pointer) if pointer is not None else p.pos+p.direction.normalize()*180
    return V(max(15,min(p.world[0]-15,v.x)),max(15,min(p.world[1]-15,v.y)))


def cast(m,p,index,pointer):
    from .match import Shot,bounds,unit
    if (p.hp<=0 or p.cooldowns[index] or p.suppressed or p.disabled or p.flight or p.ward or m.freeze):
        return
    name,seconds,_=SKILLS[p.agent][index]
    a=p.agent
    point=aim(p,pointer)
    face=unit(p.direction)
    if a=="blade" and ((index and (p.rooted or p.grounded)) or p.thrown or p.guard):
        return
    if a=="solar":
        cost=(30,25)[index]
        if p.charge<cost:
            m.note(p,"태양열 부족")
            return
        p.charge-=cost
    elif m.mode=="defuse" and not p.stock[index]:
        m.note(p,name+" 소진")
        return
    if index and a in SMOKE_AGENTS:
        p.placing=not p.placing
        return
    if index and a=="timer" and (m.extended or getattr(m,"planted",False)):
        return
    if not index and a in ("aura","blaze"):
        vertical=abs(face.x)>=abs(face.y)
        wall=pg.Rect(0,0,20 if vertical else 156,156 if vertical else 20)
        wall.center=point
        wall.clamp_ip(pg.Rect((0,0),m.world))
        if a=="aura":
            if m.clear or any(wall.colliderect(bounds(q.pos)) for q in m.players if q.hp>0):
                m.note(p,"빈 곳에 설치하세요")
                return
            m.barriers.append([wall,600])
        else:
            m.flames.append([p,wall,360,{}])
    if p.rooted and ((a=="warden" and index==1) or (a=="space" and index==0)):
        return
    if a=="space" and index==0 and p.grounded:
        return
    if m.mode=="defuse" and a!="solar":
        p.stock[index]-=1
    m.ability(p,index)
    p.cooldowns[index]=seconds*60
    m.note(p,name)

    def launch(kind,damage,color):
        shot=Shot(p,kind,p.pos.copy(),face*24,(12,12),color,damage)
        if kind in ("scan","flash"):
            shot.aim_at(pointer)
        m.shots.append(shot)

    def affect(target,attr,duration):
        if not target.immune:
            setattr(target,attr,max(getattr(target,attr),duration))

    if a in ("blade","solar","core"):
        from .arsenal import special
        special(m,p,index,point,face)
        return
    if not index:
        if a=="warden":
            m.shots.append(Shot(p,"drone",p.pos.copy(),V(),(22,16),"#53f3ec",life=360,target=point))
        elif a=="hawk":
            launch("scan",0,"#008fff")
        elif a in ("aero","sniper"):
            p.stealth=120 if a=="aero" else 180
        elif a in ("death","void"):
            for q in m.enemies(p):
                affect(q,"veil" if a=="death" else "panic",180 if a=="death" else 150)
        elif a=="gravity":
            launch("flash",0,"#bf78ff")
        elif a=="space":
            delta=point-p.pos
            p.target=m.destination(p,unit(delta)*min(190,delta.length()),p.cross)
            p.channel=18
        elif a=="timer":
            m.freeze=90
        elif a=="thor":
            m.cue("thunder",point,.62)
            m.area(p,"pulse",point,145,24,"#648aff")
            for q in [p, *m.enemies(p)]:
                if q.pos.distance_to(point)<=145:
                    affect(q,"blind",108)
                    affect(q,"shake",60)
    elif a=="warden":
        p.drive=240
    elif a=="hawk":
        launch("track",10,"#1685cc")
    elif a=="aero":
        launch("knife",15,"#009c99")
    elif a=="blaze":
        p.hp=min(p.max_hp,p.hp+20)
    elif a=="aura":
        m.area(p,"pulse",p.pos,95,18,"#00dda8")
        for q in m.enemies(p):
            if not q.immune and q.pos.distance_to(p.pos)<=95:
                q.force,q.impulse,q.ignore_mid=10,unit(q.pos-p.pos)*11,False
                m.hurt(q,5,p,"넉백")
    elif a=="gravity":
        m.area(p,"gravity",point,115,300,"#8753de")
    elif a=="death":
        m.shots.append(Shot(p,"clone",p.pos.copy(),face*3,(30,30),"#691689",0,300,40))
    elif a=="timer":
        m.time+=600
        m.extended=True
    elif a=="sniper":
        p.lucky=m.rng.choice(("pierce","mark","heal"))
        if p.lucky=="heal":
            p.hp=min(p.max_hp,p.hp+25)
        m.note(p,{"pierce":"다음 탄환 관통","mark":"다음 탄환 표식","heal":"HP +25"}[p.lucky])
    elif a=="thor":
        p.sprint=240

