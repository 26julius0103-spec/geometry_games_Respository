"""Shared survival weapon geometry and rendering. No game state or RNG."""
import pygame
import math

WHITE = (235, 240, 250)
YELLOW = (255, 220, 90)
ORANGE = (255, 140, 40)


def vulcan(screen, base_h, fwd, perp, w_lvl, ticks, recoil, active):
    l_len = 24 + w_lvl * 2
    drum_pos = base_h - fwd * 3
    pygame.draw.circle(screen, (50, 55, 65), (int(drum_pos.x), int(drum_pos.y)), 7)
    pygame.draw.circle(screen, (180, 120, 40), (int(drum_pos.x), int(drum_pos.y)), 4)
    rot = ticks * 0.03 if (recoil > 0.5 or active) else 0.0
    for i in range(3):
        bar_ang = rot + i * (math.pi * 2 / 3)
        bar_off = perp * (math.cos(bar_ang) * 4)
        b_s = base_h + bar_off
        b_e = b_s + fwd * l_len
        pygame.draw.line(screen, (90, 95, 105), b_s, b_e, 3)
        pygame.draw.line(screen, (200, 205, 220), b_s, b_e, 1)
    muzzle_pos = base_h + fwd * (l_len + 3)
    return muzzle_pos


def solar_gun(screen, base_h, fwd, w_lvl, tier_col):
    l_len = 26 + w_lvl * 2
    m_s = base_h + fwd * 2
    m_e = base_h + fwd * l_len
    pygame.draw.line(screen, (55, 60, 75), m_s, m_e, 7)
    pygame.draw.line(screen, tier_col, m_s + fwd * 4, m_e - fwd * 2, 3)
    pygame.draw.line(screen, WHITE, m_s + fwd * 6, m_e - fwd * 4, 1)
    pygame.draw.circle(screen, (255, 230, 90), (int(m_s.x), int(m_s.y)), 5)
    muzzle_pos = m_e
    return muzzle_pos


