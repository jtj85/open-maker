"""The icon of the personal version: a castle on a cloud, drawn here. Run it again to change it."""
import sys
from PIL import Image, ImageDraw
K = 4; N = 512 * K
def s(*v): return [x * K for x in v]
img = Image.new("RGBA", (N, N), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
d.rounded_rectangle(s(16, 16, 496, 496), radius=108 * K, fill=(26, 60, 170, 255))
d.rounded_rectangle(s(16, 16, 496, 300), radius=108 * K, fill=(36, 82, 214, 255))
d.rectangle(s(16, 200, 496, 380), fill=(26, 60, 170, 255))
d.rectangle(s(16, 200, 496, 300), fill=(31, 71, 192, 255))
WHITE, SHADE, ROOF, FLAG, DARK = (246, 244, 236, 255), (214, 212, 204, 255), (255, 190, 60, 255), (255, 110, 80, 255), (26, 60, 170, 255)
def tower(x0, x1, top, base, shade=False):
    c = SHADE if shade else WHITE
    d.rectangle(s(x0, top, x1, base), fill=c)
    w = (x1 - x0) / 5
    for i in (0, 2, 4): d.rectangle(s(x0 + i * w, top - 22, x0 + (i + 1) * w, top), fill=c)
def roof(x0, x1, base, tip):
    d.polygon(s(x0 - 10, base, x1 + 10, base, (x0 + x1) / 2, tip), fill=ROOF)
    m = (x0 + x1) / 2
    d.rectangle(s(m - 3, tip - 44, m + 3, tip + 6), fill=WHITE); d.polygon(s(m + 3, tip - 44, m + 44, tip - 30, m + 3, tip - 16), fill=FLAG)
# cloud
for cx, cy, r in ((120, 392, 46), (190, 404, 54), (262, 408, 58), (334, 404, 54), (396, 392, 46)): d.ellipse(s(cx - r, cy - r, cx + r, cy + r), fill=WHITE)
d.rounded_rectangle(s(96, 392, 420, 448), radius=28 * K, fill=WHITE)
# castle
tower(176, 336, 250, 372)                       # the wall between
tower(104, 196, 196, 372, shade=False); tower(316, 408, 196, 372)
roof(104, 196, 174, 96); roof(316, 408, 174, 96)
d.rectangle(s(196, 250, 200, 372), fill=SHADE); d.rectangle(s(312, 250, 316, 372), fill=SHADE)
# gate and windows
d.rounded_rectangle(s(226, 292, 286, 400), radius=30 * K, fill=DARK); d.rectangle(s(226, 330, 286, 372), fill=DARK)
for x in (150, 362): d.rounded_rectangle(s(x - 13, 232, x + 13, 290), radius=13 * K, fill=DARK)
# the layers of a print, on the cloud
for y in (414, 428): d.rounded_rectangle(s(150, y, 362, y + 5), radius=3 * K, fill=SHADE)
big = img.resize((512, 512), Image.LANCZOS)
out = sys.argv[1]
big.save(out + "/personal.png")
big.save(out + "/personal.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
big.resize((64, 64), Image.LANCZOS).save(sys.argv[2] + "/icon-64.png"); print("ok")
