"""LED 表情图集生成器（4x4 网格，1024x1024）。

对应剧本 1.3 节的 LED 表情语言清单，用 numpy 程序化绘制，
不依赖任何外部字体或图片资源。
"""
import os

import numpy as np

CELL = 256
GRID = 4
SIZE = CELL * GRID

GREEN = (0.22, 1.00, 0.69)      # #39FFB0 酸性绿
MAGENTA = (1.00, 0.23, 0.83)    # #FF3BD4 故障品红
AMBER = (1.00, 0.66, 0.16)
RED = (1.00, 0.18, 0.12)
WHITE = (0.96, 1.00, 0.98)

# 5x7 点阵字库（只收录本片需要的字符）
FONT = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "%": ["11001", "11010", "00100", "01000", "10000", "01011", "10011"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "z": ["11111", "00010", "00100", "01000", "11111", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "00110", "00110"],
    "^": ["00100", "01010", "10001", "00000", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    ";": ["00110", "00110", "00000", "00000", "00110", "00110", "01000"],
    ")": ["00110", "01000", "01000", "01000", "01000", "01000", "00110"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    ":": ["00000", "00110", "00110", "00000", "00110", "00110", "00000"],
}


def _grid(im):
    h, w, _ = im.shape
    return np.mgrid[0:h, 0:w]


def disc(im, cx, cy, r, col):
    yy, xx = _grid(im)
    im[(xx - cx) ** 2 + (yy - cy) ** 2 <= r * r] = col


def ring(im, cx, cy, r, width, col):
    yy, xx = _grid(im)
    d2 = (xx - cx) ** 2 + (yy - cy) ** 2
    im[(d2 <= r * r) & (d2 >= (r - width) ** 2)] = col


def rect(im, x0, y0, x1, y1, col):
    h, w, _ = im.shape
    x0, x1 = int(round(x0)), int(round(x1))
    y0, y1 = int(round(y0)), int(round(y1))
    im[max(0, y0):min(h, y1), max(0, x0):min(w, x1)] = col


def line(im, p0, p1, width, col):
    (x0, y0), (x1, y1) = p0, p1
    yy, xx = _grid(im)
    dx, dy = x1 - x0, y1 - y0
    L2 = max(dx * dx + dy * dy, 1e-6)
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / L2, 0, 1)
    d2 = (xx - (x0 + t * dx)) ** 2 + (yy - (y0 + t * dy)) ** 2
    im[d2 <= (width / 2) ** 2] = col


def arc(im, cx, cy, r, a0, a1, width, col):
    steps = max(12, int(abs(a1 - a0) * r / 4))
    for a in np.linspace(a0, a1, steps):
        disc(im, cx + r * np.cos(a), cy + r * np.sin(a), width / 2, col)


def poly(im, pts, col):
    """凸多边形填充（扫描线 + 叉积内外判定，自动适配两种绕向）。"""
    pts = np.asarray(pts, dtype=float)
    area = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        area += x0 * y1 - x1 * y0
    sign = 1.0 if area >= 0 else -1.0
    x0, y0 = pts.min(axis=0)
    x1, y1 = pts.max(axis=0)
    x0i, y0i = max(0, int(x0)), max(0, int(y0))
    x1i, y1i = min(im.shape[1], int(x1) + 1), min(im.shape[0], int(y1) + 1)
    if x1i <= x0i or y1i <= y0i:
        return
    xx, yy = np.meshgrid(np.arange(x0i, x1i), np.arange(y0i, y1i))
    inside = np.ones(xx.shape, dtype=bool)
    n = len(pts)
    for i in range(n):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % n]
        inside &= sign * ((bx - ax) * (yy - ay) - (by - ay) * (xx - ax)) >= 0
    im[y0i:y1i, x0i:x1i][inside] = col


def poly_free(im, pts, col):
    """任意（含凹）多边形填充，奇偶规则扫描线。"""
    pts = np.asarray(pts, dtype=float)
    x0i, y0i = max(0, int(pts[:, 0].min())), max(0, int(pts[:, 1].min()))
    x1i, y1i = min(im.shape[1], int(pts[:, 0].max()) + 1), min(im.shape[0], int(pts[:, 1].max()) + 1)
    if x1i <= x0i or y1i <= y0i:
        return
    xx, yy = np.meshgrid(np.arange(x0i, x1i) + 0.5, np.arange(y0i, y1i) + 0.5)
    inside = np.zeros(xx.shape, dtype=bool)
    n = len(pts)
    for i in range(n):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % n]
        cond = ((ay > yy) != (by > yy))
        with np.errstate(divide="ignore", invalid="ignore"):
            xint = (bx - ax) * (yy - ay) / (by - ay + 1e-9) + ax
        inside ^= cond & (xx < xint)
    im[y0i:y1i, x0i:x1i][inside] = col


