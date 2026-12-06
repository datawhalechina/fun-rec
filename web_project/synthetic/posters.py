"""为虚构片库生成海报：HTML/CSS + 内联 SVG，Chrome 无头模式截图，输出 500×750 PNG。

三种风格按电影编号定种子混用：剪影风景 50%、字体 30%、几何 20%。每个类型、每种风格
各有一个画图函数，配色与构图随种子变化。海报上只印片名、「年份 · 类型」和右下角
「FunRec 虚构片库」；不画人，不画地图、旗帜、国徽、宗教符号，星形一律用四角星。

字体全部为 SIL OFL 许可，首次运行时下载到缓存目录（不入库）。

用法（需要本机装有 Chrome；量化压缩需要 Pillow）：

    uv run --no-project --with pillow --with jieba python posters.py --out <输出目录>/image           # 全部 3000 张
    uv run --no-project --with pillow --with jieba python posters.py --out <目录> --ids 1-60 --sheet  # 试画并拼版

首次运行需要联网下载字体；片名断行用 jieba 分词，不装 jieba 会退回按字数断行。
"""
import argparse
import hashlib
import html
import json
import math
import os
import random
import shutil
import subprocess
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

W, H = 500, 750
HERE = Path(__file__).parent
CATALOG = HERE / 'catalog.jsonl'
FONT_DIR = Path(os.environ.get('FUNREC_FONT_DIR', Path.home() / '.cache' / 'funrec-posters' / 'fonts'))

_GF = 'https://raw.githubusercontent.com/google/fonts/main/ofl/'
FONTS = {  # CSS 字体名 -> (文件名, 下载地址)
    'PSerif': ('NotoSerifSC.ttf', _GF + 'notoserifsc/NotoSerifSC%5Bwght%5D.ttf'),
    'PSans': ('NotoSansSC.ttf', _GF + 'notosanssc/NotoSansSC%5Bwght%5D.ttf'),
    'MSZ': ('MaShanZheng-Regular.ttf', _GF + 'mashanzheng/MaShanZheng-Regular.ttf'),
    'ZMX': ('ZhiMangXing-Regular.ttf', _GF + 'zhimangxing/ZhiMangXing-Regular.ttf'),
    'QKHY': ('ZCOOLQingKeHuangYou-Regular.ttf', _GF + 'zcoolqingkehuangyou/ZCOOLQingKeHuangYou-Regular.ttf'),
    'KL': ('ZCOOLKuaiLe-Regular.ttf', _GF + 'zcoolkuaile/ZCOOLKuaiLe-Regular.ttf'),
    'XW': ('ZCOOLXiaoWei-Regular.ttf', _GF + 'zcoolxiaowei/ZCOOLXiaoWei-Regular.ttf'),
    'WK': ('LXGWWenKai-Regular.ttf', 'https://github.com/lxgw/LxgwWenKai/releases/download/v1.520/LXGWWenKai-Regular.ttf'),
}
SERIF, SANS = 'PSerif', 'PSans'
STYLE_WEIGHTS = [('C', .5), ('B', .3), ('A', .2)]


# ---------- 工具 ----------

def esc(s):
    return html.escape(s)


def rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    A, B = rgb(a), rgb(b)
    return '#%02x%02x%02x' % tuple(round(x + (y - x) * t) for x, y in zip(A, B))


def smooth(pts, close=True, bottom=H + 10):
    """Catmull-Rom 曲线穿过各点；close 时向下封到 bottom。"""
    d = f'M{pts[0][0]:.1f},{pts[0][1]:.1f}'
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i else pts[i]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f' C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}'
    if close:
        d += f' L{pts[-1][0]:.1f},{bottom} L{pts[0][0]:.1f},{bottom} Z'
    return d


def ridge(r, y0, amp, n=7, rough=0.52, x0=-30, x1=W + 30):
    """中点位移法生成山脊线的点。"""
    ys = [y0 + r.uniform(-amp, amp) * 0.5, y0 + r.uniform(-amp, amp) * 0.5]
    disp = amp
    for _ in range(n):
        new = []
        for a, b in zip(ys, ys[1:]):
            new += [a, (a + b) / 2 + r.uniform(-disp, disp)]
        new.append(ys[-1])
        ys, disp = new, disp * rough
    step = (x1 - x0) / (len(ys) - 1)
    return [(x0 + i * step, y) for i, y in enumerate(ys)]


def poly(pts, bottom=H + 10):
    return ('M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in pts)
            + f' L{pts[-1][0]:.1f},{bottom} L{pts[0][0]:.1f},{bottom} Z')


def hills(r, y0, amp, k=4):
    xs = [-60 + i * (W + 120) / k for i in range(k + 1)]
    return smooth([(x, y0 + r.uniform(-amp, amp)) for x in xs])


def sparkle(x, y, s, fill, op=1.0):
    """四角星（不用五角星）。"""
    return (f'<path d="M{x:.1f},{y - s:.1f} Q{x:.1f},{y:.1f} {x + s:.1f},{y:.1f} Q{x:.1f},{y:.1f} {x:.1f},{y + s:.1f} '
            f'Q{x:.1f},{y:.1f} {x - s:.1f},{y:.1f} Q{x:.1f},{y:.1f} {x:.1f},{y - s:.1f} Z" fill="{fill}" opacity="{op:.2f}"/>')


def cloud(cx, cy, s, fill, op=1.0):
    parts = [(-1.0, 0.25, 0.55), (-0.45, -0.15, 0.75), (0.25, -0.3, 0.9), (0.95, 0.1, 0.6), (0.3, 0.3, 0.6),
             (-0.4, 0.35, 0.55)]
    c = ''.join(f'<circle cx="{cx + dx * s:.1f}" cy="{cy + dy * s:.1f}" r="{rr * s:.1f}"/>' for dx, dy, rr in parts)
    return (f'<g fill="{fill}" opacity="{op:.2f}">{c}<rect x="{cx - s * 1.1:.1f}" y="{cy + 0.1 * s:.1f}" '
            f'width="{2.2 * s:.1f}" height="{0.75 * s:.1f}" rx="{0.37 * s:.1f}"/></g>')


def plane(x, y, s, rot, top='#FFFFFF', under='#C9D6DF', line='#13315C', lw=0):
    stroke = f' stroke="{line}" stroke-width="{lw}" stroke-linejoin="round"' if lw else ''
    return (f'<g transform="translate({x:.1f},{y:.1f}) rotate({rot:.1f}) scale({s:.2f})">'
            f'<path d="M0,0 L-100,-38 L-62,0 Z" fill="{top}"{stroke}/>'
            f'<path d="M0,0 L-62,0 L-80,26 Z" fill="{under}"{stroke}/>'
            f'<path d="M0,0 L-100,-38 L-58,-8 Z" fill="{under}" opacity=".55"/></g>')


def grain(seed, op=0.18):
    return (f'<filter id="gr" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" '
            f'baseFrequency="0.85" numOctaves="2" seed="{seed % 1000}"/><feColorMatrix type="saturate" values="0"/></filter>'
            f'<rect width="{W}" height="{H}" filter="url(#gr)" opacity="{op}" style="mix-blend-mode:overlay"/>')


def vase(cx, top, scale, fill, hi):
    prof = [(0, 30), (14, 24), (48, 26), (95, 72), (150, 92), (225, 74), (285, 44), (296, 48), (312, 48)]
    right = [(cx + w * scale, top + y * scale) for y, w in prof]
    left = [(cx - w * scale, top + y * scale) for y, w in reversed(prof)]
    d = smooth(right, close=False) + ' L' + smooth(left, close=False)[1:] + ' Z'
    hl = smooth([(cx - 40 * scale, top + 110 * scale), (cx - 58 * scale, top + 160 * scale),
                 (cx - 44 * scale, top + 225 * scale)], close=False)
    return (f'<path d="{d}" fill="{fill}"/><path d="{hl}" fill="none" stroke="{hi}" stroke-width="{7 * scale:.1f}" '
            f'stroke-linecap="round" opacity=".55"/>')


# ---------- 片名排版 ----------

try:
    import jieba
    jieba.setLogLevel(60)
except ImportError:      # 没装 jieba 时退回按字数居中断行
    jieba = None
    print('提示：未安装 jieba，片名改按字数断行（可能断在词中间）。建议 uv run --with jieba 运行。')


