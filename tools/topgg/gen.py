"""Build CodeClaimer Top.gg listing SVGs. Text is converted to paths so it renders the same everywhere."""
import base64, io, os
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from PIL import Image

OUT = "listing/topgg"
os.makedirs(OUT, exist_ok=True)
FD = "/usr/share/fonts/opentype/inter/"

SKY = "#3EB0D2"
NAVY = "#09428F"
DEEP = "#0A243F"
DEEP2 = "#0F2E4F"
LINE = "#1D4A73"
MUTED = "#9DB9D3"
WHITE = "#FFFFFF"
SLATE = "#4E5058"


class Font:
    def __init__(self, name):
        path = FD + name
        self.tt = TTFont(path)
        self.gs = self.tt.getGlyphSet()
        self.upm = self.tt["head"].unitsPerEm
        blob = hb.Blob.from_file_path(path)
        self.hbfont = hb.Font(hb.Face(blob))
        self.order = self.tt.getGlyphOrder()
        self.key = next(_KEYS)

    def shape(self, text):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hbfont, buf, {"kern": True, "liga": True})
        return buf.glyph_infos, buf.glyph_positions

    def width(self, text, size, track=0.0):
        infos, pos = self.shape(text)
        s = size / self.upm
        return sum(p.x_advance for p in pos) * s + track * size * max(len(infos) - 1, 0)

    def path(self, text, size, x, y, track=0.0, fill="#000"):
        infos, pos = self.shape(text)
        s = size / self.upm
        out = []
        cx = x
        r = lambda v: ("%.2f" % v).rstrip("0").rstrip(".")
        for info, p in zip(infos, pos):
            g = self.order[info.codepoint]
            gid = f"{self.key}{info.codepoint}"
            if gid not in DEFS:
                pen = SVGPathPen(self.gs, ntos=lambda v: str(int(round(v))))
                self.gs[g].draw(pen)
                DEFS[gid] = pen.getCommands()
            if DEFS[gid]:
                out.append(f'<use href="#{gid}" x="{round((cx + p.x_offset * s) / s)}" y="{round(-(y - p.y_offset * s) / s)}"/>')
            cx += p.x_advance * s + track * size
        return f'<g fill="{fill}" transform="scale({s:.6f} {-s:.6f})">' + "".join(out) + "</g>"


DEFS = {}
_KEYS = iter("abcdefgh")


BLACK = Font("InterDisplay-Black.otf")
XBOLD = Font("InterDisplay-ExtraBold.otf")
BOLD = Font("InterDisplay-Bold.otf")
SEMI = Font("Inter-SemiBold.otf")
MED = Font("InterDisplay-Medium.otf")


def text(font, s, size, x, y, fill, track=0.0, anchor="start"):
    if anchor != "start":
        w = font.width(s, size, track)
        x = x - (w if anchor == "end" else w / 2)
    return font.path(s, size, x, y, track, fill)


def png_b64(img, size):
    img = img.resize((size, size), Image.LANCZOS).quantize(64, method=Image.Quantize.FASTOCTREE)
    b = io.BytesIO()
    img.save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


CLAW_D = open("tools/topgg/claw.d").read()
CLAW_NAVY, CLAW_SKY, CLAW_GREY = NAVY, SKY, "#9A9CA6"


def claw(x, y, size, color):
    k = size / 1024
    return f'<path fill="{color}" fill-rule="evenodd" transform="translate({x:.1f} {y:.1f}) scale({k:.4f})" d="{CLAW_D}"/>'


def svg(w, h, body, style=""):
    st = f"<style>{style}</style>" if style else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h}" width="{w}" height="{h}">{st}{body}</svg>')