def muzzle(screen, muzzle_pos, w_lvl, wid, tier_col, flash):
    if w_lvl >= 4 and muzzle_pos:
        pygame.draw.circle(screen, tier_col, (int(muzzle_pos.x), int(muzzle_pos.y)), 4, 1)

    if flash > 0 and muzzle_pos:
        mx, my = int(muzzle_pos.x), int(muzzle_pos.y)
        flash_size = 8 + (w_lvl * 2) + (6 if wid in ("shotgun", "rocket") else 0)
        flash_col = (255, 240, 160) if wid != "banana" else (255, 255, 100)
        pygame.draw.line(screen, flash_col, (mx - flash_size, my), (mx + flash_size, my), 3)
        pygame.draw.line(screen, flash_col, (mx, my - flash_size), (mx, my + flash_size), 3)
        pygame.draw.circle(screen, WHITE, (mx, my), max(3, flash_size // 2))
        if wid in ("shotgun", "rocket"):
            pygame.draw.circle(screen, ORANGE, (mx, my), flash_size + 3, 2)


def beam(screen, s_pos, e_pos, b_col, bw):
    # 외곽 네온 글로우
    pygame.draw.line(screen, b_col, s_pos, e_pos, bw + 6)
    # 중간 고출력 빔
    pygame.draw.line(screen, (min(255, b_col[0] + 50), min(255, b_col[1] + 50), min(255, b_col[2] + 50)), s_pos, e_pos, bw)
    # 중심 백색 코어
    pygame.draw.line(screen, WHITE, s_pos, e_pos, max(1, bw // 2))


def explosion(screen, pos, exp):
    px, py = int(pos.x), int(pos.y)
    progress = 1.0 - (exp["timer"] / exp["max_timer"])
    cur_r = max(2, int(exp["max_radius"] * progress))
    alpha_ratio = max(0.1, 1.0 - progress)
    col = exp.get("color", ORANGE)
    sub_col = exp.get("sub_color", YELLOW)
    rings = exp.get("rings", 2)

    pygame.draw.circle(screen, col, (px, py), cur_r, width=max(2, int(8 * alpha_ratio)))
    if rings >= 2:
        pygame.draw.circle(screen, sub_col, (px, py), max(1, int(cur_r * 0.7)), width=3)
    if rings >= 3:
        pygame.draw.circle(screen, WHITE, (px, py), max(1, int(cur_r * 0.4)), width=2)
        flare_len = int(cur_r * 1.25)
        pygame.draw.line(screen, WHITE, (px - flare_len, py), (px + flare_len, py), 2)
        pygame.draw.line(screen, WHITE, (px, py - flare_len), (px, py + flare_len), 2)


def laser(screen, b_pos, dir_v, b_rad, b_lvl, b_color):
    bx, by = int(b_pos.x), int(b_pos.y)
    # [태양열 레이저] 고출력 플라즈마 빔 (외곽 네온 글로우 + 중간 컬러 + 백색 코어)
    tail_len = 26 + b_lvl * 14
    tail = b_pos - dir_v * tail_len
    # 외곽 글로우
    pygame.draw.line(screen, b_color, tail, b_pos, int(b_rad * (1.8 + b_lvl * 0.25)))
    # 중간 빔
    pygame.draw.line(screen, ORANGE if b_lvl >= 3 else b_color, tail, b_pos, int(b_rad * 1.2))
    # 중심 코어
    pygame.draw.line(screen, WHITE, tail, b_pos, max(2, int(b_rad * 0.6)))
    # 탄두 플라즈마 구체
    pygame.draw.circle(screen, b_color, (bx, by), b_rad + 2)
    pygame.draw.circle(screen, WHITE, (bx, by), max(2, b_rad - 1))


def wave(screen, b_pos, dir_v, b_rad, b_lvl, b_color):
    perp_v = pygame.Vector2(-dir_v.y, dir_v.x)
    # [성검 초승달 참격파] 날카로운 광속 검기 파동
    arc_w = 14 + b_lvl * 5
    p1 = b_pos + dir_v * (b_rad + 6)
    p2 = b_pos - dir_v * 7 + perp_v * arc_w
    p3 = b_pos - dir_v * 2
    p4 = b_pos - dir_v * 7 - perp_v * arc_w
    # 외곽 글로우
    pygame.draw.polygon(screen, b_color, [p1, p2, p3, p4])
    pygame.draw.polygon(screen, WHITE, [p1, p2, p3, p4], 2)
    # 검기 중심 발광 십자
    pygame.draw.line(screen, WHITE, b_pos - dir_v * 3, b_pos + dir_v * (b_rad + 3), 2)


def tracer(screen, b_pos, dir_v, b_rad, b_lvl, b_color):
    bx, by = int(b_pos.x), int(b_pos.y)
    # [기본 탄환 / 산탄 / 머신건] 선명한 탄도 꼬리 + 네온 글로우 + 백색 코어
    tail_len = 10 + b_lvl * 4
    tail = b_pos - dir_v * tail_len
    pygame.draw.line(screen, b_color, tail, b_pos, max(3, b_rad))
    pygame.draw.line(screen, WHITE, tail + dir_v * 4, b_pos, max(1, b_rad - 2))
    pygame.draw.circle(screen, b_color, (bx, by), b_rad)
    pygame.draw.circle(screen, WHITE, (bx, by), max(1, b_rad - 2))
    if b_lvl >= 4:
        pygame.draw.circle(screen, YELLOW, (bx, by), b_rad + 3, 1)


def orbit_speed(w_lvl, is_q):
    base_speed = 230 + w_lvl * 35
    rot_speed = base_speed * (2.8 if is_q else 1.0)
    return rot_speed


def rings(w_lvl):
    inner_cnt = {1: 3, 2: 5, 3: 4, 4: 5}.get(w_lvl, 3)
    outer_cnt = {1: 0, 2: 0, 3: 3, 4: 5}.get(w_lvl, 0)
    return inner_cnt, outer_cnt


def solar_rays(angle, w_lvl):
    beam_count = 4 + (2 if w_lvl >= 4 else 0)
    for i in range(beam_count):
        ang = math.radians(angle + (360 / beam_count) * i)
        yield pygame.Vector2(math.cos(ang), math.sin(ang))


def orbit_points(pos, angle, inner_r, outer_r, inner_cnt, outer_cnt):
    for i in range(inner_cnt):
        ang = math.radians(angle + (360 / inner_cnt) * i)
        yield pos + pygame.Vector2(math.cos(ang), math.sin(ang)) * inner_r, ang, False
    for i in range(outer_cnt):
        ang = math.radians(-angle * 1.25 + (360 / outer_cnt) * i)
        yield pos + pygame.Vector2(math.cos(ang), math.sin(ang)) * outer_r, ang, True


def orbit(screen, p_pos, angle, w_lvl, is_q, inner_r, outer_r, size=1.0):
    px, py = int(p_pos.x), int(p_pos.y)
    inner_cnt, outer_cnt = rings(w_lvl)
    # 공전 궤도 링: 눈이 편안한 은은한 붉은색 궤도선
    ring_col = (200, 45, 75) if is_q else (130, 40, 65)
    pygame.draw.circle(screen, ring_col, (px, py), inner_r, 1)
    if outer_cnt > 0:
        pygame.draw.circle(screen, (160, 35, 60) if is_q else (100, 30, 50), (px, py), outer_r, 1)

    # 칼날 그리기 헬퍼: 순수하고 선명한 진홍/붉은색 성검 (눈부신 노란색/하얀색 배제)
    def _draw_blade(b_pos, ang_rad, scale=1.0, blade_col=(255, 55, 90), core_col=(255, 140, 165)):
        bx, by = int(b_pos.x), int(b_pos.y)
        r = int(10 * scale)

        # 은은한 붉은색 글로우 테두리
        pygame.draw.circle(screen, blade_col, (bx, by), r + 2, 1)
        pygame.draw.circle(screen, blade_col, (bx, by), r)

        # 검신 폴리곤 (날카로운 검 형태, 안정적인 붉은색 톤)
        tangent = pygame.Vector2(-math.sin(ang_rad), math.cos(ang_rad)) * int(22 * scale)
        normal = pygame.Vector2(math.cos(ang_rad), math.sin(ang_rad)) * int(6 * scale)
        pts = [b_pos + tangent, b_pos + normal, b_pos - tangent, b_pos - normal]
        pygame.draw.polygon(screen, core_col, pts)
        pygame.draw.polygon(screen, blade_col, pts, 1)

    scale = (1.0 + (w_lvl - 1) * 0.12) * (1.15 if is_q else 1.0)
    scale *= size
    for b_pos, ang, outer in orbit_points(p_pos, angle, inner_r, outer_r, inner_cnt, outer_cnt):
        if outer:
            _draw_blade(b_pos, ang, scale * 1.05, blade_col=(235, 30, 65), core_col=(245, 110, 135) if is_q else (240, 140, 165))
        else:
            _draw_blade(b_pos, ang, scale, blade_col=(255, 45, 75), core_col=(255, 130, 155) if is_q else (255, 160, 185))