def split_title(t, max_line, words=True):
    """按每行最多 max_line 字断行：只断在词与词之间（jieba 分词），优先断在「的」之后、
    「与」「和」「之」之前，其次两行字数接近。"""
    n = len(t)
    if n <= max_line:
        return [t]
    cuts = None
    if jieba and words:
        cuts, pos = set(), 0
        for w in jieba.lcut(t):
            pos += len(w)
            cuts.add(pos)
    best, score = None, None
    for i in range(1, n):
        if cuts is not None and i not in cuts:
            continue
        a, b = t[:i], t[i:]
        if len(a) > max_line or len(b) > max_line or min(len(a), len(b)) < 2:
            continue
        s = abs(len(a) - len(b)) - (3 if t[i - 1] == '的' or t[i] in '与和之' else 0) + (6 if t[i] == '的' else 0)
        if score is None or s < score:
            best, score = [a, b], s
    if best is None and cuts is not None:
        return split_title(t, max_line, words=False)
    return best or [t[:(n + 1) // 2], t[(n + 1) // 2:]]


def fit(lines, width, max_size, ls=0.0):
    n = max(len(l) for l in lines)
    return min(max_size, width / (n * (1 + ls)))


def block_h(k, size, lh=1.12):
    return k * size * lh + 0.22 * size + 16 + 27


def hblock(lines, meta, *, family, weight=900, color, size, x=40, y=None, bottom=None, width=W - 80,
           align='left', lh=1.12, ls=0.0, rule=None, meta_color=None, title_css='', meta_css=''):
    """横排片名块：片名若干行 + 色条 + 「年份 · 类型」，流式排在一个容器里。"""
    pos = f'top:{y:.0f}px;' if y is not None else f'bottom:{bottom:.0f}px;'
    t = '<br>'.join(esc(l) for l in lines)
    rule_html = (f'<div style="width:44px;height:4px;background:{rule};margin:{0.22 * size:.0f}px '
                 f'{"auto" if align == "center" else "0"} 12px"></div>') if rule else \
        f'<div style="height:{0.18 * size:.0f}px"></div>'
    return (f'<div class="blk" style="left:{x}px;{pos}width:{width}px;text-align:{align}">'
            f'<div style="font-family:{family};font-weight:{weight};font-size:{size:.1f}px;line-height:{lh};'
            f'letter-spacing:{ls}em;color:{color};{title_css}">{t}</div>{rule_html}'
            f'<div class="meta" style="color:{meta_color or color};{meta_css}">{esc(meta)}</div></div>')


def vblock(lines, *, family, weight=400, color, size, right, top, lh=1.15, stagger=0.0, css=''):
    """竖排片名：每行一列，从右往左；stagger 让后一列错落下移（以字号为单位）。"""
    cols = ''.join(f'<div style="padding-top:{i * stagger * size:.0f}px">{esc(l)}</div>' for i, l in enumerate(lines))
    return (f'<div class="vt" style="right:{right}px;top:{top}px;font-family:{family};font-weight:{weight};'
            f'font-size:{size:.1f}px;line-height:{lh};color:{color};{css}">{cols}</div>')


def vfit(lines, height, width, max_size, stagger=0.0, lh=1.15):
    n = max(len(l) for l in lines)
    k = len(lines)
    return min(max_size, height / (n + stagger * (k - 1)), width / (k * lh))


def meta_div(meta, color, css):
    return f'<div class="meta abs" style="color:{color};{css}">{esc(meta)}</div>'


# ---------- 风格 A：几何 ----------
# 图形画在 500×420 的框里，再缩放放进片名块让出的区域。

A_PAL = {
    '剧情': [('#DCE3D5', '#23332B', '#C9893A'), ('#E8DDCF', '#3A2E28', '#B5562E'), ('#D6DEE6', '#1F2D3A', '#D9A441')],
    '喜剧': [('#FFD23F', '#1B1B1B', '#EE4266'), ('#7FD8BE', '#1B1B1B', '#FF6B6B'), ('#FFB347', '#2B2B2B', '#3D5AFE')],
    '动作': [('#1A1A1A', '#F5F5F5', '#FF5A1F'), ('#0F1C2E', '#F2F2F2', '#F2B134'), ('#2A1A1A', '#F5EDE6', '#E63946')],
    '爱情': [('#F7E8D8', '#3B2A2A', '#F08A3C'), ('#FCE4EC', '#4A2C3A', '#E86A92'), ('#EAF2F8', '#2C3E50', '#F4A261')],
    '科幻': [('#0E1A3B', '#F3EFE6', '#FF6B4A'), ('#101820', '#E8F1F2', '#2EC4B6'), ('#1B0F2E', '#F1E9FF', '#FF9F1C')],
    '悬疑': [('#121417', '#ECE8DF', '#E9C46A'), ('#0D1B1E', '#E0E6E3', '#9AD1D4'), ('#1A1423', '#EAE6F0', '#C9A227')],
    '犯罪': [('#15171C', '#EDEDED', '#E63946'), ('#1E2A2F', '#E8E6E3', '#F2C14E'), ('#2B2D42', '#EDF2F4', '#EF233C')],
    '冒险': [('#F4E3C1', '#3D2B1F', '#D1495B'), ('#DDEBD9', '#22333B', '#E07A5F'), ('#F2D7B6', '#2F3E46', '#2A9D8F')],
    '动画': [('#8FD3F4', '#13315C', '#FFFFFF'), ('#FFE29A', '#3A2E5C', '#FFFFFF'), ('#B8E0D2', '#234E52', '#FFFFFF')],
    '家庭': [('#FFF1E0', '#4A3426', '#F28F3B'), ('#EAF4E4', '#2F4A3A', '#F2A541'), ('#FDE8E4', '#5A3A3A', '#E07A5F')],
    '奇幻': [('#2A1B4D', '#F6E7C1', '#F6C453'), ('#0F2A3F', '#E6F4F1', '#9EE6CF'), ('#3A1F3D', '#F8E1EC', '#F7B2D9')],
    '历史': [('#E9E2D0', '#2C2A26', '#B23A2E'), ('#E4E0D5', '#2B2B2B', '#8C2F39'), ('#EFE6D2', '#3A3226', '#A23E48')],
    '音乐': [('#111111', '#F5F5F5', '#E63946'), ('#1D3557', '#F1FAEE', '#F4A261'), ('#2D1E2F', '#F7F3E3', '#FFB703')],
    '纪录片': [('#EFEBE3', '#1F3A3D', '#3D8A8A'), ('#EEF1E6', '#2F3B2A', '#6A8D3A'), ('#E8EEF2', '#223344', '#4A7FA7')],
}


def a_drama(r, bg, fg, ac):
    x0, y0, w, h = 120, 30, 260, 330
    sx = x0 + r.uniform(70, 190)
    return (f'<clipPath id="win"><rect x="{x0}" y="{y0}" width="{w}" height="{h}"/></clipPath>'
            f'<g clip-path="url(#win)"><rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="{mix(bg, "#FFFFFF", .5)}"/>'
            f'<circle cx="{sx:.0f}" cy="{y0 + h * .64:.0f}" r="{h * .21:.0f}" fill="{ac}"/>'
            f'<rect x="{x0}" y="{y0 + h * .7:.0f}" width="{w}" height="{h}" fill="{mix(bg, fg, .3)}"/>'
            f'<rect x="{x0}" y="{y0 + h * .8:.0f}" width="{w}" height="{h}" fill="{mix(bg, fg, .45)}"/></g>'
            f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="none" stroke="{fg}" stroke-width="9"/>'
            f'<line x1="{x0 + w / 2}" y1="{y0}" x2="{x0 + w / 2}" y2="{y0 + h}" stroke="{fg}" stroke-width="6"/>'
            f'<line x1="{x0}" y1="{y0 + h * .42:.0f}" x2="{x0 + w}" y2="{y0 + h * .42:.0f}" stroke="{fg}" stroke-width="6"/>'
            f'<rect x="{x0 - 24}" y="{y0 + h}" width="{w + 48}" height="12" fill="{fg}"/>')


def a_comedy(r, bg, fg, ac):
    cols = ['#3BCEAC', '#0EAD69', '#540D6E', '#FFFFFF', ac]
    s = f'<circle cx="{r.uniform(180, 320):.0f}" cy="560" r="230" fill="{ac}"/>'
    for _ in range(20):
        s += f'<circle cx="{r.uniform(20, 480):.0f}" cy="{r.uniform(60, 400):.0f}" r="{r.choice([6, 9, 12, 18, 24])}" fill="{r.choice(cols)}"/>'
    zz = ' '.join(f'{40 + i * 35},{30 + (14 if i % 2 else -14)}' for i in range(13))
    return s + f'<polyline points="{zz}" fill="none" stroke="{fg}" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"/>'


def a_action(r, bg, fg, ac):
    s = f'<g transform="rotate({r.uniform(-30, -18):.0f} 250 150)">'
    for i, (c, hh) in enumerate([(ac, 46), (fg, 10), (ac, 18), (mix(ac, '#2E86AB', .8), 30)]):
        s += f'<rect x="-300" y="{60 + i * 62}" width="1100" height="{hh}" fill="{c}"/>'
    s += '</g>'
    cols = [ac, '#2E86AB', fg, '#8A8A8A']
    for row in range(3):
        for col in range(3):
            if row == 0 and col == 0:
                continue
            x, y = 210 + col * 96, 290 + row * 50
            s += f'<rect x="{x}" y="{y}" width="90" height="44" fill="{r.choice(cols)}"/>'
            s += ''.join(f'<line x1="{x + k}" y1="{y + 4}" x2="{x + k}" y2="{y + 40}" stroke="#000" stroke-opacity=".22" stroke-width="2"/>' for k in range(8, 90, 10))
    return s


def a_romance(r, bg, fg, ac):
    dx = r.uniform(-30, 30)
    return (f'<circle cx="{190 + dx:.0f}" cy="210" r="130" fill="{ac}" style="mix-blend-mode:multiply"/>'
            f'<circle cx="{305 + dx:.0f}" cy="170" r="117" fill="{mix(ac, "#E86A7A", .7)}" style="mix-blend-mode:multiply"/>'
            f'<line x1="40" y1="380" x2="460" y2="380" stroke="{fg}" stroke-width="2"/>')


def a_scifi(r, bg, fg, ac):
    cx, cy = 320 + r.uniform(-40, 30), 250
    s = '<clipPath id="box"><rect width="500" height="430"/></clipPath><g clip-path="url(#box)">'
    for i, rad in enumerate([78, 128, 182, 240, 300]):
        s += f'<circle cx="{cx:.0f}" cy="{cy}" r="{rad}" fill="none" stroke="{fg}" stroke-opacity="{.45 - .07 * i:.2f}" stroke-width="1.5"/>'
        a = r.uniform(.15 * math.pi, .85 * math.pi) + (math.pi if r.random() < .4 else 0)
        s += f'<circle cx="{cx + rad * math.cos(a):.1f}" cy="{cy + rad * math.sin(a):.1f}" r="{r.choice([4, 6, 9])}" fill="{fg}"/>'
    s += f'<circle cx="{cx:.0f}" cy="{cy}" r="56" fill="{ac}"/></g>'
    pts = ' '.join(f'{x},{14 + 16 * math.sin(x / 9) * math.exp(-((x - 250) / 120) ** 2):.1f}' for x in range(40, 461, 3))
    return s + f'<polyline points="{pts}" fill="none" stroke="{ac}" stroke-width="2.5"/>'


def a_mystery(r, bg, fg, ac):
    lx = 300 + r.uniform(-60, 40)
    return (f'<polygon points="{lx + 15:.0f},62 -40,{r.uniform(-60, -20):.0f} -40,{r.uniform(150, 190):.0f}" fill="{ac}" fill-opacity="0.2"/>'
            f'<circle cx="{lx + 15:.0f}" cy="62" r="120" fill="none" stroke="{fg}" stroke-opacity=".14" stroke-width="1.5"/>'
            f'<polygon points="{lx + 2:.0f},80 {lx + 28:.0f},80 {lx + 36:.0f},400 {lx - 6:.0f},400" fill="{fg}"/>'
            f'<rect x="{lx - 4:.0f}" y="50" width="38" height="28" fill="{ac}"/>'
            f'<rect x="{lx - 10:.0f}" y="40" width="50" height="10" fill="{fg}"/>'
            f'<rect x="{lx - 10:.0f}" y="76" width="50" height="6" fill="{fg}"/>'
            f'<line x1="0" y1="400" x2="500" y2="400" stroke="{fg}" stroke-width="2"/>')


def a_crime(r, bg, fg, ac):
    cx, cy = 230 + r.uniform(-30, 30), 200
    s = ''
    for i in range(11):
        rx, ry = 24 + i * 13, 32 + i * 15
        s += (f'<ellipse cx="{cx + i * 1.5:.1f}" cy="{cy - i * 1.2:.1f}" rx="{rx}" ry="{ry}" fill="none" stroke="{fg}" '
              f'stroke-opacity=".5" stroke-width="3" stroke-dasharray="{r.randint(40, 90)} {r.randint(6, 14)}"/>')
    mx, my = cx + 70, cy + 40
    s += (f'<circle cx="{mx:.0f}" cy="{my:.0f}" r="70" fill="{mix(bg, fg, .12)}" fill-opacity=".55" stroke="{ac}" stroke-width="12"/>'
          f'<line x1="{mx + 50:.0f}" y1="{my + 50:.0f}" x2="{mx + 125:.0f}" y2="{my + 125:.0f}" stroke="{ac}" stroke-width="20" stroke-linecap="round"/>')
    band = '<g transform="rotate(-12 250 380)"><rect x="-60" y="360" width="620" height="34" fill="#F2C14E"/>'
    band += ''.join(f'<polygon points="{x},360 {x + 22},360 {x + 6},394 {x - 16},394" fill="#1B1B1B"/>' for x in range(-40, 580, 44))
    return s + band + '</g>'


def a_adventure(r, bg, fg, ac):
    s = ''
    peaks = [(r.uniform(60, 140), r.uniform(150, 220)), (r.uniform(220, 300), r.uniform(80, 140)), (r.uniform(360, 450), r.uniform(160, 230))]
    for k, (px, py) in enumerate(peaks):
        c = mix(fg, bg, .25 + .2 * k)
        s += f'<polygon points="{px - 150:.0f},420 {px:.0f},{py:.0f} {px + 150:.0f},420" fill="{c}"/>'
        s += f'<polygon points="{px - 34:.0f},{py + 50:.0f} {px:.0f},{py:.0f} {px + 34:.0f},{py + 50:.0f} {px + 12:.0f},{py + 40:.0f} {px - 8:.0f},{py + 56:.0f}" fill="{bg}"/>'
    cx, cy = 400, 70
    s += f'<circle cx="{cx}" cy="{cy}" r="46" fill="none" stroke="{ac}" stroke-width="3"/>' + sparkle(cx, cy, 40, ac)
    s += f'<path d="M40,410 C120,330 90,300 170,300 S260,250 300,{peaks[1][1] + 30:.0f}" fill="none" stroke="{ac}" stroke-width="3" stroke-dasharray="9 8"/>'
    return s


def a_animation(r, bg, fg, ac):
    s = cloud(120, 190, 58, ac) + cloud(390, 370, 46, ac, .85) + cloud(400, 40, 28, ac, .7)
    s += (f'<path d="M60,410 C140,310 120,250 220,250 S320,220 360,{120 + r.uniform(-20, 20):.0f}" fill="none" stroke="{fg}" '
          f'stroke-width="3" stroke-dasharray="10 9" stroke-linecap="round"/>')
    return s + plane(410, 100, 1.1, -28, line=fg, lw=3)


def a_family(r, bg, fg, ac):
    hx = 250 + r.uniform(-50, 50)
    s = (f'<circle cx="{r.choice([90, 410]):.0f}" cy="70" r="44" fill="{ac}"/>'
         f'<rect x="0" y="390" width="500" height="30" fill="{mix(bg, fg, .25)}"/>'
         f'<rect x="{hx - 110:.0f}" y="220" width="220" height="170" fill="{fg}"/>'
         f'<polygon points="{hx - 135:.0f},225 {hx:.0f},110 {hx + 135:.0f},225" fill="{ac}"/>'
         f'<rect x="{hx - 22:.0f}" y="300" width="44" height="90" fill="{bg}"/>')
    for wx in (hx - 80, hx + 42):
        s += f'<rect x="{wx:.0f}" y="255" width="38" height="38" fill="{mix(ac, "#FFFFFF", .55)}"/>'
    tx = hx + r.choice([-190, 180])
    s += (f'<rect x="{tx - 6:.0f}" y="300" width="12" height="90" fill="{fg}"/>'
          f'<circle cx="{tx:.0f}" cy="280" r="46" fill="{mix(fg, "#6A994E", .7)}"/>')
    return s


def a_fantasy(r, bg, fg, ac):
    # 满月加光环；不用新月，避免与星月图案联想
    s = (f'<circle cx="250" cy="160" r="150" fill="{ac}" opacity=".12"/><circle cx="250" cy="160" r="128" fill="{ac}" opacity=".18"/>'
         f'<circle cx="250" cy="160" r="104" fill="{ac}"/>')
    for rad in (170, 215):
        s += f'<path d="M{250 - rad},410 A{rad},{rad} 0 0 1 {250 + rad},410" fill="none" stroke="{fg}" stroke-opacity=".35" stroke-width="1.5"/>'
    for _ in range(14):
        s += sparkle(r.uniform(30, 470), r.uniform(10, 400), r.choice([5, 7, 10, 14]), fg, r.uniform(.5, 1))
    return s


def a_history(r, bg, fg, ac):
    vc = r.choice(['#86AE9E', '#8FA9C4', '#C9B27C'])
    return (f'<circle cx="270" cy="250" r="200" fill="none" stroke="{fg}" stroke-opacity=".12" stroke-width="1.5"/>'
            f'<rect x="0" y="392" width="500" height="14" fill="{fg}"/><rect x="0" y="412" width="500" height="4" fill="{fg}"/>'
            + vase(270 + r.uniform(-30, 30), 80, 1.0, vc, '#F2F4EE')
            + f'<rect x="{r.choice([60, 400])}" y="330" width="40" height="40" fill="{ac}"/>')


def a_music(r, bg, fg, ac):
    cx, cy = 250 + r.uniform(-60, 60), 170
    s = f'<circle cx="{cx:.0f}" cy="{cy}" r="150" fill="{mix(bg, "#000000", .3)}" stroke="{fg}" stroke-opacity=".2"/>'
    for k in range(9):
        s += f'<circle cx="{cx:.0f}" cy="{cy}" r="{60 + k * 10}" fill="none" stroke="{fg}" stroke-opacity=".12" stroke-width="1.5"/>'
    s += f'<circle cx="{cx:.0f}" cy="{cy}" r="48" fill="{ac}"/><circle cx="{cx:.0f}" cy="{cy}" r="6" fill="{bg}"/>'
    for i in range(16):
        hh = r.uniform(18, 90)
        s += f'<rect x="{42 + i * 27}" y="{410 - hh:.0f}" width="17" height="{hh:.0f}" fill="{ac if i % 3 == 0 else fg}" opacity="{.9 if i % 3 == 0 else .7}"/>'
    return s


def a_documentary(r, bg, fg, ac):
    s = f'<circle cx="{r.uniform(300, 420):.0f}" cy="34" r="30" fill="none" stroke="{fg}" stroke-width="2"/>'
    ph = r.uniform(0, 6)
    for i in range(16):
        y = 90 + i * 22
        pts = ' '.join(f'{x},{y + 12 * math.sin(x / 70 + ph + i * .35):.1f}' for x in range(-10, 511, 6))
        s += f'<polyline points="{pts}" fill="none" stroke="{mix(ac, fg, i / 15)}" stroke-width="2.2"/>'
    return s


A_FUN = {'剧情': a_drama, '喜剧': a_comedy, '动作': a_action, '爱情': a_romance, '科幻': a_scifi, '悬疑': a_mystery,
         '犯罪': a_crime, '冒险': a_adventure, '动画': a_animation, '家庭': a_family, '奇幻': a_fantasy,
         '历史': a_history, '音乐': a_music, '纪录片': a_documentary}
A_BLEED = {'喜剧', '动作', '纪录片'}   # 图形会铺到画面底边，片名固定放上方


def style_a(r, g, title, meta):
    bg, fg, ac = r.choice(A_PAL[g])
    pos = 'top' if g in A_BLEED or r.random() < .65 else 'bottom'
    L = split_title(title, 5)
    size = fit(L, 420, 140 if len(L) == 1 else 100)
    bh = block_h(len(L), size)
    if pos == 'top':
        top, bot = 52 + bh + 30, 712
        blk = hblock(L, meta, family=SANS, color=fg, size=size, y=52, rule=ac)
    else:
        top, bot = 40, H - 56 - bh - 30
        blk = hblock(L, meta, family=SANS, color=fg, size=size, bottom=56, rule=ac)
    h = bot - top
    s = min(1.0, h / 420)
    tx, ty = (W - 500 * s) / 2, top + (h - 420 * s) / 2 if pos == 'bottom' else top
    art = A_FUN[g](r, bg, fg, ac)
    clip = '' if g in A_BLEED else f' clip-path="url(#region)"'
    defs = f'<clipPath id="region"><rect x="0" y="{top - 20:.0f}" width="{W}" height="{h + 40:.0f}"/></clipPath>'
    return bg, defs + f'<g{clip}><g transform="translate({tx:.1f},{ty:.1f}) scale({s:.3f})">{art}</g></g>', blk, fg


# ---------- 风格 B：字体主导 ----------

def b_vertical(r, title, meta, *, family, weight, color, mcolor, max_size, right, top=70, height=600, width=300, css='',
               meta_css='left:44px;bottom:56px;'):
    L = split_title(title, 4 if len(title) > 5 else 5)
    stagger = .6 if len(L) > 1 else 0
    size = vfit(L, height, width, max_size, stagger)
    return vblock(L, family=family, weight=weight, color=color, size=size, right=right, top=top, stagger=stagger,
                  css=css) + meta_div(meta, mcolor, meta_css), size, L


def b_drama(r, title, meta):
    bg = r.choice(['#ECE4D6', '#E3E7E0', '#EFE3DC'])
    fg, ac = '#2A2622', r.choice(['#B5713A', '#8C3B2E', '#3E6C5A'])
    s = grain(r.randint(1, 999)) + f'<line x1="78" y1="70" x2="78" y2="680" stroke="{fg}" stroke-opacity=".45"/>'
    s += f'<circle cx="78" cy="{r.uniform(380, 520):.0f}" r="13" fill="{ac}"/>'
    t, _, _ = b_vertical(r, title, meta, family=SERIF, weight=900, color=fg, mcolor=fg, max_size=132, right=58,
                         meta_css='left:104px;bottom:66px;')
    return bg, s, t, fg


def b_comedy(r, title, meta):
    bg = r.choice(['#FF6B6B', '#4ECDC4', '#FFB703'])
    cols = ['#FFE66D', '#1A535C', '#FFFFFF', '#FF6B6B', '#4ECDC4']
    s = ''
    for _ in range(46):
        x, y, c = r.uniform(0, W), r.uniform(0, H), r.choice([c for c in cols if c != bg])
        if r.random() < .5:
            s += f'<rect x="{x:.0f}" y="{y:.0f}" width="16" height="7" rx="2" fill="{c}" transform="rotate({r.uniform(0, 180):.0f} {x:.0f} {y:.0f})"/>'
        else:
            s += f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r.choice([4, 6, 8])}" fill="{c}"/>'
    L = split_title(title, 5)
    size = fit(L, 430, 140)
    lines = []
    for li, l in enumerate(L):
        lines.append(''.join(f'<span style="display:inline-block;transform:rotate({r.uniform(-8, 8):.0f}deg);'
                             f'color:{["#FFFFFF", "#FFE66D"][(i + li) % 2]}">{esc(ch)}</span>' for i, ch in enumerate(l)))
    t = (f'<div class="blk" style="left:35px;top:{170 if len(L) < 3 else 110}px;width:430px;text-align:center;font-family:KL;'
         f'font-size:{size:.0f}px;line-height:1.15;text-shadow:6px 6px 0 #1A535C">{"<br>".join(lines)}</div>')
    t += meta_div(meta, '#FFFFFF', f'left:0;width:{W}px;text-align:center;bottom:110px;font-size:20px;text-shadow:2px 2px 0 #1A535C')
    return bg, s, t, '#FFFFFF'


def b_action(r, title, meta):
    bg, fg = '#121212', '#F5F5F5'
    ac = r.choice(['#FF5A1F', '#F2B134', '#E63946'])
    a = r.uniform(140, 190)
    s = (f'<polygon points="0,{370 + a * .3:.0f} 500,{220 + a * .3:.0f} 500,{400 + a * .3:.0f} 0,{550 + a * .3:.0f}" fill="{ac}"/>'
         f'<line x1="0" y1="{580 + a * .3:.0f}" x2="500" y2="{430 + a * .3:.0f}" stroke="{fg}" stroke-width="3"/>')
    L = split_title(title, 5)
    size = fit(L, 410, 205)
    t = (f'<div class="blk" style="left:44px;top:150px;font-family:{SANS};font-weight:900;font-size:{size:.0f}px;'
         f'line-height:1.0;letter-spacing:-0.02em;color:{fg};transform:skewX(-9deg);transform-origin:left bottom">'
         f'{"<br>".join(esc(l) for l in L)}</div>')
    t += f'<div class="abs" style="left:44px;bottom:96px;width:44px;height:4px;background:{ac}"></div>'
    return bg, s, t + meta_div(meta, fg, 'left:44px;bottom:56px;'), fg


def b_romance(r, title, meta):
    top, bottom, dot = r.choice([('#FDE6CF', '#F6B1A6', '#F79D5C'), ('#E8F0FB', '#F9C9D4', '#F28FA6'), ('#FFF4D6', '#F7C6A3', '#F2A65A')])
    bg = f'linear-gradient(180deg,{top} 0%,{bottom} 100%)'
    s = ('<filter id="bl"><feGaussianBlur stdDeviation="38"/></filter>'
         f'<circle cx="{r.uniform(140, 240):.0f}" cy="{r.uniform(360, 480):.0f}" r="150" fill="{dot}" filter="url(#bl)" opacity=".9"/>'
         f'<circle cx="128" cy="{r.uniform(160, 260):.0f}" r="12" fill="{dot}"/>')
    t, _, _ = b_vertical(r, title, meta, family='WK', weight=400, color='#5B2A2E', mcolor='#5B2A2E', max_size=120, right=70,
                         top=80, width=280, meta_css='left:48px;bottom:60px;')
    return bg, s, t, '#5B2A2E'


def b_scifi(r, title, meta):
    c1, c2 = r.choice([('#5EF2FF', '#9B5CFF'), ('#7CFFB2', '#2EC4B6'), ('#FFB86B', '#FF5E8A')])
    bg = '#05070F'
    s = f'<rect x="24" y="24" width="{W - 48}" height="{H - 48}" fill="none" stroke="{c1}" stroke-opacity=".35"/>'
    for x, y in [(24, 24), (W - 24, 24), (24, H - 24), (W - 24, H - 24)]:
        s += f'<circle cx="{x}" cy="{y}" r="3" fill="{c1}"/>'
    for i in range(9):
        for j in range(5):
            s += f'<circle cx="{70 + i * 45}" cy="{560 + j * 26}" r="1.6" fill="{c2}" opacity="{r.uniform(.25, .9):.2f}"/>'
    L = split_title(title, 5)
    size = fit(L, 420, 200, ls=.04)
    t = hblock(L, meta, family='QKHY', weight=400, color=c1, size=size, y=150 if len(L) < 3 else 90, align='center',
               ls=.04, lh=1.05, title_css=f'background:linear-gradient(90deg,{c1},{c2});-webkit-background-clip:text;'
                                          'background-clip:text;color:transparent', rule=c2,
               meta_css='letter-spacing:.32em;font-weight:400')
    t += ('<div class="abs" style="left:0;top:0;width:500px;height:750px;'
          'background:repeating-linear-gradient(0deg,rgba(255,255,255,.035) 0 1px,transparent 1px 4px)"></div>')
    return bg, s, t, c1


def b_mystery(r, title, meta):
    bg, fg = r.choice([('#0B0B0C', '#EDEDED'), ('#0E1418', '#E4ECEF'), ('#14100E', '#EFE7DD')])
    L = split_title(title, 5)
    size = vfit(L, 620, 300, 150, .6 if len(L) > 1 else 0, lh=1.0)
    stagger = .6 if len(L) > 1 else 0
    right = 250 - size * len(L) / 2
    t = vblock(L, family=SERIF, weight=900, color=fg, size=size, right=right, top=64, lh=1.0, stagger=stagger)
    y = 64 + size * min(2, len(L[0]) - 1)
    t += f'<div class="abs" style="left:0;top:{y - 1:.0f}px;width:500px;height:2px;background:#C1121F"></div>'
    return bg, '', t + meta_div(meta, '#9A9A9A', 'left:40px;bottom:52px;'), '#9A9A9A'


def b_crime(r, title, meta):
    bg, fg = r.choice([('#101114', '#F2F2F2'), ('#1C1F26', '#F4F1EA')])
    tape = r.choice(['#F2C14E', '#F4D35E'])
    y = r.uniform(430, 520)
    s = f'<g transform="rotate({r.uniform(-14, -6):.1f} 250 {y:.0f})"><rect x="-80" y="{y:.0f}" width="660" height="46" fill="{tape}"/>'
    s += ''.join(f'<polygon points="{x},{y:.0f} {x + 28},{y:.0f} {x + 8},{y + 46:.0f} {x - 20},{y + 46:.0f}" fill="#111"/>' for x in range(-60, 600, 56))
    s += '</g>'
    for i in range(6):
        s += f'<ellipse cx="400" cy="650" rx="{20 + i * 12}" ry="{28 + i * 14}" fill="none" stroke="{fg}" stroke-opacity=".12" stroke-width="3"/>'
    L = split_title(title, 5)
    size = fit(L, 420, 160)
    t = hblock(L, meta, family=SERIF, color=fg, size=size, y=120, lh=1.05, rule='#E63946')
    return bg, s, t, fg


def b_adventure(r, title, meta):
    bg = r.choice(['#F2E3C6', '#E4EFE7', '#F6E0C8'])
    fg, ac = '#2E2A24', r.choice(['#C8553D', '#2A9D8F', '#E09F3E'])
    s = grain(r.randint(1, 999), .2)
    s += f'<circle cx="400" cy="120" r="54" fill="none" stroke="{ac}" stroke-width="3"/>' + sparkle(400, 120, 46, ac)
    s += (f'<path d="M40,700 C120,620 90,590 180,580 S300,540 330,480 S420,420 440,{r.uniform(380, 420):.0f}" fill="none" '
          f'stroke="{ac}" stroke-width="4" stroke-dasharray="11 9" stroke-linecap="round"/>')
    for k in range(3):
        px = 60 + k * 150 + r.uniform(-20, 20)
        s += f'<polygon points="{px - 60:.0f},722 {px:.0f},{650 - r.uniform(0, 40):.0f} {px + 60:.0f},722" fill="{mix(fg, bg, .55)}"/>'
    L = split_title(title, 5)
    size = fit(L, 420, 150)
    t = hblock(L, meta, family='XW', weight=400, color=fg, size=size, y=170, lh=1.1, rule=ac)
    return bg, s, t, fg


def b_animation(r, title, meta):
    bg, ink = r.choice([('#7EC8E3', '#13315C'), ('#FFD6A5', '#5A3E85'), ('#B9FBC0', '#22577A')])
    s = cloud(110, 130, 42, '#FFFFFF', .9) + cloud(400, 600, 56, '#FFFFFF', .9) + cloud(380, 110, 26, '#FFFFFF', .7)
    s += '<path d="M80,650 C150,600 190,690 250,640" fill="none" stroke="#FFFFFF" stroke-width="4" stroke-dasharray="9 8" stroke-linecap="round"/>'
    s += plane(300, 618, .62, -20, line=ink, lw=4)
    L = split_title(title, 5)
    size = fit(L, 430, 130)
    t = (f'<div class="blk" style="left:35px;top:{230 if len(L) < 3 else 170}px;width:430px;text-align:center;font-family:KL;'
         f'font-size:{size:.0f}px;line-height:1.18;color:#FFFFFF;paint-order:stroke fill;-webkit-text-stroke:14px {ink}">'
         f'{"<br>".join(esc(l) for l in L)}</div>')
    t += meta_div(meta, ink, f'left:0;width:{W}px;text-align:center;top:190px;font-size:20px')
    return bg, s, t, ink


def b_family(r, title, meta):
    bg = r.choice(['#FFF3E2', '#F1F6EC', '#FDEDEC'])
    fg, ac = '#4A3426', r.choice(['#F28F3B', '#E07A5F', '#6A994E'])
    hx = r.uniform(140, 360)
    s = (f'<rect x="{hx - 48:.0f}" y="560" width="96" height="80" fill="none" stroke="{fg}" stroke-width="4"/>'
         f'<polyline points="{hx - 62:.0f},566 {hx:.0f},510 {hx + 62:.0f},566" fill="none" stroke="{fg}" stroke-width="4" stroke-linejoin="round"/>'
         f'<rect x="{hx - 14:.0f}" y="598" width="28" height="42" fill="{ac}"/>'
         f'<line x1="40" y1="640" x2="460" y2="640" stroke="{fg}" stroke-width="2" stroke-dasharray="2 8" stroke-linecap="round"/>'
         f'<circle cx="{r.choice([90, 410])}" cy="140" r="34" fill="{ac}" opacity=".85"/>')
    L = split_title(title, 5)
    size = fit(L, 420, 120)
    t = hblock(L, meta, family='WK', weight=400, color=fg, size=size, y=200, align='center', lh=1.2, rule=ac)
    return bg, s, t, fg


def b_fantasy(r, title, meta):
    c = r.choice([('#2A3A7A', '#141A45', '#0A0E2A', '#FBE7A1', '#F3A469'), ('#1F4E5F', '#10303B', '#06161C', '#CFF5E7', '#7FD8BE'),
                  ('#4A2A6B', '#2A1640', '#140A20', '#FCD5EC', '#F7A1C4')])
    bg = f'radial-gradient(circle at 50% 38%,{c[0]} 0%,{c[1]} 45%,{c[2]} 80%)'
    s = ''.join(sparkle(r.uniform(20, 480), r.uniform(20, 730), r.choice([3, 4, 6, 9]), c[3], r.uniform(.4, .95)) for _ in range(26))
    t, _, _ = b_vertical(r, title, meta, family='ZMX', weight=400, color=c[3], mcolor=c[3], max_size=140, right=175, top=56,
                         height=620, width=300,
                         css=f'background:linear-gradient(180deg,{c[3]},{c[4]});-webkit-background-clip:text;'
                             f'background-clip:text;color:transparent;filter:drop-shadow(0 0 16px rgba(255,240,200,.35))',
                         meta_css='left:40px;bottom:52px;')
    return bg, s, t, c[3]


def b_history(r, title, meta):
    bg = r.choice(['#F1EADB', '#EEE6D6', '#F3EDE2'])
    wash = r.choice(['#9CBFA7', '#A9B8C9', '#D2B48C'])
    s = ('<filter id="bl"><feGaussianBlur stdDeviation="34"/></filter>'
         f'<circle cx="{r.uniform(220, 300):.0f}" cy="360" r="170" fill="{wash}" opacity=".4" filter="url(#bl)"/>' + grain(r.randint(1, 999), .22))
    t, size, L = b_vertical(r, title, meta, family='MSZ', weight=400, color='#1E1E1E', mcolor='#4A4038', max_size=190,
                            right=150, top=72, height=600, width=240, meta_css='left:40px;bottom:52px;')
    sy = min(72 + size * max(len(l) for l in L) - 46, 600)
    t += (f'<div class="abs" style="left:{W - 150 - size * len(L) * 1.15 - 56:.0f}px;top:{sy:.0f}px;width:46px;height:46px;'
          'background:#B03A2E;border-radius:4px;box-shadow:inset 0 0 0 4px #B03A2E,inset 0 0 0 6px #F1EADB"></div>')
    return bg, s, t, '#4A4038'


def b_music(r, title, meta):
    bg, fg, ac = r.choice([('#141414', '#F5F5F5', '#E63946'), ('#1D3557', '#F1FAEE', '#F4A261'), ('#2D1E2F', '#F7F3E3', '#FFB703')])
    s = ''
    for i in range(18):
        hh = r.uniform(20, 140)
        s += f'<rect x="{40 + i * 24}" y="{690 - hh:.0f}" width="14" height="{hh:.0f}" rx="3" fill="{ac if i % 4 == 0 else fg}" opacity="{.9 if i % 4 == 0 else .55}"/>'
    L = split_title(title, 5)
    size = fit(L, 420, 130)
    lines = []
    for l in L:
        lines.append(''.join(f'<span style="display:inline-block;transform:translateY({12 * math.sin(i * 1.3 + r.uniform(0, 1)):.0f}px)">'
                             f'{esc(ch)}</span>' for i, ch in enumerate(l)))
    t = (f'<div class="blk" style="left:40px;top:150px;width:420px;font-family:{SANS};font-weight:900;font-size:{size:.0f}px;'
         f'line-height:1.15;color:{fg}">{"<br>".join(lines)}</div>')
    t += f'<div class="abs" style="left:40px;top:{150 + size * 1.15 * len(L) + 24:.0f}px;width:44px;height:4px;background:{ac}"></div>'
    t += meta_div(meta, fg, f'left:40px;top:{150 + size * 1.15 * len(L) + 42:.0f}px;')
    return bg, s, t, fg


def b_documentary(r, title, meta):
    bg, fg = r.choice([('#F4F1EA', '#1F3A3D'), ('#EEF2EC', '#263A29'), ('#F1F0EC', '#22313F')])
    cols = r.choice([['#9BC53D', '#3D8A8A', '#E3A72F', '#C9D6DF'], ['#A7C957', '#6A994E', '#BC4749', '#F2E8CF']])
    s = ''.join(f'<rect x="40" y="{560 + i * 26}" width="{420 - r.uniform(0, 160):.0f}" height="16" fill="{c}"/>' for i, c in enumerate(cols))
    L = split_title(title, 5)
    t = hblock(L, meta, family=SANS, weight=300, color=fg, size=fit(L, 420, 106), y=110, lh=1.15)
    return bg, s, t, fg


B_FUN = {'剧情': b_drama, '喜剧': b_comedy, '动作': b_action, '爱情': b_romance, '科幻': b_scifi, '悬疑': b_mystery,
         '犯罪': b_crime, '冒险': b_adventure, '动画': b_animation, '家庭': b_family, '奇幻': b_fantasy,
         '历史': b_history, '音乐': b_music, '纪录片': b_documentary}


def style_b(r, g, title, meta):
    return B_FUN[g](r, title, meta)


# ---------- 风格 C：剪影风景 ----------

def sky(stops):
    st = ''.join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in stops)
    return f'<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">{st}</linearGradient><rect width="{W}" height="{H}" fill="url(#sky)"/>'