def text(im, s, cx, cy, scale, col):
    """以 (cx, cy) 为中心绘制 5x7 点阵文字，scale 为单点像素尺寸。"""
    gap = scale * 1.0
    total_w = (len(s) * 5 + (len(s) - 1) * 1) * scale
    x = cx - total_w / 2
    y = cy - 3.5 * scale
    dot = max(1, int(scale * 0.94))
    for ch in s:
        rows = FONT.get(ch)
        if rows:
            for r, row in enumerate(rows):
                for c, bit in enumerate(row):
                    if bit == "1":
                        rect(im, x + c * scale, y + r * scale,
                             x + c * scale + dot, y + r * scale + dot, col)
        x += 5 * scale + gap


def battery(im, cx, cy, pct, col):
    """电量表：外框 + 5 格 + 右侧百分比文字。"""
    bw, bh = 100, 50
    x0, y0 = cx - bw / 2 - 26, cy - bh / 2
    rect(im, x0, y0, x0 + 3, y0 + bh, col)                     # 左框
    rect(im, x0, y0, x0 + bw, y0 + 3, col)                     # 上框
    rect(im, x0, y0 + bh - 3, x0 + bw, y0 + bh, col)           # 下框
    rect(im, x0 + bw, y0 + 11, x0 + bw + 8, y0 + bh - 11, col)  # 正极
    filled = max(1, int(round(pct / 20.0)))
    for i in range(5):
        bx = x0 + 5 + i * (bw - 8) / 5
        if i < filled:
            rect(im, bx + 2, y0 + 6, bx + (bw - 8) / 5 - 2, y0 + bh - 6, col)
    text(im, "%d%%" % pct, cx, cy + 46, 4, col)


def heart(im, cx, cy, s, col):
    disc(im, cx - s * 0.5, cy - s * 0.35, s * 0.52, col)
    disc(im, cx + s * 0.5, cy - s * 0.35, s * 0.52, col)
    poly(im, [(cx - s * 1.0, cy - s * 0.25), (cx + s * 1.0, cy - s * 0.25),
              (cx, cy + s * 1.05)], col)


def star(im, cx, cy, s, col):
    pts = []
    for i in range(10):
        a = -np.pi / 2 + i * np.pi / 5
        r = s if i % 2 == 0 else s * 0.44
        pts.append((cx + r * np.cos(a), cy + r * np.sin(a)))
    poly_free(im, pts, col)


def note(im, cx, cy, s, col):
    ring(im, cx - s * 0.5, cy + s * 0.55, s * 0.45, s * 0.18, col)
    disc(im, cx - s * 0.5, cy + s * 0.55, s * 0.2, col)
    line(im, (cx - s * 0.08, cy + s * 0.55), (cx - s * 0.08, cy - s * 0.8), s * 0.14, col)
    line(im, (cx - s * 0.08, cy - s * 0.8), (cx + s * 0.55, cy - s * 0.55), s * 0.14, col)


def face_eyes(im, col, lx=-46, rx=46, cy=-18, r=26):
    disc(im, 128 + lx, 128 + cy, r, col)
    disc(im, 128 + rx, 128 + cy, r, col)


def expr_happy(im, col):
    # ^_^ ：闭眼弧线朝上，嘴巴弧线朝下（y 轴向下，0.5π 为下方）
    arc(im, 128 - 46, 128 - 26, 27, np.pi * 1.02, np.pi * 1.98, 8, col)
    arc(im, 128 + 46, 128 - 26, 27, np.pi * 1.02, np.pi * 1.98, 8, col)
    arc(im, 128, 128 + 40, 36, np.pi * 0.18, np.pi * 0.82, 9, col)


def expr_alert(im, col):
    line(im, (128, 128 - 78), (128, 128 + 20), 22, col)
    disc(im, 128, 128 + 58, 14, col)


def expr_question(im, col):
    text(im, "?", 128, 128, 16, col)


def expr_panic(im, col):
    ring(im, 128 - 48, 128 - 14, 30, 10, col)
    ring(im, 128 + 48, 128 - 14, 30, 10, col)
    disc(im, 128 - 48, 128 - 14, 10, col)
    disc(im, 128 + 48, 128 - 14, 10, col)
    rect(im, 128 - 34, 128 + 46, 128 + 34, 128 + 56, col)


def expr_dead(im, col):
    line(im, (128 - 66, 128 - 40), (128 - 26, 128 + 4), 10, col)
    line(im, (128 - 26, 128 - 40), (128 - 66, 128 + 4), 10, col)
    line(im, (128 + 26, 128 - 40), (128 + 66, 128 + 4), 10, col)
    line(im, (128 + 66, 128 - 40), (128 + 26, 128 + 4), 10, col)
    line(im, (128 - 34, 128 + 52), (128 + 34, 128 + 52), 9, col)


def expr_cool(im, col):
    # ; ) 单眼闭合 + 嘴角上扬
    arc(im, 128 - 46, 128 - 22, 25, np.pi * 1.08, np.pi * 1.92, 8, col)
    disc(im, 128 + 46, 128 - 30, 20, col)
    line(im, (128 + 12, 128 - 30), (128 + 46, 128 - 30), 7, col)
    arc(im, 128, 128 + 36, 34, np.pi * 0.18, np.pi * 0.72, 9, col)


