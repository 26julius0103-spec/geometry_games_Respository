"""September 4 restoration. Distances in pixels, timers in 60 Hz ticks."""

MAPS = {
    'bind': {'id': 'bind', 'name': '바인드 (기본형)', 'description': '표준적인 엄폐물 전장', 'walls': [{'x': 150, 'y': 80, 'w': 30, 'h': 100}, {'x': 150, 'y': 220, 'w': 30, 'h': 100}, {'x': 620, 'y': 80, 'w': 30, 'h': 100}, {'x': 620, 'y': 220, 'w': 30, 'h': 100}, {'x': 350, 'y': 120, 'w': 100, 'h': 30}, {'x': 350, 'y': 250, 'w': 100, 'h': 30}]},
    'maze': {'id': 'maze', 'name': '미로 (벽 많은 맵)', 'description': '엄폐물이 대폭 추가된 극강의 인파이팅 전장', 'walls': [{'x': 120, 'y': 40, 'w': 30, 'h': 120}, {'x': 120, 'y': 240, 'w': 30, 'h': 120}, {'x': 650, 'y': 40, 'w': 30, 'h': 120}, {'x': 650, 'y': 240, 'w': 30, 'h': 120}, {'x': 240, 'y': 120, 'w': 100, 'h': 30}, {'x': 460, 'y': 250, 'w': 100, 'h': 30}, {'x': 385, 'y': 40, 'w': 30, 'h': 100}, {'x': 385, 'y': 260, 'w': 30, 'h': 100}, {'x': 240, 'y': 280, 'w': 30, 'h': 60}, {'x': 530, 'y': 60, 'w': 30, 'h': 60}, {'x': 60, 'y': 120, 'w': 25, 'h': 25}, {'x': 60, 'y': 250, 'w': 25, 'h': 25}, {'x': 715, 'y': 120, 'w': 25, 'h': 25}, {'x': 715, 'y': 250, 'w': 25, 'h': 25}, {'x': 280, 'y': 40, 'w': 40, 'h': 20}, {'x': 480, 'y': 340, 'w': 40, 'h': 20}, {'x': 385, 'y': 185, 'w': 30, 'h': 30}]},
    'electro': {'id': 'electro', 'name': '일렉트로 (위험 강화)', 'description': '조금만 스쳐도 감전사! 위험 장벽 대폭 추가', 'walls': [{'x': 180, 'y': 40, 'w': 30, 'h': 140, 'isDangerous': True}, {'x': 180, 'y': 220, 'w': 30, 'h': 140, 'isDangerous': True}, {'x': 590, 'y': 40, 'w': 30, 'h': 140, 'isDangerous': True}, {'x': 590, 'y': 220, 'w': 30, 'h': 140, 'isDangerous': True}, {'x': 330, 'y': 110, 'w': 140, 'h': 30, 'isDangerous': True}, {'x': 330, 'y': 260, 'w': 140, 'h': 30, 'isDangerous': True}, {'x': 385, 'y': 170, 'w': 30, 'h': 60, 'isDangerous': True}, {'x': 60, 'y': 170, 'w': 50, 'h': 60, 'isDangerous': True}, {'x': 690, 'y': 170, 'w': 50, 'h': 60, 'isDangerous': True}]},
}

AGENTS = {
    'hawk': {'id': 'hawk', 'name': '호크', 'color': '#00ffff', 'type': 'recon', 'radius': 150, 'life': 60, 'ultCooldownRounds': 2},
    'aero': {'id': 'aero', 'name': '에어로', 'color': '#ffffff', 'type': 'dash', 'ultCooldownRounds': 3},
    'blaze': {'id': 'blaze', 'name': '블레이즈', 'color': '#ff4500', 'type': 'fire', 'radius': 120, 'life': 300, 'ultCooldownRounds': 3},
    'aura': {'id': 'aura', 'name': '오라', 'color': '#00ffcc', 'type': 'ward', 'radius': 90, 'life': 120, 'ultCooldownRounds': 3},
    'void': {'id': 'void', 'name': '보이드', 'color': '#3a0066', 'type': 'teleport', 'ultCooldownRounds': 4},
    'gravity': {'id': 'gravity', 'name': '그라비티', 'color': '#bc8cf2', 'type': 'pull', 'radius': 130, 'life': 200, 'ultCooldownRounds': 2},
    'death': {'id': 'death', 'name': '데스', 'color': '#800080', 'type': 'scythe', 'ultCooldownRounds': 4},
    'space': {'id': 'space', 'name': '스페이스', 'color': '#00ff99', 'type': 'space', 'ultCooldownRounds': 3},
    'timer': {'id': 'timer', 'name': '타임', 'color': '#ffd700', 'type': 'timer', 'ultCooldownRounds': 3},
    'sniper': {'id': 'sniper', 'name': '스나이퍼', 'color': '#3a3a3a', 'type': 'sniper', 'ultCooldownRounds': 4},
    'thor': {'id': 'thor', 'name': '토르', 'color': '#4d7fff', 'type': 'thor', 'ultCooldownRounds': 3},
    'warden': {'id': 'warden', 'name': '워든', 'color': '#ffb33a', 'type': 'emp', 'ultCooldownRounds': 4},
    'blade': dict(id='blade',name='블레이드',color='#ff3964',type='blade',ultCooldownRounds=3),
    'core': dict(id='core',name='코어',color='#ff873b',type='core',ultCooldownRounds=100),
    'solar': dict(id='solar',name='솔라',color='#ffe96e',type='solar',ultCooldownRounds=100),
}