def ctitle(title, meta, color, shadow='rgba(0,0,0,.25)', family=SERIF, max_size=104):
    L = split_title(title, 5)
    size = fit(L, 420, max_size if len(L) == 1 else min(max_size, 92))
    return hblock(L, meta, family=family, color=color, size=size, y=46, align='center',
                  title_css=f'text-shadow:0 2px 14px {shadow}', meta_css=f'text-shadow:0 1px 8px {shadow}')


def c_drama(r, title, meta):
    s = sky(r.choice([[(0, '#F7EDD8'), (1, '#E9C48E')], [(0, '#E8EEF0'), (1, '#D9C7A7')]]))
    wall, roof, win = r.choice([('#A9825B', '#7D5B3C', '#F3D9A4'), ('#8C8C7A', '#5E5E52', '#F2E2B8')])
    s += f'<path d="{poly(ridge(r, 520, 10, n=4, rough=.3))}" fill="{mix(wall, "#FFFFFF", .45)}"/>'
    x = -10
    while x < W:
        w, top = r.uniform(60, 110), r.uniform(470, 520)
        s += (f'<rect x="{x:.0f}" y="{top:.0f}" width="{w:.0f}" height="{H}" fill="{wall}"/>'
              f'<polygon points="{x - 8:.0f},{top:.0f} {x + w / 2:.0f},{top - 34:.0f} {x + w + 8:.0f},{top:.0f}" fill="{roof}"/>')
        for wy in range(int(top) + 22, 640, 46):
            s += f'<rect x="{x + w / 2 - 9:.0f}" y="{wy}" width="18" height="24" fill="{win}" opacity=".75"/>'
        x += w + r.uniform(4, 14)
    ink = mix(roof, '#000000', .5)
    s += f'<rect x="0" y="650" width="{W}" height="100" fill="{mix(roof, "#000000", .25)}"/>'
    for px in (90, 410):
        s += f'<rect x="{px - 4}" y="340" width="8" height="320" fill="{ink}"/><rect x="{px - 30}" y="358" width="60" height="6" fill="{ink}"/>'
    for k, dy in enumerate((364, 384)):
        s += f'<path d="M-20,{dy - 6} Q90,{dy + 6} 90,{dy} Q250,{dy + 50 + k * 8} 410,{dy} Q470,{dy + 14} 520,{dy + 4}" fill="none" stroke="{ink}" stroke-width="1.6"/>'
    for bx in r.sample([180, 210, 236, 270, 300, 330], 3):
        by = 364 + 50 * (1 - ((bx - 250) / 160) ** 2) * .5 + 18
        s += f'<ellipse cx="{bx}" cy="{by - 6:.0f}" rx="6" ry="5" fill="{ink}"/><path d="M{bx + 4},{by - 4:.0f} l7,4 l-7,1z" fill="{ink}"/>'
    for tx, ts in ((40, 1.0), (470, .8)):
        s += f'<rect x="{tx - 6}" y="600" width="12" height="80" fill="#2E2418"/>'
        s += ''.join(f'<circle cx="{tx + dx * ts:.0f}" cy="{560 + dy * ts:.0f}" r="{rr * ts:.0f}" fill="#3F5A3C"/>'
                     for dx, dy, rr in ((-40, 10, 46), (0, -20, 58), (42, 8, 44), (10, 30, 40)))
    return '#F7EDD8', s, ctitle(title, meta, '#3A2A1A', 'rgba(255,240,210,.6)'), '#F7EDD8'