def expr_heart(im, col):
    heart(im, 128, 128 - 6, 52, col)


def expr_lowbat(im, col):
    battery(im, 128, 128, 12, col)


def expr_awkward(im, col):
    for i in range(3):
        disc(im, 128 - 56 + i * 56, 128 + 6, 11, col)
    line(im, (128 - 40, 128 + 56), (128 + 40, 128 + 56), 8, col)


def expr_rage(im, col):
    line(im, (128 - 76, 128 - 60), (128 - 20, 128 - 34), 9, col)
    line(im, (128 + 76, 128 - 60), (128 + 20, 128 - 34), 9, col)
    disc(im, 128 - 46, 128 - 24, 18, col)
    disc(im, 128 + 46, 128 - 24, 18, col)
    rect(im, 128 - 44, 128 + 34, 128 + 44, 128 + 78, col)
    text(im, "!", 128 + 92, 128 - 70, 6, col)


def expr_note(im, col):
    note(im, 128, 128, 52, col)


def expr_star(im, col):
    star(im, 128 - 50, 128, 44, col)
    star(im, 128 + 50, 128, 44, col)


def expr_zzz(im, col):
    text(im, "z", 90, 90, 12, col)
    text(im, "z", 136, 128, 16, col)
    text(im, "z", 196, 178, 20, col)


def expr_glitch(im, col):
    rng = np.random.default_rng(7)
    for _ in range(28):
        x = int(rng.integers(10, 210))
        y = int(rng.integers(10, 210))
        w = int(rng.integers(20, 90))
        h = int(rng.integers(4, 26))
        c = MAGENTA if rng.random() < 0.6 else col
        rect(im, x, y, x + w, y + h, c)
    for _ in range(6):
        y = int(rng.integers(10, 240))
        rect(im, 6, y, 250, y + 3, WHITE)


def expr_full(im, col):
    battery(im, 128, 128, 100, col)


def expr_off(im, col):
    pass


EXPRESSIONS = [
    ("happy", expr_happy, GREEN),
    ("alert", expr_alert, WHITE),
    ("question", expr_question, GREEN),
    ("panic", expr_panic, GREEN),
    ("dead", expr_dead, GREEN),
    ("cool", expr_cool, GREEN),
    ("heart", expr_heart, MAGENTA),
    ("lowbat", expr_lowbat, RED),
    ("awkward", expr_awkward, GREEN),
    ("rage", expr_rage, MAGENTA),
    ("note", expr_note, GREEN),
    ("star", expr_star, AMBER),
    ("zzz", expr_zzz, GREEN),
    ("glitch", expr_glitch, MAGENTA),
    ("full", expr_full, GREEN),
    ("off", expr_off, GREEN),
]


def build_pixels():
    atlas = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    for idx, (name, fn, col) in enumerate(EXPRESSIONS):
        row, col_i = divmod(idx, GRID)
        cell = np.zeros((CELL, CELL, 3), dtype=np.float32)
        fn(cell, col)
        # 扫描线：LED 颗粒感
        cell[::5] *= 0.55
        cell[2::5] *= 0.85
        # 屏幕暗角
        yy, xx = np.mgrid[0:CELL, 0:CELL]
        d = np.sqrt((xx - CELL / 2) ** 2 + (yy - CELL / 2) ** 2) / (CELL / 2)
        cell *= np.clip(1.05 - 0.35 * d, 0.55, 1.0)[..., None]
        atlas[row * CELL:(row + 1) * CELL, col_i * CELL:(col_i + 1) * CELL] = cell
    return atlas


def cell_uv(idx, inset=0.004, aspect=1.0):
    """返回第 idx 个表情的 UV 矩形 (u0, v0, u1, v1)。

    aspect 为屏幕的宽高比：按比例裁掉格子的上下或左右边缘，
    保证圆形表情贴到长方形屏幕上不会被拉伸。
    """
    row, col_i = divmod(idx, GRID)
    du = dv = 1.0 / GRID
    u0 = col_i * du
    v0 = 1.0 - (row + 1) * dv
    if aspect >= 1.0:
        crop = dv * (1.0 - 1.0 / aspect)
        v0 += crop / 2
        dv -= crop
    else:
        crop = du * (1.0 - aspect)
        u0 += crop / 2
        du -= crop
    return (u0 + inset, v0 + inset, u0 + du - inset, v0 + dv - inset)


def expression_index(name):
    for i, (n, _, _) in enumerate(EXPRESSIONS):
        if n == name:
            return i
    raise KeyError(name)


def save_png(bpy, path):
    """把图集写入 Blender 图像数据块并保存为 PNG（同时打包进 .blend）。"""
    pixels = build_pixels()
    # Blender 的 pixels 缓冲区自下而上，需要翻转一次
    pixels = np.flipud(pixels)
    img = bpy.data.images.new("LED_ATLAS", SIZE, SIZE, alpha=False)
    rgba = np.ones((SIZE, SIZE, 4), dtype=np.float32)
    rgba[..., :3] = pixels
    img.pixels.foreach_set(rgba.ravel())
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    return img