WEAPONS = {
    'classic': {'id': 'classic', 'name': 'Glock-18', 'cost': 0, 'speed': 36, 'cooldown': 20, 'width': 8, 'height': 8, 'color': '#aaaaaa', 'damage': 26, 'isHeavy': False, 'maxAmmo': 12, 'reloadTime': 70},
    'ghost': {'id': 'ghost', 'name': 'USP-S', 'cost': 500, 'speed': 31, 'cooldown': 15, 'width': 10, 'height': 10, 'color': '#666666', 'damage': 30, 'isHeavy': False, 'maxAmmo': 12, 'reloadTime': 70},
    'marshal': {'id': 'marshal', 'name': 'Scout M700', 'cost': 950, 'speed': 46, 'cooldown': 45, 'width': 20, 'height': 12, 'color': '#a52a2a', 'damage': 50, 'isHeavy': True, 'maxAmmo': 5, 'reloadTime': 120},
    'stinger': {'id': 'stinger', 'name': 'MP5-SD', 'cost': 1100, 'speed': 29, 'cooldown': 5, 'width': 10, 'height': 10, 'color': '#ff9900', 'damage': 18, 'isHeavy': False, 'maxAmmo': 20, 'reloadTime': 80},
    'ares': {'id': 'ares', 'name': 'M249 LMG', 'cost': 1600, 'speed': 29, 'cooldown': 7, 'width': 14, 'height': 12, 'color': '#556b2f', 'damage': 22, 'isHeavy': True, 'maxAmmo': 50, 'reloadTime': 180},
    'spectre': {'id': 'spectre', 'name': 'MP7 SMG', 'cost': 1600, 'speed': 29, 'cooldown': 8, 'width': 12, 'height': 10, 'color': '#00ccff', 'damage': 22, 'isHeavy': False, 'maxAmmo': 30, 'reloadTime': 90},
    'outlaw': {'id': 'outlaw', 'name': 'DB Shotgun', 'cost': 2400, 'speed': 50, 'cooldown': 35, 'width': 22, 'height': 12, 'color': '#cc00ff', 'damage': 70, 'isHeavy': True, 'maxAmmo': 2, 'reloadTime': 60},
    'vandal': {'id': 'vandal', 'name': 'AK-47', 'cost': 2900, 'speed': 32, 'cooldown': 12, 'width': 15, 'height': 12, 'color': '#ffcc00', 'damage': 40, 'isHeavy': True, 'maxAmmo': 30, 'reloadTime': 110},
    'phantom': {'id': 'phantom', 'name': 'M4A1-S', 'cost': 2900, 'speed': 43, 'cooldown': 10, 'width': 15, 'height': 12, 'color': '#4d4dff', 'damage': 35, 'isHeavy': False, 'maxAmmo': 30, 'reloadTime': 100},
    'odin': {'id': 'odin', 'name': 'Negev LMG', 'cost': 3200, 'speed': 31, 'cooldown': 4, 'width': 18, 'height': 14, 'color': '#d4af37', 'damage': 26, 'isHeavy': True, 'maxAmmo': 100, 'reloadTime': 220},
    'operator': {'id': 'operator', 'name': '링스 AMR', 'cost': 4700, 'speed': 64, 'cooldown': 60, 'width': 30, 'height': 14, 'color': '#111111', 'damage': 150, 'isHeavy': True, 'maxAmmo': 5, 'reloadTime': 160},
    'deagle': {'id': 'deagle', 'name': 'Desert Eagle', 'speed': 44, 'cooldown': 25, 'width': 10, 'height': 10, 'color': '#c0c0c0', 'damage': 38, 'isHeavy': False, 'maxAmmo': 7, 'reloadTime': 999999, 'bulletType': 'deagle'},
    'awp': {'id': 'awp', 'name': 'AWP', 'speed': 58, 'cooldown': 70, 'width': 16, 'height': 16, 'color': '#1a1a1a', 'damage': 110, 'isHeavy': True, 'maxAmmo': 5, 'reloadTime': 999999, 'bulletType': 'awp'},
}

WEAPONS["flux"]=dict(WEAPONS["ares"],id="flux",name="에너지 발칸",damage=14,cooldown=5,maxAmmo=100,color="#ff9541")
WEAPONS["napalm"]=dict(WEAPONS["flux"],id="napalm",name="네이팜 과열",damage=16,cooldown=3,color="#ff522b")
for key in ("flux","napalm"):
    del WEAPONS[key]["cost"]

ARMORS = {
    'light': {'id': 'light', 'name': '경형 방어구 (+25)', 'cost': 400, 'amount': 25},
    'heavy': {'id': 'heavy', 'name': '중형 방어구 (+50)', 'cost': 1000, 'amount': 50},
}