def c_comedy(r, title, meta):
    s = sky(r.choice([[(0, '#6FC2FD'), (1, '#D3EEFF')], [(0, '#8EE3EF'), (1, '#F7F7D4')]]))
    sx, sy = r.choice([400, 100]), r.uniform(370, 420)
    s += f'<circle cx="{sx}" cy="{sy:.0f}" r="36" fill="#FFD23F"/>'
    s += ''.join(f'<line x1="{sx + 48 * math.cos(a):.1f}" y1="{sy + 48 * math.sin(a):.1f}" x2="{sx + 64 * math.cos(a):.1f}" '
                 f'y2="{sy + 64 * math.sin(a):.1f}" stroke="#FFD23F" stroke-width="5" stroke-linecap="round"/>' for a in [i * math.pi / 6 for i in range(12)])
    s += cloud(500 - sx + r.uniform(-20, 20), 410, 40, '#FFFFFF') + cloud(255, 440, 22, '#FFFFFF', .9)
    walls = ['#FF8C61', '#F7D06B', '#7BD389', '#6EC1E4', '#F497B6', '#B8A1E3']
    r.shuffle(walls)
    x, i = -20, 0
    ant = r.randint(1, 3)
    while x < W:
        w, top = r.uniform(90, 130), r.uniform(520, 560)
        c = walls[i % len(walls)]
        s += (f'<rect x="{x:.0f}" y="{top:.0f}" width="{w:.0f}" height="{H}" fill="{c}"/>'
              f'<polygon points="{x - 10:.0f},{top:.0f} {x + w / 2:.0f},{top - 46:.0f} {x + w + 10:.0f},{top:.0f}" fill="{mix(c, "#5A2A27", .45)}"/>'
              f'<rect x="{x + 18:.0f}" y="{top + 30:.0f}" width="26" height="30" rx="3" fill="#FFF6D5"/>'
              f'<rect x="{x + w - 44:.0f}" y="{top + 30:.0f}" width="26" height="30" rx="3" fill="#FFF6D5"/>')
        if i == ant:
            ax = x + w / 2
            s += (f'<line x1="{ax:.0f}" y1="{top - 46:.0f}" x2="{ax:.0f}" y2="{top - 110:.0f}" stroke="#333" stroke-width="3"/>'
                  + ''.join(f'<line x1="{ax - k:.0f}" y1="{top - 100 + k:.0f}" x2="{ax + k:.0f}" y2="{top - 100 + k:.0f}" stroke="#333" stroke-width="3"/>' for k in (8, 18, 28)))
        x += w + 6
        i += 1
    s += f'<rect x="0" y="690" width="{W}" height="60" fill="#5FAF5B"/>'
    return '#6FC2FD', s, ctitle(title, meta, '#1B1B1B', 'rgba(255,255,255,.85)', family=SANS), '#333333'


def c_action(r, title, meta):
    s = sky(r.choice([[(0, '#3B0D11'), (.45, '#A4271E'), (.72, '#F2762E'), (.78, '#FDB54A')],
                      [(0, '#0B1D3A'), (.5, '#3E4A89'), (.75, '#E76F51'), (.8, '#F4A261')]]))
    hz = 560
    sx = r.uniform(220, 360)
    s += f'<clipPath id="up"><rect width="{W}" height="{hz}"/></clipPath><circle cx="{sx:.0f}" cy="{hz}" r="120" fill="#FFD27A" opacity=".92" clip-path="url(#up)"/>'
    s += f'<rect x="0" y="{hz}" width="{W}" height="{H - hz}" fill="#1E0B0B"/>'
    for k in range(9):
        w = 150 - k * 14
        s += f'<rect x="{sx - w / 2:.0f}" y="{hz + 8 + k * 14}" width="{w}" height="4" fill="#FFB04A" opacity="{.7 - k * .06:.2f}"/>'
    ink = '#170707'
    for cx, hgt in ((r.uniform(110, 150), r.uniform(140, 165)), (r.uniform(370, 410), r.uniform(115, 140))):
        top = hz - hgt
        s += (f'<rect x="{cx - 34:.0f}" y="{top:.0f}" width="8" height="{hgt:.0f}" fill="{ink}"/><rect x="{cx + 26:.0f}" y="{top:.0f}" width="8" height="{hgt:.0f}" fill="{ink}"/>'
              f'<rect x="{cx - 160:.0f}" y="{top - 6:.0f}" width="250" height="14" fill="{ink}"/>'
              f'<line x1="{cx - 30:.0f}" y1="{top + 8:.0f}" x2="{cx + 30:.0f}" y2="{top + 80:.0f}" stroke="{ink}" stroke-width="4"/>'
              f'<line x1="{cx + 30:.0f}" y1="{top + 8:.0f}" x2="{cx - 30:.0f}" y2="{top + 80:.0f}" stroke="{ink}" stroke-width="4"/>'
              f'<line x1="{cx - 110:.0f}" y1="{top + 8:.0f}" x2="{cx - 110:.0f}" y2="{top + 90:.0f}" stroke="{ink}" stroke-width="2"/>'
              f'<rect x="{cx - 124:.0f}" y="{top + 90:.0f}" width="28" height="16" fill="{ink}"/>')
    for col in range(5):
        for row in range(r.randint(1, 3)):
            s += f'<rect x="{200 + col * 52}" y="{hz - 26 - row * 26}" width="50" height="24" fill="{ink}"/>'
    return '#3B0D11', s, ctitle(title, meta, '#FFF3E6', 'rgba(0,0,0,.5)', family=SANS, max_size=120), '#FFF3E6'


def c_romance(r, title, meta):
    hz = 560
    s = sky(r.choice([[(0, '#E07A8A'), (.45, '#F9B48A'), (.75, '#FFDCA8')], [(0, '#7F7FD5'), (.5, '#E9A6C8'), (.78, '#FFE3C2')]]))
    sx = r.uniform(180, 320)
    s += f'<clipPath id="up"><rect width="{W}" height="{hz}"/></clipPath><circle cx="{sx:.0f}" cy="{hz - 20}" r="86" fill="#FFF1C9" clip-path="url(#up)"/>'
    s += ('<linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#D98A98"/><stop offset=".5" stop-color="#7A5384"/>'
          f'<stop offset="1" stop-color="#3F3157"/></linearGradient><rect x="0" y="{hz}" width="{W}" height="{H - hz}" fill="url(#sea)"/>')
    for k in range(11):
        w = 160 - k * 13 + r.uniform(-10, 10)
        s += f'<rect x="{sx - w / 2:.0f}" y="{hz + 8 + k * 15}" width="{w:.0f}" height="3.5" rx="2" fill="#FFE7C2" opacity="{.75 - k * .055:.2f}"/>'
    for bx, sc in ((r.uniform(60, 140), 1.0), (r.uniform(360, 440), .7)):
        s += (f'<path d="M{bx:.0f},{hz - 3} l{-14 * sc:.1f},0 l{4 * sc:.1f},{6 * sc:.1f} l{22 * sc:.1f},0 l{4 * sc:.1f},{-6 * sc:.1f}z" fill="#5A3A60"/>'
              f'<path d="M{bx:.0f},{hz - 5} l0,{-34 * sc:.1f} l{14 * sc:.1f},{30 * sc:.1f}z" fill="#5A3A60"/>')
    s += ''.join(f'<path d="M{x:.0f},{y:.0f} q6,-6 12,0 q6,-6 12,0" fill="none" stroke="#6B3D55" stroke-width="2"/>'
                 for x, y in ((r.uniform(280, 320), 360), (r.uniform(320, 360), 345)))
    return '#E07A8A', s, ctitle(title, meta, '#FFFFFF', 'rgba(120,40,60,.45)'), '#FFFFFF'


def c_scifi(r, title, meta):
    s = sky(r.choice([[(0, '#140F33'), (.55, '#5B2A5E'), (.82, '#F08A4B')], [(0, '#06141F'), (.55, '#1B4F5C'), (.85, '#7FD1AE')]]))
    for _ in range(70):
        s += f'<circle cx="{r.uniform(0, W):.0f}" cy="{r.uniform(0, 420):.0f}" r="{r.uniform(.6, 1.7):.1f}" fill="#FFFFFF" opacity="{r.uniform(.3, .9):.2f}"/>'
    px, py = r.uniform(300, 380), r.uniform(450, 480)
    s += ('<radialGradient id="pl" cx=".35" cy=".3"><stop offset="0" stop-color="#FFE3BA"/><stop offset="1" stop-color="#D9674F"/></radialGradient>'
          f'<clipPath id="front"><rect x="0" y="{py:.0f}" width="{W}" height="300"/></clipPath>'
          f'<g transform="rotate(-16 {px:.0f} {py:.0f})"><ellipse cx="{px:.0f}" cy="{py:.0f}" rx="150" ry="28" fill="none" stroke="#FFE7C7" stroke-width="4" opacity=".75"/>'
          f'<circle cx="{px:.0f}" cy="{py:.0f}" r="84" fill="url(#pl)"/>'
          f'<ellipse cx="{px:.0f}" cy="{py:.0f}" rx="150" ry="28" fill="none" stroke="#FFE7C7" stroke-width="4" opacity=".95" clip-path="url(#front)"/></g>')
    for k, (y0, amp) in enumerate(((560, 30), (610, 26), (665, 22))):
        s += f'<path d="{hills(r, y0, amp, k=3)}" fill="{mix("#2A1638", "#B4566A", .55 - k * .27)}"/>'
    tx, ty = r.uniform(80, 150), 600
    s += (f'<g stroke="#1C0F26" stroke-width="2.5" fill="none"><path d="M{tx - 22:.0f},{ty} L{tx:.0f},{ty - 170} L{tx + 22:.0f},{ty}"/>'
          + ''.join(f'<line x1="{tx - 22 + k * 22 / 170:.0f}" y1="{ty - k}" x2="{tx + 22 - k * 22 / 170:.0f}" y2="{ty - k}"/>' for k in range(20, 160, 28))
          + f'</g><circle cx="{tx:.0f}" cy="{ty - 176}" r="12" fill="#FF4D4D" opacity=".3"/><circle cx="{tx:.0f}" cy="{ty - 176}" r="4" fill="#FF6B6B"/>')
    return '#140F33', s, ctitle(title, meta, '#FFFFFF', 'rgba(0,0,0,.4)', family=SANS, max_size=120), '#FFFFFF'


