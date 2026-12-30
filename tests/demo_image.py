"""The demo picture of the manual's Save Image screenshot (a sunset over hills, 1024 x 768), written to the path given.
tests/shot_readme.cjs uses input/rg_demo.png when it is there; tests/setup_real_comfy.sh makes it with this."""
import math
import sys

from PIL import Image, ImageDraw

W, H = 1024, 768
im = Image.new("RGB", (W, H))
px = im.load()
top, bottom = (246, 169, 108), (167, 122, 156)
for y in range(H):
    t = y / (H - 1)
    c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    for x in range(W):
        px[x, y] = c
d = ImageDraw.Draw(im)
d.ellipse((699, 151, 859, 311), fill=(253, 233, 160))
for base, amp, phase, colour, waves in ((480, 36, 0.4, (122, 90, 134), 2.2), (580, 44, 2.0, (82, 58, 98), 2.6), (680, 40, 4.1, (42, 33, 64), 2.4)):
    line = [(x, base + amp * math.sin(x / W * math.pi * waves + phase)) for x in range(0, W + 1, 8)]
    d.polygon(line + [(W, H), (0, H)], fill=colour)
im.save(sys.argv[1])
