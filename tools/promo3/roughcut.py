#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
5131.MP4 原作者口播精剪构建器（v0.6.1 轻国风新版介绍）
产出：
  1. out/新版更新介绍-精剪完整版.mp4 + 封面
  2. out/新版更新介绍-精华版.mp4 + 封面

特性：
- 口播全程 1.0x 原速，使用统一响度音轨 build/audio_norm.wav 裁切，每段音频 50ms 淡入淡出
- 剪点遵循 koubo 边界规则（remove.start=排除词起点，remove.end=下一保留词起点-0.05）
- 上 1/3 白墙区（y=64..560）叠加新版 v0.6.1 轻国风实机截图素材卡，不遮挡人物面部
- 底部暗色渐变压暗 + 大号白字黑描边 + 亮黄/亮青重点词高亮（安全区排版）

用法:
  ../tutorial/.venv/bin/python roughcut.py [full|ess]   # 无参数=全部生成
"""
import json
import os
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.abspath(os.path.join(BASE, ".."))
SRC_VIDEO = "/Users/kongkang/Downloads/5131.MP4"
AUDIO_NORM = os.path.join(BASE, "build", "audio_norm.wav")
SHOTS_DIR = os.path.join(TOOLS_DIR, "update-demo-v06", "shots")
QR_PATH = os.path.join(TOOLS_DIR, "tutorial", "assets", "qr.jpg")
BUILD = os.path.join(BASE, "build")
OUT = os.path.join(BASE, "out")
os.makedirs(BUILD, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

W, H = 1080, 1920
FPS = 30

# 轻国风色板（与 miniprogram/app.wxss 一致）
PAPER_BG = (245, 239, 226)     # #F5EFE2
PAPER_DEEP = (234, 224, 203)   # #EAE0CB
CARD_BG = (255, 253, 248)      # #FFFDF8
CARD_BORDER = (223, 209, 180)  # #DFD1B4
CINNABAR = (200, 69, 44)       # #C8452C
CINNABAR_DK = (165, 50, 28)    # #A5321C
BAMBOO = (36, 107, 75)         # #246B4B
INK = (43, 38, 32)             # #2B2620
SUB_INK = (108, 95, 80)

# 字幕高亮色（暗底高对比）
HL_CYAN = (104, 235, 178)
HL_YELLOW = (255, 214, 77)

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


def fit_font(d, text, max_w, start_size, bold=True, min_size=34):
    sz = start_size
    while sz >= min_size:
        f = font(sz, bold=bold)
        if d.textlength(text, font=f) <= max_w:
            return f
        sz -= 2
    return font(min_size, bold=bold)


def rr(d, box, r, **kw):
    d.rounded_rectangle(box, radius=r, **kw)


def tcenter(d, cx, cy, s, f, fill):
    d.text((cx, cy), s, font=f, fill=fill, anchor="mm")


WORDS = json.load(open(os.path.join(BASE, "words.json"), encoding="utf-8"))

# ---------- 词级剪除 + 事实口误清理 + 长停顿收紧 ----------
REMOVALS = [
    ("开场停顿收紧",     3.45,   4.02),   # 大家好 [1.12s停顿] 前几天
    ("长停顿收紧91",    91.35,  92.42),   # 大家的需求 [1.80s停顿] 第二个
    ("升调卡顿",       106.36, 107.75),   # 就是 [声，] 升高
    ("按减号停顿",     110.06, 111.43),   # 升调 [按] 点击减号
    ("降半调跳回",     115.44, 119.17),   # 就是降调 [点一次降半个调，无论是声] 点一次加号
    ("引号冒号口水",   154.80, 159.91),   # 伴奏曲变调 [我拿引号拿冒号引号引的] 让大家点击
    ("最底下误导",     167.24, 170.65),   # 有这么几条 [最底下那边是免费的] 可以大家免费使用
    ("冗余铺垫173",    173.34, 180.27),   # 免费使用 [一般来说大家也不会用来回调整只是着急时候用用] 如果说是还有一个
    ("一元钱重复",     185.44, 186.63),   # 一块钱 [一元钱] 60分钟
    ("60分钟重复",     188.16, 192.31),   # 60分钟 [60分钟让你变60分钟的可以使用] 但是这个可以不使用
    ("特殊着急口误",   195.40, 197.75),   # 如果你 [特殊着急] 特别着急
    ("犹豫广告口径",   208.68, 224.37),   # 你稍等一会儿 [可能中间我说是可能...插播一段两段广告] 大家耐心的看完
    ("一分半口误",     226.06, 228.44),   # 耐心的看完 [也就是一分半分钟一] 半分钟的广告
    ("多次才看冲突",   231.08, 251.63),   # 就是免费的 [但是一般情况下不用看广告...用多了看广告] 记住就是点击
    ("点这个那个口水", 265.62, 267.99),   # 按照指示提示 [你点击了这个再点击那个] 点击选你的歌曲
    ("确认重复",       272.08, 273.01),   # 点底下 [确认] 确定就开始变调
    ("反话口误",       284.86, 288.51),   # 变的时间就快 [曲子太长那个变的时间就短] 大家稍微耐心的等一下
    ("说一个证口误",   295.82, 297.31),   # 好吧 [我今天就说一个证] 我包括我今天
]


def subtract(base, removals):
    rem = sorted([(a, b) for _, a, b in removals])
    out = []
    for a, b in base:
        cur = a
        for ra, rb in rem:
            if rb <= cur or ra >= b:
                continue
            if ra > cur:
                out.append((cur, min(ra, b)))
            cur = max(cur, rb)
            if cur >= b:
                break
        if cur < b:
            out.append((cur, b))
    return [(a, b) for a, b in out if b - a > 0.25]


# ---------- 新版 v0.6.1 轻国风素材卡 ----------
ASSETS = {
    "home":         ("demo-01-index.png",      (16, 92, 351, 396)),
    "link30":       ("demo-02-link.png",       (16, 492, 351, 626)),
    "pitch0":       ("demo-03-pitch.png",      (16, 192, 351, 396)),
    "unlock_ad1":   ("demo-04-unlock-ad1.png", (16, 240, 351, 340)),
    "unlock_tiers": ("demo-04-unlock-ad1.png", (16, 240, 351, 456)),
    "result_send":  ("demo-05-result.png",     (16, 94, 351, 424)),
}


def load_asset_crop(key):
    name, (x0, y0, x1, y1) = ASSETS[key]
    im = Image.open(os.path.join(SHOTS_DIR, name)).convert("RGB")
    im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
    return im.crop((x0 * 2, y0 * 2, x1 * 2, y1 * 2))


def render_card_png(key, label, path):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # 位于顶部白墙区（y=64..552），绝不遮挡人物面部
    cx0, cy0, cx1, cy1 = 230, 64, 850, 552
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rr(ImageDraw.Draw(sh), [cx0 + 4, cy0 + 10, cx1 + 4, cy1 + 10], 28, fill=(68, 42, 22, 65))
    ov = Image.alpha_composite(ov, sh.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(ov)
    rr(d, [cx0, cy0, cx1, cy1], 28, fill=CARD_BG + (252,), outline=CINNABAR + (255,), width=5)
    crop = load_asset_crop(key)
    iw, ih = cx1 - cx0 - 32, cy1 - cy0 - 94
    s = min(iw / crop.width, ih / crop.height)
    cw, ch = int(crop.width * s), int(crop.height * s)
    crop = crop.resize((cw, ch), Image.LANCZOS)
    ov.paste(crop, (cx0 + 16 + (iw - cw) // 2, cy0 + 14 + (ih - ch) // 2))
    d = ImageDraw.Draw(ov)
    # 底部朱砂浅条说明
    rr(d, [cx0 + 14, cy1 - 74, cx1 - 14, cy1 - 14], 18, fill=(248, 237, 228, 255))
    f_lbl = fit_font(d, label, cx1 - cx0 - 60, 32)
    tcenter(d, (cx0 + cx1) / 2, cy1 - 44, label, f_lbl, CINNABAR_DK + (255,))
    ov.save(path)


def draw_runs(d, cx, y, runs, f, fsize):
    widths = [d.textlength(t, font=font(fsize) if hl else f) for t, hl in runs]
    x = cx - sum(widths) / 2
    for (t, hl), tw in zip(runs, widths):
        ff = font(fsize) if hl else f
        d.text((x + tw / 2, y), t, font=ff, fill=hl or (255, 255, 255),
               anchor="mm", stroke_width=5, stroke_fill=(0, 0, 0))
        x += tw


def render_subtitle_png(text, kws, path):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    grad_h, y0 = 380, H - 380
    for i in range(grad_h):
        a = int(170 * (i / grad_h) ** 1.4)
        d.line([(0, y0 + i), (W, y0 + i)], fill=(18, 14, 10, a))
    lines = text.split("|")
    max_len = max(len(l) for l in lines)
    fsize = 54 if max_len <= 14 else (48 if max_len <= 17 else 42)
    lh = 86
    # 位于安全区，避开底部过低遮挡
    cy = H - 220 - (len(lines) - 1) * lh / 2
    f = font(fsize)
    for li, line in enumerate(lines):
        runs = [(line, None)]
        for kw, c in kws:
            nr = []
            for t, hl in runs:
                if hl or kw not in t:
                    nr.append((t, hl))
                    continue
                a = b = 0
                while True:
                    i = t.find(kw, b)
                    if i < 0:
                        nr.append((t[b:], hl))
                        break
                    if i > a:
                        nr.append((t[a:i], None))
                    nr.append((kw, HL_CYAN if c == "g" else HL_YELLOW))
                    a = b = i + len(kw)
            runs = nr
        draw_runs(d, W / 2, cy + li * lh, runs, f, fsize)
    ov.save(path)


def draw_seal(im, cx, cy, size=140, char="调", bg=CINNABAR):
    pad = 24
    bs = size + pad * 2
    tile = Image.new("RGBA", (bs, bs), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    rr(td, [pad, pad, pad + size, pad + size], int(size * 0.2), fill=bg + (255,))
    inset = int(size * 0.09)
    rr(td, [pad + inset, pad + inset, pad + size - inset, pad + size - inset],
       int(size * 0.14), outline=(255, 240, 224, 180), width=3)
    tcenter(td, bs / 2, bs / 2 - 2, char, font(int(size * 0.54)), (255, 248, 238, 255))
    tile = tile.rotate(4, resample=Image.BICUBIC, expand=False)
    rgba = im.convert("RGBA")
    rgba.paste(tile, (int(cx - bs // 2), int(cy - bs // 2)), tile)
    return rgba.convert("RGB")


def render_title_card(path):
    im = Image.new("RGB", (W, H), (30, 24, 20))
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = abs(y / float(H) - 0.45)
        col = (
            int(30 + (62 - 30) * max(0, 1 - t * 2.1)),
            int(24 + (30 - 24) * max(0, 1 - t * 2.1)),
            int(20 + (24 - 20) * max(0, 1 - t * 2.1)),
        )
        d.line([(0, y), (W, y)], fill=col)
    rr(d, [44, 44, W - 44, H - 44], 36, outline=(130, 96, 58), width=3)
    im = draw_seal(im, W // 2, 540, size=170, char="调", bg=CINNABAR)
    d = ImageDraw.Draw(im)
    tcenter(d, W / 2, 790, "伴奏曲变调 · 新版升级", font(88), (255, 248, 236))
    tcenter(d, W / 2, 970, "30 分钟长曲 · 默认原调 · 只看 1 次广告", font(44), HL_YELLOW)
    rr(d, [W / 2 - 210, 1140, W / 2 + 210, 1236], 48, fill=CINNABAR)
    tcenter(d, W / 2, 1188, "亢铨宝 · 视频号", font(42), (255, 255, 255))
    im.save(path)


def render_step_card(idx, title, img_name, path):
    im = Image.new("RGB", (W, H), PAPER_BG)
    d = ImageDraw.Draw(im)
    rr(d, [36, 36, W - 36, H - 36], 32, outline=CARD_BORDER, width=3)
    chip = f"第 {idx} 步"
    fc = font(42)
    tw = d.textlength(chip, font=fc)
    rr(d, [W / 2 - tw / 2 - 36, 108, W / 2 + tw / 2 + 36, 196], 44, fill=CINNABAR)
    tcenter(d, W / 2, 152, chip, fc, (255, 255, 255))
    ft = fit_font(d, title, W - 120, 68)
    tcenter(d, W / 2, 286, title, ft, INK)

    fx0, fy0, fx1, fy1 = 236, 384, 844, 1628
    rr(d, [fx0, fy0, fx1, fy1], 52, fill=(42, 34, 28))
    shot = Image.open(os.path.join(SHOTS_DIR, img_name)).convert("RGB").resize((734, 1588), Image.LANCZOS)
    iw, ih = fx1 - fx0 - 36, fy1 - fy0 - 36
    s = min(iw / shot.width, ih / shot.height)
    sw, shh = int(shot.width * s), int(shot.height * s)
    shot = shot.resize((sw, shh), Image.LANCZOS)
    im.paste(shot, (fx0 + 18 + (iw - sw) // 2, fy0 + 18 + (ih - shh) // 2))
    tcenter(d, W / 2, 1738, "伴奏曲变调 · 免费好用", font(44), BAMBOO)
    im.save(path)


def render_endcard(path):
    im = Image.new("RGB", (W, H), PAPER_BG)
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / float(H)
        col = tuple(int(PAPER_BG[i] + (PAPER_DEEP[i] - PAPER_BG[i]) * t * 0.7) for i in range(3))
        d.line([(0, y), (W, y)], fill=col)
    rr(d, [36, 36, W - 36, H - 36], 32, outline=CARD_BORDER, width=3)
    im = draw_seal(im, W // 2, 250, size=140, char="调", bg=CINNABAR)
    d = ImageDraw.Draw(im)
    tcenter(d, W / 2, 430, "伴奏曲变调 · 轻国风新版", font(76), INK)
    tcenter(d, W / 2, 540, "30 分钟长曲 · 默认原调 · 只看 1 次广告", font(38), CINNABAR_DK)

    if os.path.exists(QR_PATH):
        rr(d, [W / 2 - 280, 640, W / 2 + 280, 1280], 36, fill=CARD_BG, outline=CARD_BORDER, width=4)
        qr = Image.open(QR_PATH).convert("RGB").resize((470, 470), Image.LANCZOS)
        im.paste(qr, (W // 2 - 235, 678))
        d = ImageDraw.Draw(im)
        tcenter(d, W / 2, 1212, "微信扫码 · 免费使用", font(40), BAMBOO)

    rr(d, [110, 1380, W - 110, 1650], 36, fill=(252, 236, 232), outline=CINNABAR, width=4)
    tcenter(d, W / 2, 1468, "点击视频下方「亢铨宝 伴奏曲变调」", font(44), INK)
    tcenter(d, W / 2, 1564, "直接进入使用 · 欢迎留言提建议", font(38, bold=False), CINNABAR_DK)
    im.save(path)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-1200:] + "\n\nCMD: " + " ".join(cmd))


ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-r", "30",
       "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"]


def render_src_piece(in_t, out_t, overlays, path):
    dur = out_t - in_t
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{in_t:.3f}", "-t", f"{dur:.3f}", "-i", SRC_VIDEO,
           "-ss", f"{in_t:.3f}", "-t", f"{dur:.3f}", "-i", AUDIO_NORM]
    flt = "[0:v]scale=1080:1920:flags=lanczos,fps=30,format=rgba[v0]"
    flt += f";[1:a]afade=t=in:st=0:d=0.05,afade=t=out:st={max(0.06, dur-0.06):.3f}:d=0.06[a0]"
    cur = "v0"
    for i, (png, a, b) in enumerate(overlays):
        cmd += ["-i", png]
        nxt = f"v{i+1}"
        flt += f";[{cur}][{i+2}:v]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[{nxt}]"
        cur = nxt
    flt += f";[{cur}]format=yuv420p[v]"
    cmd += ["-filter_complex", flt, "-map", "[v]", "-map", "[a0]",
            "-t", f"{dur:.3f}"] + ENC + [path]
    run(cmd)


def render_still_piece(pngs, per, path):
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    parts = []
    for i, p in enumerate(pngs):
        cmd += ["-loop", "1", "-t", f"{per:.2f}", "-i", p]
        parts.append(f"[{i}:v]scale=1080:1920,setsar=1,fps=30,"
                     f"fade=t=in:st=0:d=0.20,fade=t=out:st={per-0.20:.2f}:d=0.20,format=yuv420p[i{i}]")
    flt = ";".join(parts) + ";" + "".join(f"[i{i}]" for i in range(len(pngs))) + \
          f"concat=n={len(pngs)}:v=1:a=0[v]"
    cmd += ["-f", "lavfi", "-t", f"{per * len(pngs):.2f}", "-i", "anullsrc=r=44100:cl=stereo",
            "-filter_complex", flt, "-map", "[v]", "-map", f"{len(pngs)}:a"] + ENC + [path]
    run(cmd)


def render_still_single(png, dur, path):
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-loop", "1", "-t", f"{dur}", "-i", png,
           "-f", "lavfi", "-t", f"{dur}", "-i", "anullsrc=r=44100:cl=stereo",
           "-vf", f"scale=1080:1920,setsar=1,fps=30,"
                  f"fade=t=in:st=0:d=0.20,fade=t=out:st={dur-0.20:.2f}:d=0.20,format=yuv420p",
           "-map", "0:v", "-map", "1:a", "-t", f"{dur}"] + ENC + [path]
    run(cmd)


def make_cover(src_t, lines, out_jpg):
    tmp = out_jpg.replace(".jpg", ".raw.png")
    # 从原始干净画面抽帧（不带素材卡与字幕），缩放至 1080x1920
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-ss", f"{src_t:.2f}", "-i", SRC_VIDEO, "-vf", "scale=1080:1920:flags=lanczos",
         "-frames:v", "1", tmp])
    im = Image.open(tmp).convert("RGB")
    os.remove(tmp)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    do = ImageDraw.Draw(ov)
    grad_h, y0 = H - 760, 760
    for i in range(grad_h):
        a = int(235 * (i / grad_h) ** 1.3)
        do.line([(0, y0 + i), (W, y0 + i)], fill=(24, 18, 14, a))
    im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(im)
    n = len(lines)
    for i, ln in enumerate(lines):
        fl = fit_font(d, ln, W - 120, 86)
        d.text((W / 2, H - 400 - (n - 1 - i) * 126), ln, font=fl, fill=(255, 255, 255),
               anchor="mm", stroke_width=6, stroke_fill=(0, 0, 0))
    f = font(42)
    badge = "全新轻国风版 · 免费用"
    tw = d.textlength(badge, font=f)
    rr(d, [W / 2 - tw / 2 - 42, 118, W / 2 + tw / 2 + 42, 218], 50, fill=CINNABAR)
    tcenter(d, W / 2, 168, badge, f, (255, 255, 255))
    im.save(out_jpg, quality=92)


def cue(t0, t1, text, *kws):
    kws = list(kws)
    if len(kws) == 1 and isinstance(kws[0], list):
        kws = kws[0]
    return {"t0": t0, "t1": t1, "text": text, "kws": kws}


def card(t0, t1, key, label):
    return {"t0": t0, "t1": t1, "key": key, "label": label}


STEP_CARDS = [
    ("选歌或贴链接（最长 30 分钟）", "demo-01-index.png"),
    ("长唱段可选 30 分钟起点",       "demo-02-link.png"),
    ("默认 0 原调 · ＋升高 －降低",  "demo-03-pitch.png"),
    ("无论多长 · 只看 1 次广告免费", "demo-04-unlock-ad1.png"),
    ("转好发回微信 · 长按保存",      "demo-05-result.png"),
]

# 共用精确人工校对字幕与新版轻国风素材卡
COMMON_CUES = [
    cue(0.0,  3.4,  "戏迷票友朋友们，大家好", ("戏迷票友", "y")),
    cue(4.2,  9.0,  "前几天我发布了一个小程序", ("小程序", "g")),
    cue(9.5,  15.2, "关于咱们伴奏曲变调的小程序", ("伴奏曲变调", "y")),
    cue(15.6, 17.9, "得到大家普遍的好评", ("好评", "g")),
    cue(17.9, 24.6, "能解决演唱时调高或调低", ("调高或调低", "y")),
    cue(24.8, 30.8, "伴奏高了低了|自己嗓子不适应的问题", ("不适应", "y")),
    cue(31.0, 35.3, "可以来回调伴奏带的声调", ("来回调", "g")),
    cue(35.5, 39.2, "可高一点低一点|点击量超 16,000！", ("点击量超 16,000", "y")),

    cue(40.4, 46.0, "今天说个事：有朋友提了建议", ("提了建议", "y")),
    cue(46.2, 49.0, "也发现了一点小问题", []),
    cue(49.5, 53.3, "我让儿子又做了一部分调整", ("调整", "g")),

    cue(54.1, 59.0, "第一：原来最长时间是 8 分钟", ("8 分钟", "y")),
    cue(59.7, 67.4, "8 分钟对一般歌曲够用", []),
    cue(67.5, 73.5, "但对戏曲，很多唱段超过 8 分钟", ("戏曲", "y"), ("超过 8 分钟", "y")),
    cue(74.0, 78.6, "所以这次儿子改成了 30 分钟！", ("30 分钟", "g")),
    cue(78.8, 80.7, "30 分钟是足够用的了", ("足够用", "g")),
    cue(80.9, 87.8, "光某一段，一般不会超过 30 分钟", ("30 分钟", "y")),
    cue(88.4, 91.1, "所以这个能够满足大家的需求", ("满足需求", "g")),

    cue(92.7, 99.4, "第二：打开小程序原来有个「+2」", ("+2", "y")),
    cue(99.9, 102.9, "现在「+2」变成「0」原调了", ("「0」原调", "g")),
    cue(103.0, 109.2, "大家直接按加号就是升高、升调", ("加号", "g"), ("升调", "g")),
    cue(111.4, 115.4, "点击减号就是降调", ("减号", "y"), ("降调", "y")),
    cue(119.2, 125.0, "点一次加号，等于升半个调", ("升半个调", "g")),
    cue(125.1, 129.2, "点两次，升一度、一个整调", ("一个整调", "g")),
    cue(129.8, 136.6, "降调点一次减号降半调，点两次降一调", ("降一调", "y")),

    cue(136.6, 141.9, "很多同志问这个怎么进入", ("怎么进入", "y")),
    cue(142.3, 147.8, "在我视频下方第一条链接", ("第一条", "g")),
    cue(148.3, 154.2, "点击「亢铨宝 伴奏曲变调」", ("亢铨宝 伴奏曲变调", "g")),
    cue(159.9, 163.0, "大家点击那个就进入小程序了", ("进入小程序", "g")),
    cue(163.1, 166.6, "进入以后有这么几条选项", []),
    cue(170.7, 172.6, "大家可以免费使用！", ("免费使用", "g")),
    cue(180.3, 187.8, "还有一个：1 块钱用 60 分钟", ("1 块钱", "y"), ("60 分钟", "y")),
    cue(192.3, 194.5, "但这个可以不使用", ("可以不使用", "g")),
    cue(194.6, 203.9, "如果特别着急马上用，花 1 块钱无所谓", ("花 1 块钱", "y")),
    cue(203.9, 208.7, "要是不着急，稍微等一会儿", ("不着急", "g")),
    cue(224.4, 231.0, "耐心看完半分钟广告|就是免费的！", ("半分钟广告", "y"), ("免费的", "g")),
    cue(251.6, 259.6, "记住，点「亢铨宝 伴奏曲变调」进入", ("亢铨宝 伴奏曲变调", "g")),
    cue(260.1, 265.2, "按照页面上的提示引导", []),
    cue(268.0, 271.0, "点击选你的歌曲进入", ("选你的歌曲", "g")),
    cue(271.0, 275.7, "完了点底下确定，就开始变调", ("确定", "g"), ("开始变调", "g")),
    cue(275.7, 284.3, "三分钟、十分钟，曲子短变得就快", ("变得就快", "g")),
    cue(288.5, 295.3, "大家耐心等一下，调整曲子要一点时间", ("耐心等一下", "y")),
    cue(297.3, 308.6, "我今天视频下方第一条|也标上「亢铨宝 伴奏曲变调」", ("亢铨宝 伴奏曲变调", "g")),
    cue(309.0, 315.2, "点击它就可以直接进去，好吧，再见！", ("直接进去", "g")),
]

COMMON_CARDS = [
    card(9.5,   17.9,  "home",         "新版轻国风首页"),
    card(67.4,  88.0,  "link30",       "升级一：单次最长支持 30 分钟"),
    card(92.7,  115.4, "pitch0",       "升级二：默认 0 原调 · ＋升高 －降低"),
    card(119.2, 136.6, "pitch0",       "点 1 次半个调 · 点 2 次一个整调"),
    card(180.3, 194.5, "unlock_tiers", "看广告免费 / 可选 1 元 60 分钟"),
    card(203.9, 231.0, "unlock_ad1",   "升级三：无论多长只看 1 次广告免费"),
    card(268.0, 284.3, "result_send",  "选歌变调后直接发回微信保存"),
]

FULL = {
    "name": "新版更新介绍-精剪完整版",
    "cover": (16.5, ["戏曲伴奏免费变调", "30分钟 · 只看1次广告"]),
    "has_title": True,
    "has_steps": True,
    "base": [[0.40, 39.20], [40.30, 315.40]],
    "cues": COMMON_CUES,
    "cards": COMMON_CARDS,
}

ESSENCE = {
    "name": "新版更新介绍-精华版",
    "cover": (4.5, ["伴奏变调新版上线！", "30分钟 · 默认原调 · 免费"]),
    "has_title": False,
    "has_steps": False,
    "base": [
        [0.40, 17.90],
        [37.45, 39.20],
        [40.30, 53.20],
        [54.12, 80.70],
        [88.40, 91.10],
        [92.70, 115.40],
        [170.60, 172.60],
        [203.94, 208.66],
        [224.42, 230.98],
        [297.35, 315.40],
    ],
    "cues": COMMON_CUES,
    "cards": COMMON_CARDS,
}


def build_video(cfg):
    name = cfg["name"]
    segdir = os.path.join(BUILD, name)
    os.makedirs(segdir, exist_ok=True)

    pieces = subtract(cfg["base"], REMOVALS)
    print(f"== {name}: {len(pieces)} 段")
    for idx, (a, b) in enumerate(pieces):
        print(f"   [{idx:02d}] {a:.2f}~{b:.2f} ({b-a:.2f}s)")

    segs = []
    title_inserted = False
    for pi, (a, b) in enumerate(pieces):
        # 在第一段之后（点击量超16000之后）插入标题卡
        if cfg["has_title"] and not title_inserted and a >= 40.0:
            tp = os.path.join(segdir, "title.png")
            render_title_card(tp)
            tpv = os.path.join(segdir, "seg_title.mp4")
            render_still_single(tp, 2.2, tpv)
            segs.append(tpv)
            title_inserted = True

        path = os.path.join(segdir, f"seg_{pi:02d}.mp4")
        if os.path.exists(path) and os.path.getsize(path) > 60000:
            segs.append(path)
            continue

        overlays = []
        for c in cfg["cues"]:
            ca = max(c["t0"], a) - a
            cb = min(c["t1"], b) - a
            if cb - ca < 0.25:
                continue
            png = os.path.join(segdir, f"cue_{pi}_{len(overlays)}.png")
            render_subtitle_png(c["text"], c["kws"], png)
            overlays.append((png, ca, cb))
        for c in cfg["cards"]:
            ca = max(c["t0"], a) - a
            cb = min(c["t1"], b) - a
            if cb - ca < 0.30:
                continue
            png = os.path.join(segdir, f"card_{pi}_{len(overlays)}.png")
            render_card_png(c["key"], c["label"], png)
            overlays.append((png, ca, cb))

        render_src_piece(a, b, overlays, path)
        segs.append(path)
        print(f"  seg_{pi:02d} ok ({os.path.getsize(path)/1e6:.2f} MB)")

    if cfg["has_steps"]:
        ip = []
        for i, (title, img_name) in enumerate(STEP_CARDS):
            png = os.path.join(segdir, f"step_{i}.png")
            render_step_card(i + 1, title, img_name, png)
            ip.append(png)
        ipv = os.path.join(segdir, "seg_insert.mp4")
        render_still_piece(ip, 1.4, ipv)
        segs.append(ipv)

    ec = os.path.join(segdir, "endcard.png")
    render_endcard(ec)
    ecv = os.path.join(segdir, "seg_end.mp4")
    render_still_single(ec, 4.0, ecv)
    segs.append(ecv)

    lst = os.path.join(segdir, "list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for s in segs:
            f.write(f"file '{s}'\n")

    raw_mp4 = os.path.join(segdir, "raw_concat.mp4")
    final = os.path.join(OUT, f"{name}.mp4")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", raw_mp4])
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-i", raw_mp4, "-c", "copy", "-movflags", "+faststart", final])
    os.remove(raw_mp4)

    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", final], capture_output=True, text=True, check=True)
    dur = float(r.stdout.strip())
    print(f"✅ {final}  时长 {dur:.2f}s, 大小 {os.path.getsize(final)/1e6:.2f} MB")

    t_cov, lines = cfg["cover"]
    cov = os.path.join(OUT, f"{name}-封面.jpg")
    make_cover(t_cov, lines, cov)
    print(f"✅ {cov}")


if __name__ == "__main__":
    targets = {"full": FULL, "ess": ESSENCE}
    sel = sys.argv[1:] or list(targets)
    for k in sel:
        build_video(targets[k])