def c_mystery(r, title, meta):
    hz = 530
    s = sky(r.choice([[(0, '#06121C'), (.6, '#173444'), (.7, '#24495A')], [(0, '#0E0B16'), (.6, '#2A2340'), (.72, '#3D3458')]]))
    s += f'<rect x="0" y="{hz}" width="{W}" height="{H - hz}" fill="#081720"/>'
    for k in range(8):
        y = hz + 14 + k * 26
        s += f'<line x1="{r.uniform(0, 200):.0f}" y1="{y}" x2="{r.uniform(260, 480):.0f}" y2="{y}" stroke="#2C4F60" stroke-width="1.2" opacity=".6"/>'
    flip = r.random() < .5
    lx, ly = 392, 470
    s += ('<linearGradient id="beam" x1="1" y1="0" x2="0" y2="0"><stop offset="0" stop-color="#FFE8A3" stop-opacity=".6"/>'
          '<stop offset="1" stop-color="#FFE8A3" stop-opacity="0"/></linearGradient>')
    g = f'<polygon points="{lx},{ly - 142} -20,{ly - 230} -20,{ly - 120}" fill="url(#beam)"/>'
    cliff = [(250, H + 10), (268, 560), (300, 530), (330, ly + 6), (440, ly), (520, ly + 10), (520, H + 10)]
    g += '<path d="M' + ' L'.join(f'{x},{y}' for x, y in cliff) + ' Z" fill="#03080C"/>'
    ink = '#03080C'
    g += (f'<polygon points="{lx - 17},{ly} {lx + 17},{ly} {lx + 10},{ly - 124} {lx - 10},{ly - 124}" fill="{ink}"/>'
          f'<rect x="{lx - 16}" y="{ly - 130}" width="32" height="6" fill="{ink}"/>'
          f'<rect x="{lx - 9}" y="{ly - 152}" width="18" height="22" fill="#FFE8A3"/>'
          f'<polygon points="{lx - 13},{ly - 152} {lx + 13},{ly - 152} {lx},{ly - 168}" fill="{ink}"/>')
    s += f'<g transform="translate(500,0) scale(-1,1)">{g}</g>' if flip else g
    for _ in range(170):
        x, y, ln = r.uniform(-40, W), r.uniform(0, H), r.uniform(14, 30)
        s += f'<line x1="{x:.0f}" y1="{y:.0f}" x2="{x + ln * .25:.0f}" y2="{y + ln:.0f}" stroke="#A9C2D2" stroke-opacity="{r.uniform(.12, .32):.2f}" stroke-width="1"/>'
    return '#06121C', s, ctitle(title, meta, '#E8EEF2', 'rgba(0,0,0,.6)'), '#E8EEF2'


def c_crime(r, title, meta):
    s = sky(r.choice([[(0, '#0B1320'), (.7, '#1C2E4A'), (1, '#24344D')], [(0, '#120D12'), (.7, '#2B1E2F'), (1, '#3A2A3B')]]))
    x = -10
    while x < W:
        w, top = r.uniform(50, 95), r.uniform(330, 470)
        c = r.choice(['#0A0F18', '#0E1522', '#111B2B'])
        s += f'<rect x="{x:.0f}" y="{top:.0f}" width="{w:.0f}" height="{H}" fill="{c}"/>'
        for wy in range(int(top) + 14, 610, 22):
            for wx in range(int(x) + 8, int(x + w) - 10, 16):
                if r.random() < .22:
                    s += f'<rect x="{wx}" y="{wy}" width="8" height="10" fill="{r.choice(["#F6D365", "#FDA085", "#E0E7FF"])}" opacity="{r.uniform(.5, .95):.2f}"/>'
        x += w + r.uniform(2, 8)
    s += f'<rect x="0" y="610" width="{W}" height="140" fill="#0A0D14"/>'
    for k in range(10):
        s += f'<rect x="{r.uniform(40, 440):.0f}" y="{620 + k * 12}" width="{r.uniform(20, 70):.0f}" height="3" fill="#F6D365" opacity="{r.uniform(.15, .45):.2f}"/>'
    lx = r.choice([110, 390])
    s += ('<linearGradient id="cone" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFE29A" stop-opacity=".55"/>'
          '<stop offset="1" stop-color="#FFE29A" stop-opacity="0"/></linearGradient>'
          f'<polygon points="{lx - 6},{470} {lx + 6},{470} {lx + 90},{690} {lx - 90},{690}" fill="url(#cone)"/>'
          f'<rect x="{lx - 3}" y="470" width="6" height="210" fill="#05070C"/><rect x="{lx - 14}" y="462" width="28" height="10" rx="4" fill="#05070C"/>'
          f'<circle cx="{lx}" cy="474" r="5" fill="#FFE29A"/>')
    return '#0B1320', s, ctitle(title, meta, '#F2F4F8', 'rgba(0,0,0,.6)', family=SANS, max_size=112), '#F2F4F8'


def c_adventure(r, title, meta):
    if r.random() < .5:   # 雪山与帐篷
        s = sky([(0, '#1E3C72'), (.55, '#6A9AC4'), (.8, '#F6D5A8')])
        for k, (y0, amp, c) in enumerate(((440, 120, '#A7B9D3'), (520, 100, '#6F86A6'), (610, 70, '#3C4E66'))):
            pts = ridge(r, y0, amp, n=5, rough=.6)
            s += f'<path d="{poly(pts)}" fill="{c}"/>'
            if k == 0:
                top = min(pts, key=lambda p: p[1])
                s += f'<polygon points="{top[0] - 40:.0f},{top[1] + 40:.0f} {top[0]:.0f},{top[1]:.0f} {top[0] + 40:.0f},{top[1] + 40:.0f}" fill="#F4F7FB" opacity=".9"/>'
        tx = r.uniform(120, 380)
        s += (f'<polygon points="{tx - 34:.0f},690 {tx:.0f},646 {tx + 34:.0f},690" fill="#E76F51"/>'
              f'<circle cx="{tx + 60:.0f}" cy="686" r="10" fill="#FFB703" opacity=".9"/><circle cx="{tx + 60:.0f}" cy="686" r="22" fill="#FFB703" opacity=".18"/>')
        return '#1E3C72', s, ctitle(title, meta, '#FFFFFF', 'rgba(0,0,0,.4)'), '#FFFFFF'
    s = sky([(0, '#F7B267'), (.6, '#F79D65'), (1, '#F4845F')])     # 沙漠与热气球
    s += f'<circle cx="{r.uniform(120, 380):.0f}" cy="520" r="70" fill="#FFE8B8" opacity=".9"/>'
    for k, (y0, amp, c) in enumerate(((560, 30, '#E29578'), (610, 30, '#C9734F'), (670, 26, '#9C5236'))):
        s += f'<path d="{hills(r, y0, amp, k=3)}" fill="{c}"/>'
    bx, by = r.uniform(300, 400), r.uniform(360, 410)
    s += (f'<path d="M{bx - 40:.0f},{by:.0f} C{bx - 40:.0f},{by - 70:.0f} {bx + 40:.0f},{by - 70:.0f} {bx + 40:.0f},{by:.0f} '
          f'C{bx + 40:.0f},{by + 26:.0f} {bx + 12:.0f},{by + 44:.0f} {bx + 8:.0f},{by + 52:.0f} L{bx - 8:.0f},{by + 52:.0f} '
          f'C{bx - 12:.0f},{by + 44:.0f} {bx - 40:.0f},{by + 26:.0f} {bx - 40:.0f},{by:.0f} Z" fill="#D1495B"/>'
          f'<path d="M{bx:.0f},{by - 52:.0f} C{bx - 14:.0f},{by - 30:.0f} {bx - 14:.0f},{by + 20:.0f} {bx - 4:.0f},{by + 52:.0f} '
          f'L{bx + 4:.0f},{by + 52:.0f} C{bx + 14:.0f},{by + 20:.0f} {bx + 14:.0f},{by - 30:.0f} {bx:.0f},{by - 52:.0f} Z" fill="#EDAE49"/>'
          f'<rect x="{bx - 8:.0f}" y="{by + 60:.0f}" width="16" height="12" fill="#6B4226"/>'
          f'<line x1="{bx - 7:.0f}" y1="{by + 52:.0f}" x2="{bx - 7:.0f}" y2="{by + 60:.0f}" stroke="#6B4226"/>'
          f'<line x1="{bx + 7:.0f}" y1="{by + 52:.0f}" x2="{bx + 7:.0f}" y2="{by + 60:.0f}" stroke="#6B4226"/>')
    return '#F7B267', s, ctitle(title, meta, '#3D1F12', 'rgba(255,230,200,.6)'), '#3D1F12'


def c_animation(r, title, meta):
    s = sky(r.choice([[(0, '#5CBDF0'), (1, '#D6F1FF')], [(0, '#FFB4A2'), (1, '#FFE5D9')]]))
    s += cloud(r.uniform(360, 420), 230, 58, '#FFFFFF') + cloud(r.uniform(90, 140), 330, 44, '#FFFFFF', .95) + cloud(300, 420, 26, '#FFFFFF', .85)
    for k, (y0, c) in enumerate(((560, '#A7D676'), (612, '#6DBE5A'), (668, '#3E9B4F'))):
        s += f'<path d="{hills(r, y0, 26, k=3)}" fill="{c}"/>'
    s += ('<path d="M40,640 C90,560 40,520 120,520 C200,520 170,580 230,560 C290,540 300,470 352,445" fill="none" '
          'stroke="#FFFFFF" stroke-width="4" stroke-dasharray="10 9" stroke-linecap="round"/>')
    s += plane(410, 415, .95, -22, line='#13315C', lw=3)
    return '#5CBDF0', s, ctitle(title, meta, '#13315C', 'rgba(255,255,255,.9)', family=SANS), '#13315C'


def c_family(r, title, meta):
    s = sky(r.choice([[(0, '#FFD6A5'), (.7, '#FFB48F'), (1, '#F28482')], [(0, '#BDE0FE'), (1, '#FFF1D0')]]))
    s += f'<circle cx="{r.uniform(80, 420):.0f}" cy="420" r="44" fill="#FFF3C4" opacity=".9"/>'
    s += f'<path d="{hills(r, 600, 18, k=3)}" fill="#8DB580"/>'
    hx = r.uniform(170, 330)
    wall, roof = r.choice([('#F4E1C1', '#B5523B'), ('#EDE6DB', '#5C6B73')])
    s += (f'<rect x="{hx - 100:.0f}" y="500" width="200" height="140" fill="{wall}"/>'
          f'<polygon points="{hx - 122:.0f},505 {hx:.0f},420 {hx + 122:.0f},505" fill="{roof}"/>'
          f'<rect x="{hx - 18:.0f}" y="575" width="36" height="65" fill="{mix(roof, "#000000", .3)}"/>')
    for wx in (hx - 72, hx + 36):
        s += f'<rect x="{wx:.0f}" y="530" width="36" height="32" fill="#FFE29A"/>'
    ly = 470
    s += f'<path d="M20,{ly} Q{hx - 150:.0f},{ly + 26} {hx - 122:.0f},{ly + 20}" fill="none" stroke="#5A4636" stroke-width="1.5"/>'
    for i, c in enumerate(['#E76F51', '#2A9D8F', '#E9C46A']):
        x = 40 + i * 22
        s += f'<rect x="{x}" y="{ly + 8 + i * 3}" width="16" height="22" fill="{c}"/>'
    tx = hx + r.choice([-170, 170])
    s += (f'<rect x="{tx - 7:.0f}" y="540" width="14" height="100" fill="#5A4636"/>'
          + ''.join(f'<circle cx="{tx + dx:.0f}" cy="{510 + dy}" r="{rr}" fill="#5E8C61"/>' for dx, dy, rr in ((-34, 14, 40), (0, -16, 48), (34, 10, 38))))
    kx, ky = r.uniform(80, 420), r.uniform(320, 380)
    s += (f'<polygon points="{kx:.0f},{ky - 26:.0f} {kx + 18:.0f},{ky:.0f} {kx:.0f},{ky + 26:.0f} {kx - 18:.0f},{ky:.0f}" fill="#E63946"/>'
          f'<path d="M{kx:.0f},{ky + 26:.0f} q10,30 -6,60 q-14,30 4,60" fill="none" stroke="#5A4636" stroke-width="1.2"/>')
    s += f'<rect x="0" y="640" width="{W}" height="110" fill="#6E9A62"/>'
    return '#FFD6A5', s, ctitle(title, meta, '#4A2C21', 'rgba(255,240,220,.7)'), '#4A2C21'


def c_fantasy(r, title, meta):
    s = sky(r.choice([[(0, '#0F0C29'), (.55, '#302B63'), (1, '#4B3F72')], [(0, '#05222B'), (.55, '#0F4C5C'), (1, '#3A7D7C')]]))
    for rr, op in ((205, .05), (170, .08), (145, .12)):
        s += f'<circle cx="250" cy="430" r="{rr}" fill="#F7F0D8" opacity="{op}"/>'
    s += '<circle cx="250" cy="430" r="122" fill="#F7F0D8"/>'
    for _ in range(24):
        s += sparkle(r.uniform(15, 485), r.uniform(240, 640), r.choice([3, 4, 6]), '#FFF4D0', r.uniform(.4, .95))

    def island(cx, cy, w, depth, top, body, far=0.0):
        topc, bodyc = mix(top, '#4B3F72', far), mix(body, '#4B3F72', far)
        pts = [(cx - w / 2, cy)] + [(cx - w / 2 + w * t, cy + depth * (1 - (2 * t - 1) ** 2) * r.uniform(.8, 1.1))
                                    for t in (.15, .3, .45, .5, .6, .75, .9)] + [(cx + w / 2, cy)]
        d = 'M' + ' L'.join(f'{x:.0f},{y:.0f}' for x, y in pts) + ' Z'
        g = f'<path d="{d}" fill="{bodyc}"/><rect x="{cx - w / 2 - 4:.0f}" y="{cy - 9:.0f}" width="{w + 8:.0f}" height="12" rx="6" fill="{topc}"/>'
        for _ in range(int(w / 25)):
            vx = r.uniform(cx - w / 3, cx + w / 3)
            g += f'<line x1="{vx:.0f}" y1="{cy + 10}" x2="{vx:.0f}" y2="{cy + depth * r.uniform(.6, 1.1):.0f}" stroke="{topc}" stroke-width="1.5"/>'
        for _ in range(int(w / 40)):
            tx = r.uniform(cx - w / 2.6, cx + w / 2.6)
            th = r.uniform(18, 34) * w / 200
            g += f'<polygon points="{tx - th / 3:.0f},{cy - 6} {tx:.0f},{cy - 6 - th:.0f} {tx + th / 3:.0f},{cy - 6}" fill="{topc}"/>'
        return g
    s += island(r.uniform(80, 120), 500, 90, 70, '#7FB89A', '#3B2F4A', .45) + island(r.uniform(390, 430), 450, 70, 50, '#7FB89A', '#3B2F4A', .55)
    s += island(r.uniform(240, 300), 600, 220, 130, '#5A8F7B', '#2B2238')
    s += cloud(80, 720, 70, '#8E7DBE', .45) + cloud(420, 730, 80, '#8E7DBE', .45)
    return '#0F0C29', s, ctitle(title, meta, '#F6D68A', 'rgba(0,0,0,.5)'), '#F6D68A'


def c_history(r, title, meta):
    paper = r.choice(['#EFE8D8', '#ECE6DA', '#F2EBDD'])
    s = f'<rect width="{W}" height="{H}" fill="{paper}"/>' + f'<circle cx="{r.uniform(90, 410):.0f}" cy="{r.uniform(330, 370):.0f}" r="38" fill="#D9895B" opacity=".85"/>'
    for k, (y0, amp, c, blur) in enumerate(((440, 70, '#C9C4BA', 3), (505, 80, '#9E9A92', 2), (575, 70, '#6B6964', 1), (650, 50, '#36352F', .5))):
        s += (f'<linearGradient id="m{k}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c}"/>'
              f'<stop offset=".55" stop-color="{c}" stop-opacity=".0"/></linearGradient>'
              f'<filter id="f{k}"><feGaussianBlur stdDeviation="{blur}"/></filter>')
        s += f'<path d="{poly(ridge(r, y0, amp, n=6, rough=.55), bottom=y0 + 260)}" fill="url(#m{k})" filter="url(#f{k})"/>'
    bx, by = r.uniform(100, 400), 690
    s += (f'<path d="M{bx - 30:.0f},{by} Q{bx:.0f},{by + 12} {bx + 30:.0f},{by}" fill="#2B2A26" stroke="#2B2A26" stroke-width="3"/>'
          f'<line x1="{bx + 4:.0f}" y1="{by + 2}" x2="{bx + 4:.0f}" y2="{by - 34}" stroke="#2B2A26" stroke-width="2"/>')
    s += ''.join(f'<line x1="{x}" y1="{y}" x2="{x + w}" y2="{y}" stroke="#6B6964" stroke-width="1.4" opacity=".6"/>'
                 for x, y, w in ((60, 710, 60), (180, 720, 40), (300, 705, 80), (90, 730, 30)))
    s += grain(r.randint(1, 999), .2)
    return paper, s, ctitle(title, meta, '#22201C', 'rgba(239,232,216,.8)'), '#22201C'


