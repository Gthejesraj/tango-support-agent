"""Draw the README figures as plain black and white SVG. Run: python scripts/figures.py"""

from html import escape
from pathlib import Path

OUT = Path(__file__).parents[1] / "docs" / "img"
FONT = "font-family=\"'Times New Roman', Times, 'Liberation Serif', serif\""


class Figure:
    def __init__(self, w, h):
        self.w, self.h, self.parts = w, h, []

    def text(self, x, y, s, size=15, anchor="middle", style=""):
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" {style}>{escape(s)}</text>')

    def box(self, x, y, w, h, title, sub="", model=False):
        fill = "#e4e4e4" if model else "#fff"
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="#000" stroke-width="1.3"/>')
        lines = [title, *([sub] if isinstance(sub, str) and sub else sub or [])]
        top = y + h / 2 - (len(lines) - 1) * 9 + 5
        for i, line in enumerate(lines):
            self.text(x + w / 2, top + i * 18, line, 16 if i == 0 else 14, style='font-weight="bold"' if i == 0 else "")

    def group(self, x, y, w, h, label):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="#000" stroke-width="1" stroke-dasharray="7 4"/>')
        self.text(x + 10, y + h - 10, label, 14, "start", 'font-style="italic"')

    def line(self, points, both=False, label="", at=None, anchor="middle"):
        d = "M" + " L".join(f"{x} {y}" for x, y in points)
        self.parts.append(f'<path d="{d}" fill="none" stroke="#000" stroke-width="1.3" marker-end="url(#a)"{" marker-start=" + chr(34) + "url(#a)" + chr(34) if both else ""}/>')
        if label:
            self.text(*at, label, 13.5, anchor)

    def save(self, name, title):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" {FONT} role="img"><title>{escape(title)}</title>'
               '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 1 L10 5 L0 9 z"/></marker></defs>'
               f'<rect width="{self.w}" height="{self.h}" fill="#fff"/>{"".join(self.parts)}</svg>\n')
        (OUT / name).write_text(svg, encoding="utf-8")


def architecture():
    f = Figure(1000, 590)
    # data and tools
    f.box(270, 24, 160, 60, "Help articles", "BM25 search")
    f.box(490, 24, 180, 60, "Support tools", "MCP, business limits")
    f.box(740, 24, 180, 60, "Account database", "PostgreSQL, ledger")
    f.line([(490, 54), (430, 54)], both=True)
    f.line([(670, 54), (740, 54)], both=True)
    # agent
    f.group(194, 150, 766, 290, "Support agent (LangGraph)")
    top, low, w, h = 186, 336, 150, 62
    xs = [205, 395, 585, 775]
    f.box(xs[0], top, w, h, "1. Understand", "intent, language", True)
    f.box(xs[1], top, w, h, "2. Look up", "account, articles")
    f.box(xs[2], top, w, h, "3. Decide", "next move", True)
    f.box(xs[3], top, w, h, "4. Policy gate", "rules P1 to P8")
    f.box(xs[3], low, w, h, "5. Act", "then read back")
    f.box(xs[2], low, w, h, "6. Write reply", "member's language", True)
    f.box(xs[1], low, w, h, "7. Check reply", "against the ledger")
    for i in range(3):
        f.line([(xs[i] + w, top + 31), (xs[i + 1], top + 31)])
    f.line([(xs[3] + 105, top + h), (xs[3] + 105, low)], label="yes, verify,", at=(xs[3] + 100, 286), anchor="end")
    f.text(xs[3] + 100, 302, "hand off", 13.5, "end")
    f.line([(xs[3] + 20, top + h), (xs[3] + 20, 270), (xs[2] + 110, 270), (xs[2] + 110, low)], label="explain, ask, offer", at=(xs[2] + 104, 266), anchor="end")
    f.line([(xs[3], low + 31), (xs[2] + w, low + 31)])
    f.line([(xs[2], low + 31), (xs[1] + w, low + 31)])
    f.line([(xs[1] + 75, low), (xs[1] + 75, 308), (xs[2] + 40, 308), (xs[2] + 40, low)], label="fail: rewrite", at=(xs[1] + 122, 302))
    # tool access
    f.line([(xs[1] + 75, top), (xs[1] + 75, 120), (540, 120), (540, 84)], both=True, label="read", at=(505, 114))
    f.line([(xs[3] + w, low + 31), (942, low + 31), (942, 120), (620, 120), (620, 84)], both=True, label="write", at=(660, 114))
    # member
    f.box(24, top, 110, low + h - top, "Member", "any language")
    f.line([(134, top + 31), (xs[0], top + 31)], label="message", at=(164, top + 24))
    f.line([(xs[1], low + 31), (134, low + 31)], label="pass: reply", at=(262, low + 24))
    # person
    f.box(395, 494, 190, 62, "Translate", "numbers and codes checked", True)
    f.box(775, 494, 150, 62, "Support person", "own language")
    f.line([(79, low + h), (79, 525), (395, 525)], both=True, label="after a takeover", at=(235, 518))
    f.line([(585, 525), (775, 525)], both=True)
    f.line([(850, low + h), (850, 494)], label="handoff brief", at=(844, 468), anchor="end")
    # key
    f.box(24, 24, 22, 16, "", model=True)
    f.text(54, 37, "language model", 13.5, "start")
    f.box(24, 50, 22, 16, "")
    f.text(54, 63, "program code", 13.5, "start")
    f.save("fig1-architecture.svg", "System architecture of the StreamCo support agent")


def evaluation():
    f = Figure(1000, 270)
    f.box(20, 100, 140, 62, "Scenario", "situation, style")
    f.box(210, 100, 150, 62, "Simulated member", "goal and mood", True)
    f.box(430, 100, 150, 62, "Agent", "version A, B or C")
    f.box(650, 24, 150, 62, "Judge", "what was claimed", True)
    f.box(650, 178, 150, 62, "Ledger", "what changed")
    f.box(850, 100, 130, 62, "Scorer", "claims vs. ledger")
    f.line([(160, 131), (210, 131)])
    f.line([(360, 131), (430, 131)], both=True)
    f.line([(505, 100), (505, 55), (650, 55)], label="transcript", at=(578, 48))
    f.line([(505, 162), (505, 209), (650, 209)], label="changes", at=(578, 202))
    f.line([(800, 55), (915, 55), (915, 100)])
    f.line([(800, 209), (915, 209), (915, 162)])
    f.save("fig2-evaluation.svg", "Evaluation method")


architecture()
evaluation()