def save(name, data):
    if DEFS:
        defs = "<defs>" + "".join(f'<path id="{k}" d="{v}"/>' for k, v in DEFS.items() if v) + "</defs>"
        i = data.index(">", data.index("<svg")) + 1
        data = data[:i] + defs + data[i:]
    DEFS.clear()
    with open(f"{OUT}/{name}", "w") as f:
        f.write(data)
    print(name, len(data) // 1024, "KB")


# ---------- HERO ----------
def hero():
    W, H = 1200, 600
    b = [f'<defs><clipPath id="tile"><rect x="742" y="96" width="378" height="378" rx="44"/></clipPath>'
         f'<radialGradient id="glow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="{SKY}" stop-opacity="0.32"/>'
         f'<stop offset="1" stop-color="{SKY}" stop-opacity="0"/></radialGradient>'
         f'<linearGradient id="fade" x1="0" x2="1"><stop offset="0" stop-color="{DEEP}"/><stop offset="0.55" stop-color="{DEEP}" stop-opacity="0"/></linearGradient></defs>',
         f'<rect width="{W}" height="{H}" rx="28" fill="{DEEP}"/>']
    # grid on the right half
    grid = []
    for gx in range(600, W, 50):
        grid.append(f'M{gx} 0V{H}')
    for gy in range(0, H, 50):
        grid.append(f'M560 {gy}H{W}')
    b.append(f'<path d="{" ".join(grid)}" stroke="#FFFFFF" stroke-opacity="0.045" stroke-width="1"/>')
    b.append(f'<rect x="540" width="300" height="{H}" fill="url(#fade)"/>')
    b.append(f'<circle cx="931" cy="285" r="300" fill="url(#glow)"/>')
    b.append(f'<rect x="0" y="0" width="16" height="{H}" fill="{SKY}"/>')
    # copy
    b.append(text(SEMI, "CODECLAIMER", 20, 84, 132, SKY, track=0.32))
    b.append(text(BLACK, "One code.", 86, 80, 238, WHITE, track=-0.02))
    b.append(text(BLACK, "One winner.", 86, 80, 330, WHITE, track=-0.02))
    b.append(text(BLACK, "Zero chaos.", 86, 80, 422, SKY, track=-0.02))
    b.append(f'<rect x="84" y="458" width="96" height="9" fill="{SKY}"/>')
    b.append(text(MED, "Private code drops and raffles for Discord.", 27, 84, 520, "#C8DCEC"))
    # tile with dangling claw
    b.append(f'<rect x="742" y="96" width="378" height="378" rx="44" fill="{SKY}"/>')
    b.append(f'<g clip-path="url(#tile)"><g class="bob">{claw(742,84,378,CLAW_NAVY)}</g></g>')
    # hidden code pill
    b.append(f'<rect x="742" y="500" width="378" height="60" rx="30" fill="{DEEP2}" stroke="{LINE}" stroke-width="2"/>')
    # lock
    b.append(f'<g transform="translate(774 514)"><rect x="0" y="12" width="24" height="19" rx="4" fill="{SKY}"/>'
             f'<path d="M5 13V9a7 7 0 0 1 14 0v4" fill="none" stroke="{SKY}" stroke-width="4"/></g>')
    dots = []
    x0 = 824
    for grp in range(3):
        for i in range(5):
            cx = x0 + grp * 92 + i * 15
            dots.append(f'<circle class="d d{(grp*5+i)%5}" cx="{cx}" cy="530" r="5" fill="{MUTED}"/>')
    b += dots
    style = (".bob{animation:bob 3.2s ease-in-out infinite;transform-origin:931px 96px}"
             "@keyframes bob{0%,100%{transform:translateY(0) rotate(0deg)}50%{transform:translateY(10px) rotate(-1.2deg)}}"
             ".d{animation:tw 2.2s ease-in-out infinite}.d1{animation-delay:.2s}.d2{animation-delay:.4s}"
             ".d3{animation-delay:.6s}.d4{animation-delay:.8s}"
             f"@keyframes tw{{0%,100%{{fill:{MUTED}}}50%{{fill:{SKY}}}}}")
    # replace bad clip trick line
    body = '<defs><clipPath id="all"><rect width="1200" height="600" rx="28"/></clipPath></defs><g clip-path="url(#all)">' + "".join(b) + "</g>"
    save("hero.svg", svg(W, H, body, style))


# ---------- BUTTONS ----------
def button(name, label, kind, pad=12):
    """Pill button with transparent padding baked in, since Top.gg strips cell padding."""
    W, H = 300, 72
    P = pad
    if kind == "fill":
        bg = f'<rect x="1" y="{P+1}" width="{W-2}" height="{H-2}" rx="36" fill="{SKY}"/>'
        fg = NAVY
    else:
        bg = f'<rect x="2" y="{P+2}" width="{W-4}" height="{H-4}" rx="34" fill="{DEEP}" stroke="{SKY}" stroke-width="3"/>'
        fg = WHITE
    t = text(BOLD, label, 21, W / 2, P + 44, fg, track=0.12, anchor="middle")
    save(name, svg(W, H + 2 * P, bg + t))


# ---------- SECTION HEADERS ----------
def header(name, num, title, top=88, bottom=32):
    """Section header with spacing baked in: top padding separates sections, bottom padding separates header from content."""
    W, H = 1200, 110
    T = top
    b = [f'<defs><clipPath id="hc"><rect y="{T}" width="{W}" height="{H}" rx="20"/></clipPath></defs><g clip-path="url(#hc)">',
         f'<rect y="{T}" width="{W}" height="{H}" fill="{DEEP}"/>',
         f'<rect y="{T}" width="12" height="{H}" fill="{SKY}"/></g>']
    b.append(text(BOLD, num, 24, 48, T + 66, SKY, track=0.08))
    tw = BLACK.width(title, 40, 0.04)
    b.append(text(BLACK, title, 40, 108, T + 70, WHITE, track=0.04))
    lx = 108 + tw + 32
    if lx < W - 60:
        b.append(f'<rect x="{lx:.0f}" y="{T + 54}" width="{W-48-lx:.0f}" height="3" fill="{LINE}"/>')
        b.append(f'<rect x="{W-48-14}" y="{T + 49}" width="14" height="13" rx="2" fill="{SKY}"/>')
    save(name, svg(W, T + H + bottom, "".join(b)))


def spacer(name, h):
    save(name, svg(1200, h, ""))


# ---------- STATS ----------
def stats():
    W, H = 1200, 190
    cells = [("1", "WINNER PER CODE"), ("6", "CHALLENGE MODES"), ("20", "PRIZES PER RAFFLE"), ("0", "CODES SHOWN IN PUBLIC")]
    b = [f'<rect width="{W}" height="{H}" rx="24" fill="{DEEP}"/>']
    cw = W / 4
    for i, (n, l) in enumerate(cells):
        cx = cw * i + cw / 2
        b.append(text(BLACK, n, 84, cx, 112, SKY, anchor="middle"))
        b.append(text(SEMI, l, 15, cx, 150, MUTED, track=0.2, anchor="middle"))
        if i:
            b.append(f'<rect x="{cw*i:.0f}" y="40" width="2" height="{H-80}" fill="{LINE}"/>')
    save("stats.svg", svg(W, H, "".join(b)))


# ---------- STEPS ----------
def steps():
    W, H = 1200, 470
    cols = [
        ("01", "SHARE", ["Run /sharecode, /bulkshare", "or /raffle. Nobody sees", "the code during setup."], "pill"),
        ("02", "DROP", ["A claim card goes live", "with the claw. Members", "press Claim code."], "live"),
        ("03", "CLAIM", ["Only the winner sees the", "code. The card flips", "to Claimed for everyone."], "claimed"),
    ]
    gap = 24
    cw = (W - gap * 2) / 3
    b = []
    for i, (n, t, lines, vis) in enumerate(cols):
        x = i * (cw + gap)
        b.append(f'<rect x="{x:.1f}" y="0" width="{cw:.1f}" height="{H}" rx="24" fill="{DEEP}"/>')
        b.append(text(BLACK, n, 64, x + 36, 86, SKY if i < 2 else WHITE, track=-0.02))
        if i < 2:
            # arrow to next card
            ax = x + cw - 54
            b.append(f'<path d="M{ax} 64h24m-9 -9l9 9-9 9" fill="none" stroke="{LINE}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
        vx, vy, vs = x + 36, 120, 150
        if vis == "pill":
            b.append(f'<rect x="{vx}" y="{vy}" width="{cw-72:.0f}" height="{vs}" rx="18" fill="{DEEP2}" stroke="{LINE}" stroke-width="2"/>')
            b.append(text(SEMI, "ITEM", 13, vx + 24, vy + 40, MUTED, track=0.2))
            b.append(text(BOLD, "Hollow Knight", 24, vx + 24, vy + 70, WHITE))
            b.append(f'<rect x="{vx+24}" y="{vy+92}" width="{cw-120:.0f}" height="38" rx="10" fill="{DEEP}"/>')
            for k in range(3):
                for j in range(5):
                    b.append(f'<circle cx="{vx+44+k*74+j*12}" cy="{vy+111}" r="4" fill="{MUTED}"/>')
        else:
            tile = SKY if vis == "live" else NAVY
            cc = CLAW_NAVY if vis == "live" else CLAW_SKY
            b.append(f'<rect x="{vx}" y="{vy}" width="{vs}" height="{vs}" rx="22" fill="{tile}"/>')
            b.append(f'{claw(vx,vy,vs,cc)}')
            if vis == "claimed":
                cx, cy = vx + vs - 6, vy + vs - 6
                b.append(f'<circle cx="{cx}" cy="{cy}" r="26" fill="{WHITE}"/>'
                         f'<path d="M{cx-11} {cy}l7 7 14 -15" fill="none" stroke="{NAVY}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>')
            lab = "UP FOR GRABS" if vis == "live" else "THE CLAW GOT IT"
            b.append(text(SEMI, lab, 14, vx + vs + 22, vy + vs / 2 + 5, MUTED, track=0.18))
        b.append(text(BLACK, t, 34, x + 36, 340, WHITE, track=0.06))
        for k, ln in enumerate(lines):
            b.append(text(MED, ln, 21, x + 36, 382 + k * 29, "#C8DCEC"))
    save("steps.svg", svg(W, H, "".join(b)))


# ---------- STATE ROW ----------
def states():
    W, H = 1200, 250
    items = [("LIVE", "Up for grabs", SKY, CLAW_NAVY), ("CLAIMED", "The claw got it", NAVY, CLAW_SKY), ("EXPIRED", "Nothing left to grab", SLATE, CLAW_GREY)]
    b = [f'<rect width="{W}" height="{H}" rx="24" fill="{DEEP}"/>']
    cw = W / 3
    for i, (l, s, tile, cc) in enumerate(items):
        x = cw * i + 34
        b.append(f'<rect x="{x}" y="45" width="160" height="160" rx="24" fill="{tile}"/>')
        b.append(f'{claw(x, 45, 160, cc)}')
        b.append(text(BLACK, l, 28, x + 184, 118, WHITE, track=0.06))
        b.append(text(MED, s, 19, x + 184, 150, MUTED))
    save("states.svg", svg(W, H, "".join(b)))


# ---------- CTA ----------
def cta():
    W, H = 1200, 360
    b = [f'<defs><clipPath id="c"><rect width="{W}" height="{H}" rx="28"/></clipPath></defs>',
         f'<g clip-path="url(#c)"><rect width="{W}" height="{H}" fill="{SKY}"/>']
    grid = []
    for gx in range(0, W, 50):
        grid.append(f'M{gx} 0V{H}')
    for gy in range(0, H, 50):
        grid.append(f'M0 {gy}H{W}')
    b.append(f'<path d="{" ".join(grid)}" stroke="{NAVY}" stroke-opacity="0.08" stroke-width="1"/>')
    b.append(f'<g class="bob">{claw(790,-30,420,CLAW_NAVY)}</g></g>')
    b.append(text(SEMI, "READY WHEN YOU ARE", 18, 72, 92, NAVY, track=0.3))
    b.append(text(BLACK, "Got spare keys?", 66, 68, 172, DEEP, track=-0.02))
    b.append(text(BLACK, "Let the claw handle it.", 66, 68, 244, DEEP, track=-0.02))
    b.append(f'<rect x="72" y="276" width="300" height="56" rx="28" fill="{DEEP}"/>')
    b.append(text(BOLD, "ADD CODECLAIMER", 19, 222, 311, WHITE, track=0.12, anchor="middle"))
    style = (".bob{animation:bob 3.2s ease-in-out infinite;transform-origin:1000px 0px}"
             "@keyframes bob{0%,100%{transform:translateY(0) rotate(0deg)}50%{transform:translateY(10px) rotate(-1.5deg)}}")
    save("cta.svg", svg(W, H, "".join(b), style))


hero()
button("btn-add.svg", "ADD TO DISCORD", "fill")
button("btn-vote.svg", "VOTE ON TOP.GG", "line")
button("btn-support.svg", "SUPPORT SERVER", "line")
button("btn-kofi.svg", "SUPPORT ON KO-FI", "line")
for f, n, t in [("h-how.svg", "01", "HOW IT WORKS"), ("h-drop.svg", "02", "THREE WAYS TO DROP"),
                ("h-reveal.svg", "03", "PRIVATE REVEAL"), ("h-buried.svg", "04", "NO CODE GETS BURIED"),
                ("h-protect.svg", "05", "PROTECTIONS"), ("h-challenge.svg", "06", "CLAIM CHALLENGES"),
                ("h-mod.svg", "07", "MOD TOOLS"), ("h-commands.svg", "08", "COMMANDS")]:
    header(f, n, t)
spacer("sp-16.svg", 16)
spacer("sp-32.svg", 32)
spacer("sp-64.svg", 64)
spacer("sp-88.svg", 88)
stats()
steps()
cta()