def c_music(r, title, meta):
    s = sky(r.choice([[(0, '#0B0B1A'), (1, '#24123A')], [(0, '#0A1628'), (1, '#1E2D4F')]]))
    cols = r.sample(['#FF006E', '#3A86FF', '#FFBE0B', '#8338EC', '#06D6A0'], 3)
    for i, c in enumerate(cols):
        x0 = 80 + i * 170 + r.uniform(-20, 20)
        s += (f'<linearGradient id="b{i}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c}" stop-opacity=".75"/>'
              f'<stop offset="1" stop-color="{c}" stop-opacity="0"/></linearGradient>'
              f'<polygon points="{x0 - 8:.0f},330 {x0 + 8:.0f},330 {250 + (i - 1) * 60 + 70:.0f},600 {250 + (i - 1) * 60 - 70:.0f},600" fill="url(#b{i})" style="mix-blend-mode:screen"/>')
    s += '<rect x="20" y="320" width="460" height="10" fill="#14141F"/>'
    s += ''.join(f'<rect x="{x - 14}" y="322" width="28" height="18" rx="3" fill="#14141F"/>' for x in (80, 250, 420))
    s += '<rect x="30" y="600" width="440" height="24" fill="#1A1A26"/><rect x="0" y="624" width="500" height="126" fill="#0B0B12"/>'
    for sx in (40, 410):
        s += f'<rect x="{sx}" y="520" width="50" height="80" fill="#14141F"/><circle cx="{sx + 25}" cy="545" r="12" fill="#2B2B3A"/><circle cx="{sx + 25}" cy="578" r="16" fill="#2B2B3A"/>'
    mx = r.uniform(220, 280)
    s += f'<line x1="{mx:.0f}" y1="600" x2="{mx:.0f}" y2="520" stroke="#2B2B3A" stroke-width="4"/><circle cx="{mx:.0f}" cy="514" r="8" fill="#3A3A4F"/>'
    for _ in range(30):
        s += f'<circle cx="{r.uniform(0, W):.0f}" cy="{r.uniform(640, 740):.0f}" r="{r.uniform(1, 2.5):.1f}" fill="{r.choice(cols)}" opacity="{r.uniform(.4, .9):.2f}"/>'
    return '#0B0B1A', s, ctitle(title, meta, '#FFFFFF', 'rgba(0,0,0,.6)', family=SANS, max_size=112), '#FFFFFF'


def c_documentary(r, title, meta):
    hz = 470
    s = sky(r.choice([[(0, '#DCE9EC'), (1, '#F7F1E5')], [(0, '#E6E0F0'), (1, '#FBEFE3')]]))
    for k, (y0, c) in enumerate(((hz - 40, '#B4C5CC'), (hz - 5, '#8AA1AB'), (hz + 30, '#5F7D88'))):
        s += f'<path d="{poly(ridge(r, y0, 45 - k * 8, n=6, rough=.5))}" fill="{c}"/>'
        s += f'<rect x="0" y="{y0 + 30}" width="{W}" height="26" fill="#F2F2EE" opacity=".35"/>'
    s += f'<rect x="0" y="{hz + 70}" width="{W}" height="{H}" fill="{r.choice(["#7C9566", "#9AA86C", "#6F8F72"])}"/>'
    left, right = [], []
    ph = r.uniform(0, 3)
    for k in range(13):
        t = k / 12
        y = hz + 70 + t * (H - hz - 60)
        c = 250 + 70 * math.sin(t * 5 + ph) * t
        w = 8 + t * 170
        left.append((c - w / 2, y))
        right.append((c + w / 2, y))
    d = smooth(left, close=False) + ' L' + smooth(list(reversed(right)), close=False)[1:] + ' Z'
    s += ('<linearGradient id="rv" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#E9F1F2"/>'
          '<stop offset="1" stop-color="#9FC3CC"/></linearGradient>' + f'<path d="{d}" fill="url(#rv)"/>')
    bx = r.uniform(120, 340)
    s += ''.join(f'<path d="M{bx + dx:.0f},{y} q5,-5 10,0 q5,-5 10,0" fill="none" stroke="#2F4A4F" stroke-width="1.8"/>'
                 for dx, y in ((0, 372), (26, 360), (50, 378), (120, 350)))
    return '#DCE9EC', s, ctitle(title, meta, '#1F3A3D', 'rgba(255,255,255,.7)'), '#1F3A3D'


# ---------- 风格 C 的补充场景：常见类型各有多套场景，避免同类海报雷同 ----------

def bulbs(x0, x1, y, sag, n, cols, r, glow=True):
    """一串灯泡：悬链线上等距的小圆。"""
    s = f'<path d="M{x0},{y} Q{(x0 + x1) / 2:.0f},{y + 2 * sag:.0f} {x1},{y}" fill="none" stroke="#1A1A1A" stroke-width="1.2"/>'
    for k in range(1, n):
        t = k / n
        x = x0 + (x1 - x0) * t
        yy = y + 4 * sag * t * (1 - t)
        c = r.choice(cols)
        if glow:
            s += f'<circle cx="{x:.1f}" cy="{yy + 5:.1f}" r="9" fill="{c}" opacity=".25"/>'
        s += f'<circle cx="{x:.1f}" cy="{yy + 5:.1f}" r="3.5" fill="{c}"/>'
    return s


def c_drama_ferry(r, title, meta):
    s = sky(r.choice([[(0, '#DDE7EA'), (1, '#F6E6C8')], [(0, '#F3D9C4'), (1, '#F7EEDC')], [(0, '#CFD8DC'), (1, '#ECEFF1')]]))
    s += f'<path d="{poly(ridge(r, 455, 50, n=6))}" fill="#B3C3C7"/><path d="{poly(ridge(r, 495, 30, n=6))}" fill="#8FA5A9"/>'
    x = r.uniform(0, 30)
    while x < 480:
        w, h = r.uniform(18, 38), r.uniform(12, 24)
        s += (f'<rect x="{x:.0f}" y="{520 - h:.0f}" width="{w:.0f}" height="{h:.0f}" fill="#6F878C"/>'
              f'<polygon points="{x - 3:.0f},{520 - h:.0f} {x + w / 2:.0f},{512 - h:.0f} {x + w + 3:.0f},{520 - h:.0f}" fill="#5C7378"/>')
        x += w + r.uniform(8, 40)
    s += ('<linearGradient id="rv" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#D5E4E6"/>'
          '<stop offset="1" stop-color="#7FA3AA"/></linearGradient><rect x="0" y="520" width="500" height="230" fill="url(#rv)"/>')
    for _ in range(26):
        y = r.uniform(530, 740)
        s += f'<line x1="{r.uniform(0, 460):.0f}" y1="{y:.0f}" x2="{r.uniform(20, 60) + r.uniform(0, 460):.0f}" y2="{y:.0f}" stroke="#F4F8F8" stroke-opacity=".5" stroke-width="1.5"/>'
    bx, by = r.uniform(170, 330), r.uniform(590, 620)
    s += (f'<path d="M{bx - 72:.0f},{by:.0f} L{bx + 72:.0f},{by:.0f} L{bx + 56:.0f},{by + 22:.0f} L{bx - 56:.0f},{by + 22:.0f} Z" fill="#3A3A3A"/>'
          f'<rect x="{bx - 36:.0f}" y="{by - 30:.0f}" width="60" height="30" fill="{r.choice(["#C94C4C", "#2F6690", "#E9C46A"])}"/>'
          f'<rect x="{bx - 42:.0f}" y="{by - 36:.0f}" width="72" height="7" fill="#2B2B2B"/>'
          + ''.join(f'<rect x="{bx - 30 + k * 16:.0f}" y="{by - 24:.0f}" width="10" height="10" fill="#F6F1E3"/>' for k in range(3)))
    s += f'<rect x="0" y="690" width="190" height="16" fill="#5A4636"/>' + ''.join(f'<rect x="{x}" y="700" width="8" height="50" fill="#4A3828"/>' for x in (20, 90, 160))
    s += '<rect x="150" y="610" width="5" height="80" fill="#3B2C20"/><circle cx="152" cy="606" r="7" fill="#FFE29A"/>'
    return '#DDE7EA', s, ctitle(title, meta, '#22313A', 'rgba(255,255,255,.7)'), '#22313A'


def c_drama_platform(r, title, meta):
    s = sky(r.choice([[(0, '#F6D8AE'), (1, '#E9B384')], [(0, '#D7E3E8'), (1, '#F1E3C8')]]))
    vx, vy = 250 + r.uniform(-50, 50), 520
    s += f'<path d="{poly(ridge(r, vy - 10, 16, n=5))}" fill="#B8A58C" opacity=".8"/>'
    s += f'<polygon points="0,{vy + 30} {vx - 18:.0f},{vy} {vx + 18:.0f},{vy} 500,{vy + 30} 500,750 0,750" fill="#7D6F63"/>'
    for k in range(1, 18):
        t = (k / 18) ** 2
        y = vy + t * (750 - vy)
        hw = 6 + t * 170
        s += f'<line x1="{vx - hw:.0f}" y1="{y:.0f}" x2="{vx + hw:.0f}" y2="{y:.0f}" stroke="#5A4E45" stroke-width="{1 + t * 5:.1f}"/>'
    for sgn in (-1, 1):
        s += f'<line x1="{vx + sgn * 5:.0f}" y1="{vy}" x2="{vx + sgn * 130:.0f}" y2="750" stroke="#C9C2B8" stroke-width="3"/>'
    side = r.choice([-1, 1])
    px = 0 if side < 0 else 500
    s += (f'<polygon points="{px},{vy + 10} {vx + side * 30:.0f},{vy - 4} {vx + side * 34:.0f},{vy + 6} {px},{690}" fill="#A99A8C"/>'
          f'<polygon points="{px},{vy + 10} {vx + side * 30:.0f},{vy - 4} {vx + side * 32:.0f},{vy} {px},{vy + 24}" fill="#F2C14E"/>'
          f'<polygon points="{px},{380} {vx + side * 30:.0f},{vy - 40} {vx + side * 30:.0f},{vy - 30} {px},{410}" fill="#4E4038"/>')
    for k in range(4):
        t = k / 4
        x = px + (vx + side * 30 - px) * t * .9
        top = 410 + (vy - 30 - 410) * t * .9
        bot = 690 + (vy + 6 - 690) * t * .9
        s += f'<rect x="{x - 3 + (6 if side > 0 else 0):.0f}" y="{top:.0f}" width="{6 - 4 * t:.1f}" height="{bot - top:.0f}" fill="#4E4038"/>'
    cx = px + side * -150
    s += (f'<rect x="{cx - 2:.0f}" y="440" width="4" height="40" fill="#3B302A"/><circle cx="{cx:.0f}" cy="432" r="17" fill="#F7F3EA" stroke="#3B302A" stroke-width="3"/>'
          f'<line x1="{cx:.0f}" y1="432" x2="{cx:.0f}" y2="421" stroke="#3B302A" stroke-width="2"/><line x1="{cx:.0f}" y1="432" x2="{cx + 8:.0f}" y2="436" stroke="#3B302A" stroke-width="2"/>')
    s += f'<path d="M-10,360 Q{vx:.0f},400 510,370" fill="none" stroke="#3B302A" stroke-width="1.2"/>'
    return '#F6D8AE', s, ctitle(title, meta, '#3A2A1A', 'rgba(255,240,215,.7)'), '#F7F3EA'


def c_drama_rooftop(r, title, meta):
    s = sky(r.choice([[(0, '#F5C6A5'), (.6, '#E8A87C'), (1, '#B5726E')], [(0, '#C9D6EA'), (.7, '#F0C987'), (1, '#E59866')]]))
    s += f'<circle cx="{r.uniform(80, 420):.0f}" cy="500" r="56" fill="#FFE9C2" opacity=".9"/>'
    x = -10
    while x < W:
        w, top = r.uniform(70, 130), r.uniform(500, 600)
        c = r.choice(['#4A3B3B', '#3E3236', '#55443F'])
        s += f'<rect x="{x:.0f}" y="{top:.0f}" width="{w:.0f}" height="{H}" fill="{c}"/>'
        if r.random() < .35:
            tx = x + w / 2
            s += (f'<rect x="{tx - 18:.0f}" y="{top - 46:.0f}" width="36" height="30" fill="{c}"/><ellipse cx="{tx:.0f}" cy="{top - 46:.0f}" rx="18" ry="6" fill="{c}"/>'
                  f'<line x1="{tx - 14:.0f}" y1="{top - 16:.0f}" x2="{tx - 18:.0f}" y2="{top:.0f}" stroke="{c}" stroke-width="3"/>'
                  f'<line x1="{tx + 14:.0f}" y1="{top - 16:.0f}" x2="{tx + 18:.0f}" y2="{top:.0f}" stroke="{c}" stroke-width="3"/>')
        elif r.random() < .5:
            ax = x + r.uniform(10, w - 10)
            s += (f'<line x1="{ax:.0f}" y1="{top:.0f}" x2="{ax:.0f}" y2="{top - 40:.0f}" stroke="{c}" stroke-width="2"/>'
                  f'<line x1="{ax - 12:.0f}" y1="{top - 32:.0f}" x2="{ax + 12:.0f}" y2="{top - 32:.0f}" stroke="{c}" stroke-width="2"/>')
        x += w + r.uniform(0, 6)
    ly = 640
    s += f'<line x1="40" y1="{ly - 50}" x2="40" y2="750" stroke="#2A2224" stroke-width="5"/><line x1="460" y1="{ly - 50}" x2="460" y2="750" stroke="#2A2224" stroke-width="5"/>'
    s += f'<path d="M40,{ly - 46} Q250,{ly - 10} 460,{ly - 46}" fill="none" stroke="#2A2224" stroke-width="1.5"/>'
    for k in range(7):
        t = (k + 1) / 8
        x = 40 + 420 * t
        y = ly - 46 + 4 * 18 * t * (1 - t)
        s += f'<rect x="{x - 12:.0f}" y="{y:.0f}" width="{r.uniform(16, 26):.0f}" height="{r.uniform(22, 40):.0f}" fill="{r.choice(["#E9C46A", "#F4A261", "#EAE2B7", "#8AB17D", "#E76F51"])}"/>'
    s += f'<rect x="0" y="{ly + 40}" width="{W}" height="80" fill="#2A2224"/>'
    return '#F5C6A5', s, ctitle(title, meta, '#3A2324', 'rgba(255,235,215,.7)'), '#F5E6D8'


