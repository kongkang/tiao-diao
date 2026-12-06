#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
音乐转调 v0.6.1 新版更新演示视频构建器
- 轻国风宣纸 + 朱砂印章视觉体系（与 miniprogram/app.wxss 一致）
- Fish Audio 克隆音色 KQB（s3-pro + 情绪标签 + 真实情感参数）
- 1080x1920 30fps 竖屏安全区排版（底部留白避开平台互动栏）

用法:
  ../tutorial/.venv/bin/python build.py --compose-only   # 只生成静帧 build/still_XX.png
  ../tutorial/.venv/bin/python build.py                  # 全量构建 out/音乐转调-新版更新演示.mp4
"""
import http.client
import json
import math
import os
import socket
import subprocess
import sys
import time
import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.abspath(os.path.join(BASE, ".."))
BUILD = os.path.join(BASE, "build")
OUT = os.path.join(BASE, "out")
os.makedirs(BUILD, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

CFG = json.load(open(os.path.join(BASE, "scenes.json"), encoding="utf-8"))
SHOTS = os.path.join(BASE, CFG["shots_dir"])


def _load_env():
    env = {}
    for candidate in (os.path.join(BASE, ".env"), os.path.join(TOOLS_DIR, "tutorial", ".env")):
        if os.path.exists(candidate):
            with open(candidate, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        env.setdefault(k.strip(), v.strip().strip("\"'"))
    return env


ENV = _load_env()
FISH_KEY = os.environ.get("FISH_AUDIO_API_KEY", "") or ENV.get("FISH_AUDIO_API_KEY", "")
FISH_REF = os.environ.get("FISH_AUDIO_REFERENCE_ID", "") or ENV.get("FISH_AUDIO_REFERENCE_ID", "")
FISH_MODEL = "s3-pro"
FISH_SPEED = 0.96

PRON_FIXUPS = [
    ("音乐转调", "音乐转<|phoneme_start|>diao4<|phoneme_end|>"),
    ("升降调", "升降<|phoneme_start|>diao4<|phoneme_end|>"),
    ("原调", "原<|phoneme_start|>diao4<|phoneme_end|>"),
    ("调到", "<|phoneme_start|>tiao2<|phoneme_end|>到"),
    ("调整", "<|phoneme_start|>tiao2<|phoneme_end|>整"),
]

# ---------- 画布与轻国风色板 ----------
CW, CH = 2160, 3840
OW, OH = 1080, 1920
FPS = 30

PAPER_BG = (245, 239, 226)     # #F5EFE2 宣纸底
PAPER_DEEP = (234, 224, 203)   # #EAE0CB 深宣纸
CARD_BG = (255, 253, 248)      # #FFFDF8 暖白卡
CARD_BORDER = (223, 209, 180)  # #DFD1B4 暖金边
CINNABAR = (200, 69, 44)       # #C8452C 朱砂红
CINNABAR_DK = (165, 50, 28)    # #A5321C 深朱砂
CINNABAR_LT = (252, 236, 232)  # 浅朱砂底
BAMBOO = (36, 107, 75)         # #246B4B 竹青绿
GOLD = (184, 116, 30)          # #B8741E 鎏金赭
INK = (43, 38, 32)             # #2B2620 墨色
SUB_INK = (112, 99, 82)        # 暖灰墨
GRAY_PILL = (142, 134, 122)

# 单手机画框（canvas 坐标；底部 y=2568，为字幕卡留足空间）
PHONE_W = 1160
BORDER = 22
PHONE_X = (CW - PHONE_W) // 2   # 500
PHONE_Y = 110
SHOT_W, SHOT_H = 734, 1588      # 367x794 的 2 倍
INNER_W = PHONE_W - BORDER * 2  # 1116
S367 = INNER_W / 367.0
S734 = INNER_W / float(SHOT_W)
INNER_H = round(794 * S367)     # 2414
PHONE_H = INNER_H + BORDER * 2  # 2458 -> bottom = 2568

F_BOLD = "/System/Library/Fonts/STHeiti Medium.ttc"
F_LIGHT = "/System/Library/Fonts/STHeiti Light.ttc"


def font(size, bold=True):
    path = F_BOLD if bold else F_LIGHT
    for idx in (0, 1):
        try:
            return ImageFont.truetype(path, size, index=idx)
        except Exception:
            continue
    return ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", size, index=0)


def fit_font(d, text, max_w, start_size, bold=True, min_size=48):
    sz = start_size
    while sz >= min_size:
        f = font(sz, bold=bold)
        if d.textlength(text, font=f) <= max_w:
            return f
        sz -= 4
    return font(min_size, bold=bold)


def tcenter(d, cx, cy, s, f, fill):
    d.text((cx, cy), s, font=f, fill=fill, anchor="mm")


def rrect(d, box, r, **kw):
    d.rounded_rectangle(box, radius=r, **kw)


def draw_paper_base(with_frame=True, top_tint=None, tint_height=1200):
    c = Image.new("RGB", (CW, CH), PAPER_BG)
    d = ImageDraw.Draw(c)
    for y in range(CH):
        t = y / float(CH)
        base_col = [int(PAPER_BG[i] + (PAPER_DEEP[i] - PAPER_BG[i]) * (t * 0.75)) for i in range(3)]
        if top_tint and y < tint_height:
            a = (1.0 - y / float(tint_height)) ** 1.65
            base_col = [int(base_col[i] + (top_tint[i] - base_col[i]) * 0.85 * a) for i in range(3)]
        d.line([(0, y), (CW, y)], fill=tuple(base_col))
    if with_frame:
        rrect(d, [56, 56, CW - 56, CH - 56], 48, outline=(218, 202, 170), width=4)
        rrect(d, [78, 78, CW - 78, CH - 78], 36, outline=(230, 217, 190), width=2)
    return c


def draw_seal(canvas, cx, cy, size=240, char="调", bg=CINNABAR, angle=4):
    pad = 40
    box_s = size + pad * 2
    tile = Image.new("RGBA", (box_s, box_s), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    x0, y0, x1, y1 = pad, pad, pad + size, pad + size
    # 柔和投影
    sh = Image.new("RGBA", (box_s, box_s), (0, 0, 0, 0))
    rrect(ImageDraw.Draw(sh), [x0, y0 + 12, x1, y1 + 12], int(size * 0.2), fill=(110, 30, 15, 70))
    sh = sh.filter(ImageFilter.GaussianBlur(14))
    tile = Image.alpha_composite(tile, sh)
    td = ImageDraw.Draw(tile)
    rrect(td, [x0, y0, x1, y1], int(size * 0.2), fill=bg + (255,))
    inset = int(size * 0.09)
    rrect(td, [x0 + inset, y0 + inset, x1 - inset, y1 - inset], int(size * 0.14),
          outline=(255, 240, 224, 170), width=4)
    tcenter(td, box_s / 2, box_s / 2 - 4, char, font(int(size * 0.54)), (255, 248, 238, 255))
    if angle:
        tile = tile.rotate(angle, resample=Image.BICUBIC, expand=False)
    rgba = canvas.convert("RGBA")
    rgba.paste(tile, (int(cx - box_s // 2), int(cy - box_s // 2)), tile)
    return rgba.convert("RGB")


def load_shot(rel_or_name):
    p = os.path.join(BASE, rel_or_name) if "/" in rel_or_name else os.path.join(SHOTS, rel_or_name)
    return Image.open(p).convert("RGB").resize((SHOT_W, SHOT_H), Image.LANCZOS)


def hl_box_734(scene):
    x0, y0, x1, y1 = [v * 2 for v in scene["hl"]]
    pad = 14
    return [x0 - pad, y0 - pad, x1 + pad, y1 + pad]


def paste_phone(canvas, shot, px, py, pw, border=20, frame_col=(42, 36, 32), radius=82, dim_alpha=0):
    iw = pw - border * 2
    ih = round(iw * 794.0 / 367.0)
    ph = ih + border * 2
    # 柔和阴影
    sh = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    rrect(ImageDraw.Draw(sh), [px + 8, py + 20, px + pw + 8, py + ph + 20], radius, fill=(65, 48, 26, 55))
    sh = sh.filter(ImageFilter.GaussianBlur(24))
    rgba = Image.alpha_composite(canvas.convert("RGBA"), sh)
    d = ImageDraw.Draw(rgba)
    rrect(d, [px, py, px + pw, py + ph], radius, fill=frame_col + (255,))
    simg = shot.resize((iw, ih), Image.LANCZOS)
    if dim_alpha > 0:
        simg = ImageEnhance.Color(simg).enhance(0.65)
        srgba = Image.alpha_composite(simg.convert("RGBA"), Image.new("RGBA", (iw, ih), (245, 239, 226, dim_alpha)))
        simg = srgba.convert("RGB")
    # 屏幕圆角裁剪
    mask = Image.new("L", (iw, ih), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, iw, ih], radius=max(24, radius - border), fill=255)
    rgba.paste(simg, (px + border, py + border), mask)
    return rgba.convert("RGB"), (px, py, pw, ph)


def compose_phone_bg(scene):
    shot = load_shot(scene["img"])
    c = draw_paper_base(with_frame=True)
    rgba = c.convert("RGBA")
    # 手机阴影与边框
    sh = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    rrect(ImageDraw.Draw(sh), [PHONE_X + 10, PHONE_Y + 22, PHONE_X + PHONE_W + 10, PHONE_Y + PHONE_H + 22],
          88, fill=(72, 52, 28, 60))
    sh = sh.filter(ImageFilter.GaussianBlur(26))
    rgba = Image.alpha_composite(rgba, sh)
    d = ImageDraw.Draw(rgba)
    rrect(d, [PHONE_X, PHONE_Y, PHONE_X + PHONE_W, PHONE_Y + PHONE_H], 88, fill=(44, 36, 30, 255))

    ix, iy = PHONE_X + BORDER, PHONE_Y + BORDER
    srgba = shot.convert("RGBA")
    if scene.get("hl"):
        x0, y0, x1, y1 = hl_box_734(scene)
        fx = lambda v: ix + v * S734
        fy = lambda v: iy + v * S734
        hole = [fx(x0), fy(y0), fx(x1), fy(y1)]
        # 高亮外轻度压暗
        dim = Image.new("RGBA", srgba.size, (32, 24, 18, 62))
        dimmed = Image.alpha_composite(srgba, dim)
        mask = Image.new("L", srgba.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([x0, y0, x1, y1], radius=34, fill=255)
        srgba = Image.composite(srgba, dimmed, mask)
        srgba = srgba.resize((INNER_W, INNER_H), Image.LANCZOS)
        # 屏幕圆角裁剪
        smask = Image.new("L", (INNER_W, INNER_H), 0)
        ImageDraw.Draw(smask).rounded_rectangle([0, 0, INNER_W, INNER_H], radius=66, fill=255)
        rgba.paste(srgba.convert("RGB"), (ix, iy), smask)

        # 朱砂光圈（外发光 + 实线）
        glow = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
        rrect(ImageDraw.Draw(glow), hole, 46, outline=CINNABAR + (255,), width=28)
        glow = glow.filter(ImageFilter.GaussianBlur(15))
        rgba = Image.alpha_composite(rgba, glow)
        d = ImageDraw.Draw(rgba)
        rrect(d, hole, 46, outline=CINNABAR + (255,), width=12)

        tag = scene.get("hl_tag")
        if tag:
            tf = font(56)
            tw = d.textlength(tag, font=tf)
            if scene.get("hl_align") == "right":
                tx = min(hole[2] - tw / 2 - 48, CW - 260)
                ty = hole[1] - int(scene.get("hl_tag_dy", 58))
            else:
                tx = min(max((hole[0] + hole[2]) / 2, 340), CW - 340)
                ty = hole[1] - 88
            if ty < PHONE_Y + 130:
                ty = hole[3] + 88
            rrect(d, [tx - tw / 2 - 40, ty - 44, tx + tw / 2 + 40, ty + 44], 44,
                  fill=CINNABAR + (255,), outline=(255, 245, 232, 255), width=4)
            tcenter(d, tx, ty, tag, tf, (255, 255, 255, 255))
    else:
        srgba = srgba.resize((INNER_W, INNER_H), Image.LANCZOS)
        smask = Image.new("L", (INNER_W, INNER_H), 0)
        ImageDraw.Draw(smask).rounded_rectangle([0, 0, INNER_W, INNER_H], radius=66, fill=255)
        rgba.paste(srgba.convert("RGB"), (ix, iy), smask)
    return rgba.convert("RGB")


def compose_compare_bg(scene):
    c = draw_paper_base(with_frame=True, top_tint=(228, 210, 180), tint_height=900)
    old_shot = load_shot(scene["old_img"])
    new_shot = load_shot(scene["new_img"])

    # 左侧：旧版（略小 + 轻度退灰）
    old_pw = 820
    old_x, old_y = 120, 420
    c, old_rect = paste_phone(c, old_shot, old_x, old_y, old_pw, border=16,
                              frame_col=(115, 108, 100), radius=64, dim_alpha=55)

    # 右侧：新版轻国风（更大突出 + 朱砂暖光边框）
    new_pw = 920
    new_x, new_y = CW - 120 - new_pw, 310
    glow = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    new_ih = round((new_pw - 36) * 794.0 / 367.0)
    new_ph = new_ih + 36
    rrect(ImageDraw.Draw(glow), [new_x - 10, new_y - 10, new_x + new_pw + 10, new_y + new_ph + 10],
          80, outline=CINNABAR + (220,), width=24)
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    c = Image.alpha_composite(c.convert("RGBA"), glow).convert("RGB")
    c, new_rect = paste_phone(c, new_shot, new_x, new_y, new_pw, border=18,
                              frame_col=(62, 34, 24), radius=72, dim_alpha=0)

    d = ImageDraw.Draw(c)
    # 顶部对比标签
    f_lbl = font(60)
    old_cx = old_x + old_pw / 2
    old_tag = "旧版界面"
    tw1 = d.textlength(old_tag, font=f_lbl)
    rrect(d, [old_cx - tw1 / 2 - 44, old_y - 140, old_cx + tw1 / 2 + 44, old_y - 36], 52, fill=GRAY_PILL)
    tcenter(d, old_cx, old_y - 88, old_tag, f_lbl, (255, 255, 255))

    new_cx = new_x + new_pw / 2
    new_tag = "全新轻国风"
    tw2 = d.textlength(new_tag, font=font(64))
    rrect(d, [new_cx - tw2 / 2 - 52, new_y - 150, new_cx + tw2 / 2 + 52, new_y - 38], 56, fill=CINNABAR)
    tcenter(d, new_cx, new_y - 94, new_tag, font(64), (255, 255, 255))

    # 中间转换箭头徽章
    mx = (old_x + old_pw + new_x) / 2
    my = 1320
    rrect(d, [mx - 74, my - 74, mx + 74, my + 74], 74, fill=CINNABAR, outline=CARD_BG, width=6)
    tcenter(d, mx, my - 4, "→", font(84), (255, 255, 255))
    return c


def compose_intro_bg(scene):
    c = draw_paper_base(with_frame=True, top_tint=CINNABAR, tint_height=1850)
    d = ImageDraw.Draw(c)

    # 顶部标签
    chip = scene["chip"]
    f_chip = font(68)
    cw = d.textlength(chip, font=f_chip)
    rrect(d, [CW / 2 - cw / 2 - 64, 410, CW / 2 + cw / 2 + 64, 542], 66,
          fill=CARD_BG, outline=(255, 224, 200), width=4)
    tcenter(d, CW / 2, 476, chip, f_chip, CINNABAR)

    # 朱砂方印
    c = draw_seal(c, CW // 2, 860, size=310, char="调", bg=CINNABAR, angle=5)
    d = ImageDraw.Draw(c)

    # 主副标题
    tcenter(d, CW / 2, 1340, scene["title"], fit_font(d, scene["title"], CW - 240, 178), INK)
    tcenter(d, CW / 2, 1580, scene["sub"], fit_font(d, scene["sub"], CW - 260, 88, bold=False), CINNABAR_DK)

    # 三大升级国风卡
    badges = scene["badges"]
    card_x0, card_x1 = 220, CW - 220
    y_start = 1860
    row_h, gap = 250, 48
    for idx, text in enumerate(badges):
        y0 = y_start + idx * (row_h + gap)
        y1 = y0 + row_h
        rrect(d, [card_x0, y0, card_x1, y1], 56, fill=CARD_BG, outline=CARD_BORDER, width=5)
        # 序号朱砂印圈
        cx_num = card_x0 + 130
        cy_num = (y0 + y1) / 2
        d.ellipse([cx_num - 64, cy_num - 64, cx_num + 64, cy_num + 64], fill=CINNABAR)
        tcenter(d, cx_num, cy_num, str(idx + 1), font(68), (255, 255, 255))
        d.text((card_x0 + 240, cy_num), text, font=font(88), fill=INK, anchor="lm")
        # 右侧竹青勾/徽标
        rrect(d, [card_x1 - 240, cy_num - 44, card_x1 - 64, cy_num + 44], 44, fill=(232, 244, 237))
        tcenter(d, card_x1 - 152, cy_num, "已上线", font(44), BAMBOO)

    # 底部小字（安全区内）
    tcenter(d, CW / 2, 3040, "免费好用 · 欢迎老歌友与新朋友体验", font(68, bold=False), SUB_INK)
    return c


def compose_outro_bg(scene):
    c = draw_paper_base(with_frame=True, top_tint=(224, 198, 162), tint_height=900)
    c = draw_seal(c, CW // 2, 410, size=220, char="调", bg=CINNABAR, angle=4)
    d = ImageDraw.Draw(c)

    tcenter(d, CW / 2, 710, scene["title"], fit_font(d, scene["title"], CW - 240, 152), INK)

    # 3 个卖点胶囊（一排）
    pills = scene["steps"]
    pw, ph, gap = 550, 138, 46
    x_start = CW / 2 - (len(pills) * pw + (len(pills) - 1) * gap) / 2
    y_pill = 920
    for i, s in enumerate(pills):
        x0 = x_start + i * (pw + gap)
        rrect(d, [x0, y_pill, x0 + pw, y_pill + ph], 69, fill=CARD_BG, outline=CINNABAR, width=5)
        tcenter(d, x0 + pw / 2, y_pill + ph / 2, s, font(60), CINNABAR_DK)

    # 小程序码卡片（居中）
    qr_path = os.path.join(BASE, CFG["qr_path"])
    if os.path.exists(qr_path):
        rrect(d, [CW / 2 - 480, 1210, CW / 2 + 480, 2330], 56,
              fill=CARD_BG, outline=CARD_BORDER, width=6)
        qr = Image.open(qr_path).convert("RGB").resize((820, 820), Image.LANCZOS)
        c.paste(qr, (CW // 2 - 410, 1260))
        d = ImageDraw.Draw(c)
        tcenter(d, CW / 2, 2210, scene["qr_tip"], font(70), BAMBOO)

    # 底部评论/私信互动引导卡（处于安全区 y <= 3440）
    rrect(d, [150, 2520, CW - 150, 3260], 64, fill=CINNABAR_LT, outline=CINNABAR, width=6)
    rrect(d, [CW / 2 - 220, 2462, CW / 2 + 220, 2578], 58, fill=CINNABAR)
    tcenter(d, CW / 2, 2520, "欢迎交流", font(62), (255, 255, 255))
    tcenter(d, CW / 2, 2780, scene["cta_title"], fit_font(d, scene["cta_title"], CW - 420, 98), INK)
    tcenter(d, CW / 2, 2990, scene["cta_sub"], fit_font(d, scene["cta_sub"], CW - 420, 68, bold=False), CINNABAR_DK)
    return c


def compose_caption(scene):
    ov = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    if scene["type"] in ("intro", "outro"):
        return ov
    d = ImageDraw.Draw(ov)
    # 底部暖白宣纸字幕衬板（严格置于安全区 y=2710..3440，1080p 下 y=1355..1720）
    rrect(d, [110, 2710, CW - 110, 3440], 64,
          fill=CARD_BG + (252,), outline=CARD_BORDER + (255,), width=5)

    # 顶部朱砂胶囊骑边
    f_chip = font(68)
    w = d.textlength(scene["chip"], font=f_chip)
    cy = 2710
    rrect(d, [CW / 2 - w / 2 - 56, cy - 68, CW / 2 + w / 2 + 56, cy + 68], 68,
          fill=CINNABAR + (255,), outline=CARD_BG + (255,), width=4)
    tcenter(d, CW / 2, cy, scene["chip"], f_chip, (255, 255, 255, 255))

    # 大标题
    f_title = fit_font(d, scene["title"], CW - 300, 134, bold=True)
    tcenter(d, CW / 2, 2955, scene["title"], f_title, INK + (255,))

    # 副标题
    lines = [ln for ln in scene.get("sub", "").split("\n") if ln]
    for i, ln in enumerate(lines):
        f_sub = fit_font(d, ln, CW - 300, 72, bold=False)
        tcenter(d, CW / 2, 3175 + i * 104, ln, f_sub, SUB_INK + (255,))
    return ov


# ---------- 镜头运动参数 ----------
def zoom_target(scene):
    if scene["type"] != "phone" or not scene.get("hl"):
        return 1.045
    x0, y0, x1, y1 = hl_box_734(scene)
    rw = (x1 - x0) * S734
    rh = (y1 - y0) * S734
    zh = CH / (rh * 2.25)
    zw = CW / (rw * 1.24)
    z = max(1.06, min(min(zh, zw), 1.55))
    # 保证放大后高亮框底部仍落在底部字幕衬板（y=2710）之上
    cx, cy = focus_center(scene)
    bot_c = PHONE_Y + BORDER + y1 * S734
    for _ in range(3):
        h_crop = CH / z
        top_c = min(max(cy * CH - h_crop / 2, 0), CH - h_crop)
        if (bot_c - top_c) * z > 2520:
            z = max(1.04, z * 0.92)
    return z


def zoom_start(z1, scene):
    if scene["type"] != "phone" or not scene.get("hl"):
        return 1.00
    return max(1.00, z1 * 0.84)


def focus_center(scene):
    if scene["type"] != "phone" or not scene.get("hl"):
        return 0.5, 0.44
    x0, y0, x1, y1 = scene["hl"]
    cx = PHONE_X + BORDER + (x0 + x1) / 2 * S367
    cy = PHONE_Y + BORDER + (y0 + y1) / 2 * S367
    # 偏下方移一点把截图留在字幕板上方
    return cx / CW, min(0.54, max(0.24, cy / CH))


def still(scene, bg, cap, path):
    z1 = zoom_target(scene)
    z0 = zoom_start(z1, scene)
    z = z0 + (z1 - z0) * 0.55
    cx, cy = focus_center(scene)
    w, h = CW / z, CH / z
    x0 = min(max(cx * CW - w / 2, 0), CW - w)
    y0 = min(max(cy * CH - h / 2, 0), CH - h)
    crop = bg.crop((int(x0), int(y0), int(x0 + w), int(y0 + h))).resize((OW, OH), Image.LANCZOS)
    Image.alpha_composite(crop.convert("RGBA"), cap.resize((OW, OH), Image.LANCZOS)).convert("RGB").save(path)


# ---------- Fish Audio KQB 情绪旁白 ----------
def _apply_pron(text):
    for w, p in PRON_FIXUPS:
        text = text.replace(w, p)
    return text


def _fish_proxies():
    p = ENV.get("FISH_PROXY") or os.environ.get("FISH_PROXY")
    if p:
        return {"https": p, "http": p}
    for port in (6152, 7890):
        try:
            s = socket.socket()
            s.settimeout(0.5)
            s.connect(("127.0.0.1", port))
            s.close()
            url = f"http://127.0.0.1:{port}"
            return {"https": url, "http": url}
        except Exception:
            continue
    return None


def tts_fish(scene, path_m4a):
    if not FISH_KEY or not FISH_REF:
        raise RuntimeError("缺少 FISH_AUDIO_API_KEY 或 FISH_AUDIO_REFERENCE_ID（禁止回退系统语音）")
    emo = scene.get("emotion", "").strip()
    raw_text = scene["narration"]
    spoken = _apply_pron(raw_text)
    if emo:
        spoken = f"{emo} {spoken}"

    cache_sig = json.dumps({
        "model": FISH_MODEL,
        "ref": FISH_REF,
        "speed": FISH_SPEED,
        "emotion": emo,
        "text": raw_text,
        "spoken": spoken,
    }, ensure_ascii=False, sort_keys=True)
    tag = path_m4a.replace(".m4a", ".sig.json")
    if os.environ.get("TTS_REFRESH") != "1" and os.path.exists(path_m4a) \
            and os.path.exists(tag) and open(tag, encoding="utf-8").read() == cache_sig:
        print("  [TTS 缓存命中]")
        return

    body = json.dumps({
        "text": spoken,
        "reference_id": FISH_REF,
        "format": "mp3",
        "mp3_bitrate": 128,
        "normalize": True,
        "latency": "normal",
        "temperature": 0.72,
        "top_p": 0.85,
        "prosody": {"speed": FISH_SPEED, "volume": 0, "normalize_loudness": True},
    }).encode("utf-8")

    headers = {
        "Authorization": f"Bearer {FISH_KEY}",
        "Content-Type": "application/json",
        "model": FISH_MODEL,
    }
    proxies = _fish_proxies()
    audio = None
    last_err = None
    for attempt in range(5):
        try:
            resp = requests.post("https://api.fish.audio/v1/tts", data=body,
                                 headers=headers, timeout=(20, 120), proxies=proxies)
            if resp.status_code in (401, 402):
                raise RuntimeError(f"Fish Audio HTTP {resp.status_code}: {resp.text[:200]}")
            resp.raise_for_status()
            audio = resp.content
            break
        except (requests.RequestException, http.client.HTTPException, OSError) as e:
            last_err = e
            time.sleep(2 + attempt * 2)

    if not audio or len(audio) < 2000:
        raise RuntimeError(f"Fish Audio KQB 合成失败: {last_err}")

    tmp = path_m4a.replace(".m4a", ".src.mp3")
    with open(tmp, "wb") as f:
        f.write(audio)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", tmp, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                    "-ar", "44100", "-ac", "1", "-c:a", "aac", path_m4a], check=True)
    os.remove(tmp)
    with open(tag, "w", encoding="utf-8") as f:
        f.write(cache_sig)


def probe_dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", p], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def main():
    compose_only = "--compose-only" in sys.argv
    scenes = CFG["scenes"]

    render_map = {
        "intro": compose_intro_bg,
        "compare": compose_compare_bg,
        "phone": compose_phone_bg,
        "outro": compose_outro_bg,
    }

    for i, sc in enumerate(scenes):
        bg = render_map[sc["type"]](sc)
        bg.save(os.path.join(BUILD, f"bg_{i:02d}.png"))
        cap = compose_caption(sc)
        cap.save(os.path.join(BUILD, f"cap_{i:02d}.png"))
        still(sc, bg, cap, os.path.join(BUILD, f"still_{i:02d}.png"))

    if compose_only:
        print(f"stills written: {len(scenes)} -> {BUILD}/still_XX.png")
        return

    segs = []
    timeline = []
    cursor = 0.0
    for i, sc in enumerate(scenes):
        m4a = os.path.join(BUILD, f"vo_{i:02d}.m4a")
        tts_fish(sc, m4a)
        ad = probe_dur(m4a)
        dur = max(3.6, round((0.25 + ad + 0.55) * FPS) / FPS)
        N = int(round(dur * FPS))
        seg = os.path.join(BUILD, f"seg_{i:02d}.mp4")

        z1 = zoom_target(sc)
        z0 = zoom_start(z1, sc)
        cx, cy = focus_center(sc)
        zexpr = f"{z0:.4f}+({z1:.4f}-{z0:.4f})*on/{max(N - 1, 1)}"
        vf = (
            f"[0:v]zoompan=z='{zexpr}':"
            f"x='clip({cx:.4f}*iw-iw/zoom/2,0,iw-iw/zoom)':"
            f"y='clip({cy:.4f}*ih-ih/zoom/2,0,ih-ih/zoom)':"
            f"d={N}:s={OW}x{OH}:fps={FPS}[z];"
            f"[1:v]scale={OW}:{OH}[o];"
            f"[z][o]overlay=0:0,fade=t=in:st=0:d=0.25,format=yuv420p[v]"
        )
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", os.path.join(BUILD, f"bg_{i:02d}.png"),
            "-i", os.path.join(BUILD, f"cap_{i:02d}.png"),
            "-i", m4a,
            "-filter_complex", vf,
            "-map", "[v]", "-map", "2:a",
            "-af", "adelay=250:all=1,apad",
            "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
            seg,
        ]
        subprocess.run(cmd, check=True)
        segs.append(seg)
        timeline.append((sc["id"], cursor, cursor + dur, ad, dur))
        cursor += dur
        print(f"scene {i:02d} {sc['id']}: vo={ad:.2f}s seg={dur:.2f}s")

    lst = os.path.join(BUILD, "list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for s in segs:
            f.write(f"file '{s}'\n")

    raw_concat = os.path.join(BUILD, "concat_raw.mp4")
    final = os.path.join(OUT, "音乐转调-新版更新演示.mp4")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", raw_concat], check=True)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", raw_concat, "-c", "copy", "-movflags", "+faststart", final], check=True)
    os.remove(raw_concat)

    total = probe_dur(final)
    print(f"\n✅ 成片: {final}  时长 {total:.2f}s, 大小 {os.path.getsize(final)/1e6:.2f} MB")
    with open(os.path.join(BUILD, "timeline.json"), "w", encoding="utf-8") as f:
        json.dump([
            {"id": sid, "start": round(s, 2), "end": round(e, 2), "vo": round(ad, 2), "dur": round(d, 2)}
            for sid, s, e, ad, d in timeline
        ], f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