def c_comedy_stall(r, title, meta):
    s = sky([(0, '#14213D'), (1, '#3E4C7A')])
    x = -10
    while x < W:
        w, top = r.uniform(50, 90), r.uniform(360, 460)
        s += f'<rect x="{x:.0f}" y="{top:.0f}" width="{w:.0f}" height="{H}" fill="#1B2440"/>'
        x += w + r.uniform(0, 8)
    cols = ['#FFD166', '#EF476F', '#06D6A0', '#FFFFFF', '#F78C6B']
    s += bulbs(-10, 510, 420, 30, 14, cols, r) + bulbs(-10, 510, 470, 24, 12, cols, r)
    for k in range(3):
        sx = 20 + k * 160 + r.uniform(-10, 10)
        c1, c2 = r.choice([('#E63946', '#F1FAEE'), ('#2A9D8F', '#F1FAEE'), ('#F4A261', '#FFF3E0')])
        s += ''.join(f'<rect x="{sx + i * 20:.0f}" y="540" width="20" height="26" fill="{c1 if i % 2 else c2}"/>'
                     f'<circle cx="{sx + i * 20 + 10:.0f}" cy="566" r="10" fill="{c1 if i % 2 else c2}"/>' for i in range(7))
        s += (f'<rect x="{sx + 4:.0f}" y="576" width="4" height="90" fill="#222"/><rect x="{sx + 132:.0f}" y="576" width="4" height="90" fill="#222"/>'
              f'<rect x="{sx:.0f}" y="630" width="140" height="40" fill="#5C3D2E"/><rect x="{sx + 10:.0f}" y="600" width="120" height="30" fill="#FFE8B6" opacity=".85"/>')
        for j in range(2):
            px = sx + 40 + j * 50
            s += f'<path d="M{px:.0f},596 q-8,-14 0,-28 q8,-14 0,-28" fill="none" stroke="#FFFFFF" stroke-opacity=".5" stroke-width="2"/>'
    s += '<rect x="0" y="670" width="500" height="80" fill="#22223B"/>'
    for tx in (90, 250, 410):
        s += f'<ellipse cx="{tx}" cy="700" rx="34" ry="8" fill="#4A4E69"/><rect x="{tx - 3}" y="700" width="6" height="30" fill="#4A4E69"/>'
    return '#14213D', s, ctitle(title, meta, '#FFFFFF', 'rgba(0,0,0,.5)', family=SANS), '#FFFFFF'


def c_comedy_park(r, title, meta):
    s = sky(r.choice([[(0, '#A0E7E5'), (1, '#FDFFEE')], [(0, '#FFC8DD'), (1, '#FFF5E1')]]))
    s += f'<circle cx="{r.choice([90, 410])}" cy="380" r="40" fill="#FFD23F"/>'
    s += f'<path d="{hills(r, 600, 24, k=3)}" fill="#8BD17C"/><path d="{hills(r, 660, 18, k=3)}" fill="#5FB35A"/>'
    for tx, sc in ((r.uniform(40, 120), 1.0), (r.uniform(380, 460), .8)):
        s += f'<rect x="{tx - 7:.0f}" y="{600 - 70 * sc:.0f}" width="14" height="{80 * sc:.0f}" fill="#7A5236"/>'
        s += ''.join(f'<circle cx="{tx + dx * sc:.0f}" cy="{560 - 60 * sc + dy * sc:.0f}" r="{rr * sc:.0f}" fill="#3E9B4F"/>' for dx, dy, rr in ((-30, 20, 36), (0, -6, 44), (30, 18, 34)))
    bx = r.uniform(180, 300)
    s += (f'<rect x="{bx:.0f}" y="640" width="110" height="10" fill="#8C5A3C"/><rect x="{bx:.0f}" y="618" width="110" height="8" fill="#8C5A3C"/>'
          f'<rect x="{bx + 8:.0f}" y="650" width="6" height="26" fill="#5A3A28"/><rect x="{bx + 96:.0f}" y="650" width="6" height="26" fill="#5A3A28"/>')
    ax, ay = bx + 120, 640
    for k, c in enumerate(r.sample(['#EF476F', '#FFD166', '#06D6A0', '#118AB2', '#F78C6B', '#9B5DE5'], 5)):
        x, y = ax + r.uniform(-50, 50), r.uniform(360, 470)
        s += (f'<path d="M{x:.0f},{y + 30:.0f} Q{(x + ax) / 2 + r.uniform(-20, 20):.0f},{(y + ay) / 2:.0f} {ax:.0f},{ay}" fill="none" stroke="#555" stroke-width="1"/>'
              f'<ellipse cx="{x:.0f}" cy="{y:.0f}" rx="22" ry="28" fill="{c}"/><ellipse cx="{x - 7:.0f}" cy="{y - 9:.0f}" rx="5" ry="8" fill="#FFFFFF" opacity=".5"/>')
    return '#A0E7E5', s, ctitle(title, meta, '#1B1B1B', 'rgba(255,255,255,.85)', family=SANS), '#333333'


def c_action_bridge(r, title, meta):
    s = sky(r.choice([[(0, '#0B132B'), (.6, '#1C2541'), (1, '#3A506B')], [(0, '#1A0B2E'), (.6, '#3B1E54'), (1, '#9B3C5A')]]))
    x = -10
    while x < W:
        w, top = r.uniform(24, 50), r.uniform(470, 540)
        s += f'<rect x="{x:.0f}" y="{top:.0f}" width="{w:.0f}" height="200" fill="#121A2E"/>'
        for _ in range(int(w / 10)):
            s += f'<rect x="{x + r.uniform(2, w - 6):.0f}" y="{r.uniform(top + 6, 590):.0f}" width="3" height="4" fill="#F6D365" opacity=".7"/>'
        x += w + r.uniform(2, 10)
    deck = 600
    for tx in (110, 390):
        s += (f'<rect x="{tx - 10}" y="360" width="8" height="{deck - 360 + 60}" fill="#0A0F1E"/><rect x="{tx + 2}" y="360" width="8" height="{deck - 360 + 60}" fill="#0A0F1E"/>'
              f'<rect x="{tx - 12}" y="400" width="24" height="6" fill="#0A0F1E"/><rect x="{tx - 12}" y="470" width="24" height="6" fill="#0A0F1E"/>')
    s += f'<path d="M-20,{deck - 30} Q50,{deck - 20} 110,362 Q250,{deck - 40} 390,362 Q450,{deck - 20} 520,{deck - 30}" fill="none" stroke="#0A0F1E" stroke-width="3"/>'
    for k in range(1, 28):
        x = k * 18 - 10
        if 100 < x < 120 or 380 < x < 400:
            continue
        if x < 110:
            t = (x + 20) / 130
            y = (deck - 30) * (1 - t) ** 2 + 2 * (1 - t) * t * (deck - 20) + t * t * 362
        elif x < 390:
            t = (x - 110) / 280
            y = 362 * (1 - t) ** 2 + 2 * (1 - t) * t * (deck - 40) + t * t * 362
        else:
            t = (x - 390) / 130
            y = 362 * (1 - t) ** 2 + 2 * (1 - t) * t * (deck - 20) + t * t * (deck - 30)
        s += f'<line x1="{x}" y1="{y:.0f}" x2="{x}" y2="{deck}" stroke="#0A0F1E" stroke-width="1.2"/>'
    s += f'<rect x="0" y="{deck}" width="{W}" height="14" fill="#0A0F1E"/>'
    for k in range(9):
        y = deck - 10 + k * 2.2
        c = '#FF4D4D' if k % 2 else '#FFF4D6'
        s += f'<rect x="{r.uniform(-200, 100):.0f}" y="{y:.1f}" width="{r.uniform(300, 600):.0f}" height="1.6" fill="{c}" opacity="{r.uniform(.5, .95):.2f}"/>'
    s += f'<rect x="0" y="{deck + 14}" width="{W}" height="{H}" fill="#070B16"/>'
    for _ in range(30):
        x = r.uniform(0, W)
        s += f'<rect x="{x:.0f}" y="{r.uniform(deck + 20, 740):.0f}" width="2" height="{r.uniform(8, 30):.0f}" fill="{r.choice(["#F6D365", "#FF4D4D", "#FFF4D6"])}" opacity=".35"/>'
    return '#0B132B', s, ctitle(title, meta, '#FFFFFF', 'rgba(0,0,0,.5)', family=SANS, max_size=120), '#FFFFFF'


def c_action_mountain(r, title, meta):
    s = sky(r.choice([[(0, '#E76F51'), (.6, '#F4A261'), (1, '#F6D5A8')], [(0, '#6D597A'), (.6, '#E56B6F'), (1, '#EAAC8B')]]))
    for k, (y0, amp, c) in enumerate(((430, 90, '#C77D5B'), (500, 70, '#9E5A43'), (580, 50, '#6F3B2E'))):
        s += f'<path d="{poly(ridge(r, y0, amp, n=6, rough=.55))}" fill="{c}"/>'
    left, right = [], []
    ph = r.uniform(0, 3)
    for k in range(13):
        t = k / 12
        y = 560 + t * 200
        c = 250 + 110 * math.sin(t * 4 + ph) * (1 - t * .3)
        w = 10 + t * 150
        left.append((c - w / 2, y))
        right.append((c + w / 2, y))
    d = smooth(left, close=False) + ' L' + smooth(list(reversed(right)), close=False)[1:] + ' Z'
    s += f'<path d="{d}" fill="#3B2A24"/>'
    k = r.randint(5, 8)
    cx, cy = (left[k][0] + right[k][0]) / 2, left[k][1]
    sc = .5 + k / 12
    s += ''.join(f'<circle cx="{cx - (20 + i * 14) * sc:.0f}" cy="{cy - 4 - i * 3:.0f}" r="{(10 + i * 5) * sc:.0f}" fill="#E9C7A6" opacity="{.5 - i * .08:.2f}"/>' for i in range(5))
    s += (f'<g transform="translate({cx:.0f},{cy:.0f}) scale({sc:.2f})"><rect x="-26" y="-14" width="52" height="14" rx="3" fill="#1E1210"/>'
          f'<path d="M-16,-14 L-8,-26 L12,-26 L20,-14 Z" fill="#1E1210"/><circle cx="-14" cy="0" r="6" fill="#1E1210"/><circle cx="14" cy="0" r="6" fill="#1E1210"/></g>')
    return '#E76F51', s, ctitle(title, meta, '#FFFFFF', 'rgba(60,20,10,.5)', family=SANS, max_size=120), '#FFFFFF'


def c_romance_rain(r, title, meta):
    s = sky(r.choice([[(0, '#2E3A59'), (1, '#6C5B7B')], [(0, '#22344A'), (1, '#5C7A99')]]))
    for side in (0, 1):
        x0 = 0 if side == 0 else 330
        s += f'<rect x="{x0}" y="{r.uniform(380, 430):.0f}" width="170" height="400" fill="#1C2333"/>'
        for wy in range(450, 620, 34):
            for wx in range(x0 + 14, x0 + 160, 30):
                if r.random() < .5:
                    s += f'<rect x="{wx}" y="{wy}" width="16" height="20" fill="#FFD7A0" opacity="{r.uniform(.5, .9):.2f}"/>'
    s += ('<rect x="20" y="560" width="130" height="80" fill="#FFCF8B" opacity=".9"/>'
          + ''.join(f'<rect x="{20 + i * 22}" y="540" width="22" height="20" fill="{"#B5524F" if i % 2 else "#F3E3D3"}"/>' for i in range(6)))
    s += '<rect x="0" y="640" width="500" height="110" fill="#1A2030"/>'
    s += ('<radialGradient id="h" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#FFE3A3" stop-opacity=".7"/>'
          '<stop offset="1" stop-color="#FFE3A3" stop-opacity="0"/></radialGradient>')
    for lx in (230, 300):
        s += (f'<circle cx="{lx}" cy="500" r="46" fill="url(#h)"/><rect x="{lx - 2}" y="500" width="4" height="140" fill="#10141F"/>'
              f'<circle cx="{lx}" cy="500" r="6" fill="#FFE3A3"/><rect x="{lx - 3}" y="650" width="6" height="{r.uniform(40, 90):.0f}" fill="#FFE3A3" opacity=".3"/>')
    bx = r.uniform(300, 400)
    s += (f'<g stroke="#0E1220" stroke-width="3" fill="none"><circle cx="{bx:.0f}" cy="660" r="16"/><circle cx="{bx + 52:.0f}" cy="660" r="16"/>'
          f'<path d="M{bx:.0f},660 L{bx + 18:.0f},634 L{bx + 40:.0f},634 L{bx + 52:.0f},660 M{bx + 18:.0f},634 L{bx + 28:.0f},660 L{bx + 40:.0f},634 M{bx + 14:.0f},628 L{bx + 24:.0f},628 M{bx + 40:.0f},634 L{bx + 44:.0f},624"/></g>')
    for _ in range(160):
        x, y, ln = r.uniform(-40, W), r.uniform(0, H), r.uniform(12, 26)
        s += f'<line x1="{x:.0f}" y1="{y:.0f}" x2="{x + ln * .15:.0f}" y2="{y + ln:.0f}" stroke="#C8D6E5" stroke-opacity="{r.uniform(.15, .35):.2f}"/>'
    return '#2E3A59', s, ctitle(title, meta, '#FDF0E1', 'rgba(0,0,0,.5)'), '#FDF0E1'


def c_romance_rooftop(r, title, meta):
    s = sky(r.choice([[(0, '#141E30'), (1, '#243B55')], [(0, '#2B1B3A'), (1, '#6D3B5C')]]))
    for _ in range(50):
        s += f'<circle cx="{r.uniform(0, W):.0f}" cy="{r.uniform(0, 440):.0f}" r="{r.uniform(.5, 1.4):.1f}" fill="#FFFFFF" opacity="{r.uniform(.3, .8):.2f}"/>'
    mx = r.uniform(120, 380)
    s += f'<circle cx="{mx:.0f}" cy="420" r="90" fill="#FFF6D8" opacity=".08"/><circle cx="{mx:.0f}" cy="420" r="58" fill="#FFF6D8"/>'
    x = -10
    while x < W:
        w, top = r.uniform(30, 60), r.uniform(540, 590)
        s += f'<rect x="{x:.0f}" y="{top:.0f}" width="{w:.0f}" height="200" fill="#1A2236"/>'
        for _ in range(int(w / 12)):
            s += f'<rect x="{x + r.uniform(2, w - 6):.0f}" y="{r.uniform(top + 6, 610):.0f}" width="3" height="4" fill="#F6D365" opacity=".6"/>'
        x += w + r.uniform(2, 8)
    s += '<rect x="0" y="620" width="500" height="130" fill="#2B2D42"/><rect x="0" y="612" width="500" height="10" fill="#3D405B"/>'
    s += bulbs(-10, 510, 520, 34, 13, ['#FFE8A3', '#FFD166'], r)
    for px in (60, 440):
        s += (f'<path d="M{px - 18},640 L{px + 18},640 L{px + 12},680 L{px - 12},680 Z" fill="#B5651D"/>'
              f'<ellipse cx="{px}" cy="626" rx="26" ry="20" fill="#3A6B4F"/><ellipse cx="{px - 12}" cy="612" rx="12" ry="16" fill="#4F8A65"/>')
    for cx in (210, 290):
        s += (f'<rect x="{cx - 18}" y="660" width="36" height="6" fill="#141522"/><rect x="{cx - 18}" y="630" width="6" height="36" fill="#141522"/>'
              f'<rect x="{cx - 16}" y="666" width="4" height="22" fill="#141522"/><rect x="{cx + 12}" y="666" width="4" height="22" fill="#141522"/>')
    return '#141E30', s, ctitle(title, meta, '#FFF1D6', 'rgba(0,0,0,.5)'), '#FFF1D6'


def c_mystery_mansion(r, title, meta):
    s = sky(r.choice([[(0, '#1B1B2F'), (1, '#3A3A5C')], [(0, '#16222A'), (1, '#3A6073')]]))
    mx = r.uniform(80, 420)
    s += f'<circle cx="{mx:.0f}" cy="400" r="44" fill="#E8E4D8" opacity=".9"/>' + cloud(mx + 30, 410, 34, '#2B2B44', .9)
    s += smooth([(-40, 640), (120, 590), (260, 560), (400, 600), (540, 640)]).join(['<path d="', '" fill="#0D0D1A"/>'])
    hx = r.uniform(170, 330)
    s += (f'<rect x="{hx - 80:.0f}" y="490" width="160" height="90" fill="#0D0D1A"/>'
          f'<polygon points="{hx - 92:.0f},494 {hx - 40:.0f},440 {hx + 12:.0f},494" fill="#0D0D1A"/>'
          f'<polygon points="{hx - 6:.0f},494 {hx + 42:.0f},450 {hx + 90:.0f},494" fill="#0D0D1A"/>'
          f'<rect x="{hx + 46:.0f}" y="438" width="14" height="40" fill="#0D0D1A"/>')
    lit = r.randrange(6)
    for k in range(6):
        wx, wy = hx - 66 + (k % 3) * 52, 506 + (k // 3) * 36
        s += f'<rect x="{wx:.0f}" y="{wy}" width="16" height="22" fill="{"#FFD27A" if k == lit else "#22223A"}"/>'

    def branch(x, y, ang, ln, depth):
        if depth == 0:
            return ''
        x2, y2 = x + ln * math.cos(ang), y - ln * math.sin(ang)
        out = f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#0D0D1A" stroke-width="{depth * .9:.1f}"/>'
        return out + branch(x2, y2, ang + r.uniform(.2, .55), ln * .72, depth - 1) + branch(x2, y2, ang - r.uniform(.2, .55), ln * .72, depth - 1)
    for tx in (r.uniform(30, 90), r.uniform(410, 470)):
        s += branch(tx, 640, math.pi / 2 + r.uniform(-.1, .1), 60, 6)
    s += ('<filter id="fog"><feGaussianBlur stdDeviation="10"/></filter>'
          + ''.join(f'<rect x="-40" y="{y}" width="580" height="30" fill="#C9D1E0" opacity="{op}" filter="url(#fog)"/>' for y, op in ((600, .25), (660, .3), (710, .35))))
    return '#1B1B2F', s, ctitle(title, meta, '#E8E6F0', 'rgba(0,0,0,.6)'), '#E8E6F0'


def c_mystery_train(r, title, meta):
    s = sky(r.choice([[(0, '#0F1620'), (1, '#2C3E50')], [(0, '#141018'), (1, '#3B3442')]]))
    s += f'<path d="{poly(ridge(r, 520, 30, n=5))}" fill="#1E2A36" opacity=".8"/>'
    deck = 560
    s += f'<rect x="0" y="{deck}" width="{W}" height="16" fill="#0B1118"/>'
    for k in range(6):
        ax = -40 + k * 110
        s += f'<path d="M{ax},{deck + 16} L{ax + 110},{deck + 16} L{ax + 110},750 L{ax + 92},750 L{ax + 92},{deck + 70} A37,37 0 0 0 {ax + 18},{deck + 70} L{ax + 18},750 L{ax},750 Z" fill="#0B1118"/>'
    flip = r.random() < .5
    cars = ''
    for k in range(5):
        x = 20 + k * 100
        cars += f'<rect x="{x}" y="{deck - 34}" width="94" height="32" rx="4" fill="#111A24"/>'
        cars += ''.join(f'<rect x="{x + 8 + j * 21}" y="{deck - 28}" width="14" height="12" fill="#FFD98A" opacity="{r.uniform(.55, .95):.2f}"/>' for j in range(4))
    cars += f'<path d="M-90,{deck - 34} L14,{deck - 34} L14,{deck - 2} L-100,{deck - 2} Z" fill="#111A24"/>'
    cars += (f'<linearGradient id="hl" x1="1" y1="0" x2="0" y2="0"><stop offset="0" stop-color="#FFF3C4" stop-opacity="0"/>'
             f'<stop offset="1" stop-color="#FFF3C4" stop-opacity=".5"/></linearGradient>')
    train = f'<g transform="translate({r.uniform(-60, 0):.0f},0)">{cars}</g>'
    s += f'<g transform="translate(500,0) scale(-1,1)">{train}</g>' if flip else train
    s += ('<filter id="fog"><feGaussianBlur stdDeviation="12"/></filter>'
          + ''.join(f'<rect x="-40" y="{y}" width="580" height="40" fill="#AEB8C2" opacity="{op}" filter="url(#fog)"/>' for y, op in ((480, .18), (600, .22), (680, .3))))
    return '#0F1620', s, ctitle(title, meta, '#E6EBF0', 'rgba(0,0,0,.6)'), '#E6EBF0'


def c_crime_dock(r, title, meta):
    s = sky(r.choice([[(0, '#0E1116'), (1, '#29323C')], [(0, '#100E14'), (1, '#33283A')]]))
    tx = r.choice([70, 430])
    s += ('<linearGradient id="sl" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#E8F1FF" stop-opacity=".5"/>'
          '<stop offset="1" stop-color="#E8F1FF" stop-opacity="0"/></linearGradient>'
          f'<polygon points="{tx - 4},420 {tx + 4},420 {tx + r.uniform(60, 220) * (1 if tx < 250 else -1):.0f},320 {tx + r.uniform(-20, 120) * (1 if tx < 250 else -1):.0f},320" fill="url(#sl)"/>'
          f'<rect x="{tx - 3}" y="420" width="6" height="200" fill="#07090D"/><rect x="{tx - 10}" y="414" width="20" height="10" fill="#07090D"/>')
    for k in range(2):
        wx = 90 + k * 200 + r.uniform(-20, 20)
        s += (f'<rect x="{wx - 70:.0f}" y="500" width="140" height="120" fill="#11161D"/>'
              f'<polygon points="{wx - 80:.0f},504 {wx:.0f},462 {wx + 80:.0f},504" fill="#11161D"/>'
              + ''.join(f'<line x1="{wx - 66 + i * 8:.0f}" y1="506" x2="{wx - 66 + i * 8:.0f}" y2="618" stroke="#1C232C" stroke-width="2"/>' for i in range(17))
              + f'<rect x="{wx - 20:.0f}" y="560" width="40" height="60" fill="#1F2833"/><rect x="{wx - 6:.0f}" y="520" width="12" height="8" fill="#F2C14E" opacity=".8"/>')
    cols = ['#5C2E2E', '#2E4A5C', '#4A5C2E', '#5C4A2E']
    for col in range(4):
        for row in range(r.randint(1, 3)):
            s += f'<rect x="{320 + col * 44 - (240 if tx > 250 else 0)}" y="{594 - row * 26}" width="42" height="24" fill="{r.choice(cols)}" opacity=".85"/>'
    s += '<rect x="0" y="620" width="500" height="130" fill="#07090D"/>'
    for _ in range(12):
        s += f'<rect x="{r.uniform(20, 460):.0f}" y="{r.uniform(630, 740):.0f}" width="{r.uniform(20, 80):.0f}" height="2" fill="#E8F1FF" opacity="{r.uniform(.1, .3):.2f}"/>'
    s += '<filter id="fog"><feGaussianBlur stdDeviation="12"/></filter><rect x="-40" y="600" width="580" height="40" fill="#8A97A8" opacity=".2" filter="url(#fog)"/>'
    return '#0E1116', s, ctitle(title, meta, '#F2F4F8', 'rgba(0,0,0,.6)', family=SANS, max_size=112), '#F2F4F8'


C_FUN = {'剧情': [c_drama, c_drama_ferry, c_drama_platform, c_drama_rooftop], '喜剧': [c_comedy, c_comedy_stall, c_comedy_park],
         '动作': [c_action, c_action_bridge, c_action_mountain], '爱情': [c_romance, c_romance_rain, c_romance_rooftop],
         '科幻': [c_scifi], '悬疑': [c_mystery, c_mystery_mansion, c_mystery_train], '犯罪': [c_crime, c_crime_dock],
         '冒险': [c_adventure], '动画': [c_animation], '家庭': [c_family], '奇幻': [c_fantasy], '历史': [c_history],
         '音乐': [c_music], '纪录片': [c_documentary]}


def style_c(r, g, title, meta):
    bg, svg, overlay, mark = r.choice(C_FUN[g])(r, title, meta)
    if r.random() < .5:   # 左右镜像，进一步拉开同类海报
        svg = f'<g transform="translate({W},0) scale(-1,1)">{svg}</g>'
    return bg, svg, overlay, mark


# ---------- 组装与渲染 ----------

def font_faces():
    out = []
    for name, (fn, _) in FONTS.items():
        weight = 'font-weight:200 900;' if name in (SERIF, SANS) else ''
        out.append(f"@font-face{{font-family:{name};src:url('{(FONT_DIR / fn).as_uri()}');{weight}}}")
    return ''.join(out)


def ensure_fonts():
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    for name, (fn, url) in FONTS.items():
        p = FONT_DIR / fn
        if not p.exists():
            print(f'下载字体 {fn} …')
            tmp = p.with_suffix('.part')
            with urllib.request.urlopen(url) as resp, open(tmp, 'wb') as f:
                shutil.copyfileobj(resp, f)
            tmp.replace(p)


def poster_html(movie, faces):
    mid = movie['movie_id']
    r = random.Random(int(hashlib.sha256(f'funrec-poster-{mid}'.encode()).hexdigest()[:12], 16))
    style = r.choices([s for s, _ in STYLE_WEIGHTS], weights=[w for _, w in STYLE_WEIGHTS])[0]
    g = movie['genres'][0]
    meta = f'{movie["year"]} · {" / ".join(movie["genres"][:2])}'
    bg, svg, overlay, mark = {'A': style_a, 'B': style_b, 'C': style_c}[style](r, g, movie['title'], meta)
    page = f'''<!doctype html><meta charset="utf-8"><style>{faces}
html,body{{margin:0}}
.p{{position:relative;width:{W}px;height:{H}px;overflow:hidden}}
.p>svg{{position:absolute;left:0;top:0}}
.blk,.vt,.abs{{position:absolute;white-space:nowrap}}
.vt{{writing-mode:vertical-rl;text-orientation:upright}}
.meta{{font-family:{SANS};font-weight:500;font-size:18px;letter-spacing:.14em}}
.mark{{position:absolute;right:16px;bottom:12px;font:500 12px {SANS};letter-spacing:.1em;opacity:.6}}
</style><div class="p" style="background:{bg}"><svg width="{W}" height="{H}" viewBox="0 0 {W} {H}">{svg}</svg>{overlay}
<div class="mark" style="color:{mark}">FunRec 虚构片库</div></div>'''
    return page, style


def find_chrome():
    for p in (os.environ.get('CHROME_BIN'), '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
              shutil.which('google-chrome'), shutil.which('chromium'), shutil.which('chromium-browser')):
        if p and Path(p).exists():
            return p
    raise SystemExit('找不到 Chrome/Chromium，可用 CHROME_BIN 指定')


def shot(chrome, src, dst, w=W, h=H, tries=3):
    for k in range(tries):     # 机器繁忙时 Chrome 偶尔卡住或报错，重试
        try:
            _shot(chrome, src, dst, w, h)
            return
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
            if k == tries - 1:
                raise


def _shot(chrome, src, dst, w, h):
    subprocess.run([chrome, '--headless', '--disable-gpu', '--hide-scrollbars', '--allow-file-access-from-files',
                    '--force-device-scale-factor=1', '--virtual-time-budget=8000',
                    f'--window-size={w},{h}', f'--screenshot={Path(dst).resolve()}', Path(src).resolve().as_uri()],
                   check=True, capture_output=True, timeout=120)


def quantize(path):
    from PIL import Image
    im = Image.open(path).convert('RGB')
    im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG).save(path, optimize=True)


def parse_ids(spec, all_ids):
    if not spec:
        return all_ids
    out = []
    for part in spec.split(','):
        a, _, b = part.partition('-')
        out += list(range(int(a), int(b or a) + 1))
    return [i for i in out if i in set(all_ids)]


def sheet(chrome, out, ids, page_no):
    """10×10 拼版，输出到海报目录的同级目录 poster_sheets/，不混进数据包。"""
    sd = out.parent / 'poster_sheets'
    sd.mkdir(exist_ok=True)
    cells = ''.join(f'<div><img src="{(out / f"{i}.png").as_uri()}"><span>{i}</span></div>' for i in ids)
    src = sd / f'sheet{page_no:02d}.html'
    src.write_text(f'''<!doctype html><meta charset="utf-8"><style>
body{{margin:0;padding:16px;background:#F3F4F6;display:grid;grid-template-columns:repeat(10,200px);gap:12px;font:12px sans-serif}}
div{{position:relative}} img{{width:200px;height:300px;display:block;border-radius:6px}} span{{position:absolute;left:4px;top:2px;color:#fff;text-shadow:0 0 3px #000}}
</style>{cells}''', encoding='utf-8')
    rows = (len(ids) + 9) // 10
    shot(chrome, src, sd / f'sheet{page_no:02d}.png', w=10 * 212 + 20, h=rows * 312 + 24)
    src.unlink()


def main():
    ap = argparse.ArgumentParser(description='为虚构片库生成海报')
    ap.add_argument('--out', required=True, help='PNG 输出目录（数据包里的 image/）')
    ap.add_argument('--ids', help='只画这些编号，如 1-60,100')
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--no-quantize', action='store_true', help='不量化为 256 色（文件更大）')
    ap.add_argument('--sheet', action='store_true', help='另出 10×10 拼版，供人工质检')
    ap.add_argument('--force', action='store_true', help='重画已存在的海报（默认跳过，可断点续画）')
    args = ap.parse_args()

    movies = {d['movie_id']: d for d in map(json.loads, CATALOG.read_text(encoding='utf-8').splitlines()) if d.get('title')}
    ids = parse_ids(args.ids, sorted(movies))
    ensure_fonts()
    chrome = find_chrome()
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    faces = font_faces()
    work = Path(tempfile.mkdtemp(prefix='funrec-posters-'))
    styles = {}

    def one(i):
        page, st = poster_html(movies[i], faces)
        dst = out / f'{i}.png'
        if dst.exists() and not args.force:
            if not args.no_quantize:      # 上次中断在截图与量化之间的，补做量化
                from PIL import Image
                if Image.open(dst).mode != 'P':
                    quantize(dst)
            return i, st
        src = work / f'{i}.html'
        src.write_text(page, encoding='utf-8')
        shot(chrome, src, dst)
        if not args.no_quantize:
            quantize(dst)
        return i, st

    with ThreadPoolExecutor(args.jobs) as ex:
        for k, (i, st) in enumerate(ex.map(one, ids), 1):
            styles[i] = st
            if k % 200 == 0:
                print(f'  {k}/{len(ids)}')
    shutil.rmtree(work)
    counts = {s: list(styles.values()).count(s) for s in 'ABC'}
    print(f'完成 {len(ids)} 张：几何 {counts["A"]}、字体 {counts["B"]}、剪影风景 {counts["C"]}')
    if args.sheet:
        for p in range(0, len(ids), 100):
            sheet(chrome, out, ids[p:p + 100], p // 100 + 1)
        print('拼版已输出到', out.parent / 'poster_sheets')


if __name__ == '__main__':
    main()
