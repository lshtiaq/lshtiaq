#!/usr/bin/env python3
"""Regenerate assets/metro-map.svg and assets/language-stats.svg from live GitHub data.

Usage:  python scripts/build.py          (optional: set GITHUB_TOKEN to avoid rate limits)
Python standard library only. Language data = GitHub Languages API (Linguist),
summed in bytes across public, non-fork repositories.
"""
import base64, datetime, json, os, urllib.request

USER = "lshtiaq"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"
BG, MUTED, TEXT = "#0b0f12", "#7d8890", "#e6edf3"
# Linguist-style colours, lightened where the original disappears on a dark background
COLORS = {"JavaScript": "#f5e050", "TypeScript": "#3b82d6", "HTML": "#e8472b", "CSS": "#a371f7",
          "PHP": "#5865a8", "Python": "#3fb950", "Dockerfile": "#5b7c8a"}


def api(path):
    h = {"User-Agent": "profile-build"}
    if os.environ.get("GITHUB_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    return json.load(urllib.request.urlopen(urllib.request.Request("https://api.github.com" + path, headers=h), timeout=30))


def avatar_data_uri():
    """GitHub README SVGs cannot load external images, so the avatar is embedded as base64."""
    try:
        url = api(f"/users/{USER}")["avatar_url"] + "&s=240"
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "profile-build"}), timeout=30).read()
        return "data:image/jpeg;base64," + base64.b64encode(data).decode()
    except Exception as e:
        print("avatar download failed, using assets/avatar.png:", e)
        return "data:image/png;base64," + base64.b64encode(open(os.path.join(ASSETS, "avatar.png"), "rb").read()).decode()


SNAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "languages-snapshot.json")


def collect():
    """Live API data; falls back to the last saved snapshot if the API is rate-limited/offline."""
    try:
        repos = [r for r in api(f"/users/{USER}/repos?per_page=100") if not r["fork"] and r["name"].lower() != USER]
        per_repo = {}
        for r in repos:
            langs = api(f"/repos/{USER}/{r['name']}/languages")
            if langs:
                per_repo[r["name"]] = langs
        json.dump({"fetched": datetime.date.today().isoformat(), "repos": per_repo}, open(SNAP, "w"), indent=1)
    except Exception as e:
        print("GitHub API unavailable (%s); using languages-snapshot.json" % e)
        per_repo = json.load(open(SNAP))["repos"]
    totals = {}
    for langs in per_repo.values():
        for k, v in langs.items():
            totals[k] = totals.get(k, 0) + v
    return totals, per_repo


def top_repo(per_repo, lang):
    return max(per_repo, key=lambda n: per_repo[n].get(lang, 0))


def short(name, n=16):
    return name if len(name) <= n else name[:n] + "\u2026"


def ink(hex_):
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return "#14181c" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"


def mb(b):
    return f"{b / 1e6:.2f} MB" if b >= 1e5 else f"{b / 1e3:.1f} KB" if b >= 1e3 else f"{b} B"


CSS = """
.ln{fill:none;stroke-width:10;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:1 1;animation:draw 1.8s cubic-bezier(.4,0,.2,1) backwards}
@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
.st{transform-box:fill-box;transform-origin:center;animation:pop .6s cubic-bezier(.3,1.5,.5,1) backwards}
@keyframes pop{from{opacity:0;transform:scale(.3)}to{opacity:1;transform:scale(1)}}
.fade{animation:fade .8s ease-out backwards}
@keyframes fade{from{opacity:0}to{opacity:1}}
.pulse{fill:none;transform-box:fill-box;transform-origin:center;animation:pulse 2.8s ease-out infinite}
@keyframes pulse{0%{opacity:.8;transform:scale(1)}100%{opacity:0;transform:scale(2.3)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
"""
DEFS = f"""<defs><filter id="g" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="4"/></filter>
<filter id="g2" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<pattern id="grid" width="30" height="30" patternUnits="userSpaceOnUse"><path d="M30 0H0V30" fill="none" stroke="#ffffff" stroke-opacity=".025"/></pattern>
<clipPath id="av"><circle cx="450" cy="265" r="27"/></clipPath></defs>"""

# (language, side, path, station x, station y)  left = travels to the interchange, right = leaves it
LAYOUT = [
    ("JavaScript", "L", "M120,120 H290 L450,265", 215, 120),
    ("HTML", "L", "M120,190 H345 L450,265", 235, 190),
    ("PHP", "L", "M120,380 H330 L450,265", 230, 380),
    ("TypeScript", "R", "M450,265 L570,150 H780", 680, 150),
    ("CSS", "R", "M450,265 L478,237 H780", 650, 237),
    ("Python", "R", "M450,265 L570,380 H780", 680, 380),
]


def metro(per_repo, totals, avatar):
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="470" viewBox="0 0 900 470" role="img" aria-label="Metro map of @{USER}: each line is a language, each stop a repository">',
         f"<title>@{USER} — language lines and repository stops</title><style>{CSS}</style>{DEFS}",
         f'<rect width="900" height="470" rx="16" fill="{BG}"/><rect width="900" height="470" rx="16" fill="url(#grid)"/><rect x=".5" y=".5" width="899" height="469" rx="16" fill="none" stroke="#1f262b"/>',
         f'<text x="36" y="42" font-family="{FONT}" font-size="12" letter-spacing="3" fill="#3fb950">DEV TRANSIT \u00b7 @{USER.upper()}</text>',
         f'<text x="36" y="78" font-family="{SANS}" font-size="28" font-weight="700" fill="{TEXT}">Building the route, one repository at a time</text>']
    active = [x for x in LAYOUT if x[0] in totals]
    # glow layer + crisp lines
    o.append('<g filter="url(#g)" opacity=".45">' + "".join(f'<path class="ln" pathLength="1" d="{d}" stroke="{COLORS[l]}" style="animation-delay:{i*.25:.2f}s"/>' for i, (l, s, d, *_r) in enumerate(active)) + "</g>")
    o.append("<g>" + "".join(f'<path class="ln" pathLength="1" d="{d}" stroke="{COLORS[l]}" style="animation-delay:{i*.25:.2f}s"/>' for i, (l, s, d, *_r) in enumerate(active)) + "</g>")
    # stations
    for i, (l, s, d, x, y) in enumerate(active):
        c, delay = COLORS[l], 1.4 + i * .25
        o.append(f'<g style="animation-delay:{delay:.2f}s" class="fade"><circle class="pulse" cx="{x}" cy="{y}" r="9" stroke="{c}" stroke-width="2" style="animation-delay:{delay:.2f}s"/>'
                 f'<circle class="st" cx="{x}" cy="{y}" r="9" fill="{BG}" stroke="{c}" stroke-width="4.5" filter="url(#g2)" style="animation-delay:{delay:.2f}s"/>'
                 f'<text x="{x}" y="{y-18}" text-anchor="middle" font-family="{SANS}" font-size="12" font-weight="600" fill="{TEXT}">{short(top_repo(per_repo, l))}</text></g>')
    # trains
    for i, (l, s, d, *_r) in enumerate(active):
        o.append(f'<g filter="url(#g2)"><rect x="-11" y="-5" width="22" height="10" rx="5" fill="#f0f6fc" stroke="{COLORS[l]}" stroke-width="2.5" opacity="0">'
                 f'<set attributeName="opacity" to="1" begin="{2.4 + i*.9:.1f}s"/><animateMotion path="{d}" dur="{6.5 + i*.7:.1f}s" begin="{2.4 + i*.9:.1f}s" repeatCount="indefinite" rotate="auto"/></rect></g>')
    # terminal pills
    for l, s, d, *_r in active:
        c = COLORS[l]
        x = 34 if s == "L" else 766
        o.append(f'<g class="fade" style="animation-delay:.2s"><rect x="{x}" y="{(120 if l=="JavaScript" else 190 if l=="HTML" else 380 if l=="PHP" else 150 if l=="TypeScript" else 237 if l=="CSS" else 380)-14}" width="100" height="28" rx="14" fill="{c}"/>'
                 f'<text x="{x+50}" y="{(120 if l=="JavaScript" else 190 if l=="HTML" else 380 if l=="PHP" else 150 if l=="TypeScript" else 237 if l=="CSS" else 380)+4}" text-anchor="middle" font-family="{FONT}" font-size="11" font-weight="700" letter-spacing="1" fill="{ink(c)}">{l.upper()}</text></g>')
    # interchange
    o.append(f'<g class="fade" style="animation-delay:1s"><circle class="pulse" cx="450" cy="265" r="36" stroke="#3fb950" stroke-width="2"/>'
             f'<circle cx="450" cy="265" r="36" fill="{BG}" stroke="#2ea043" stroke-width="2"/>'
             f'<image href="{avatar}" x="423" y="238" width="54" height="54" clip-path="url(#av)" preserveAspectRatio="xMidYMid slice"/>'
             f'<circle cx="450" cy="265" r="29" fill="none" stroke="#fff" stroke-width="4"/>'
             f'<rect x="402" y="305" width="96" height="26" rx="13" fill="{BG}" stroke="#30363d"/>'
             f'<text x="450" y="322.5" text-anchor="middle" font-family="{FONT}" font-size="13" font-weight="700" fill="#fff">@{USER}</text></g>')
    o.append(f'<text x="36" y="446" font-family="{FONT}" font-size="10.5" fill="{MUTED}">lines = languages \u00b7 stops = repositories (largest contributor per language) \u00b7 data: GitHub API</text></svg>')
    return "\n".join(o)


def stats(totals, per_repo):
    rows = sorted(totals.items(), key=lambda kv: -kv[1])
    total = sum(totals.values())
    h = 150 + len(rows) * 50 + 60
    X0, W = 190, 500
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{h}" viewBox="0 0 900 {h}" role="img" aria-label="Language usage for @{USER}, by bytes across public repositories">',
         f"<title>@{USER} — language distribution</title><style>{CSS}</style>{DEFS}",
         f'<rect width="900" height="{h}" rx="16" fill="{BG}"/><rect width="900" height="{h}" rx="16" fill="url(#grid)"/><rect x=".5" y=".5" width="899" height="{h-1}" rx="16" fill="none" stroke="#1f262b"/>',
         f'<text x="36" y="42" font-family="{FONT}" font-size="12" letter-spacing="3" fill="#3fb950">LANGUAGE LINES \u00b7 @{USER.upper()}</text>',
         f'<text x="36" y="78" font-family="{SANS}" font-size="28" font-weight="700" fill="{TEXT}">Where the bytes actually go</text>',
         f'<text x="36" y="102" font-family="{SANS}" font-size="13" fill="{MUTED}">Share of code by language across public repositories, highest to lowest</text>']
    for i, (lang, b) in enumerate(rows):
        y, pct, c = 150 + i * 50, b / total * 100, COLORS.get(lang, "#8b949e")
        bw = max(0.1, W * pct / 100)
        t0 = 0.3 + i * 0.12
        dur = t0 + 1.6
        kt = f"0;{t0/dur:.3f};1"
        spl = "0 0 1 1;.4 0 .2 1"
        o.append(f'<g>'
                 f'<rect x="34" y="{y-14}" width="120" height="28" rx="14" fill="{c}"/>'
                 f'<text x="94" y="{y+4}" text-anchor="middle" font-family="{FONT}" font-size="11" font-weight="700" letter-spacing="1" fill="{ink(c)}">{lang.upper()}</text>'
                 f'<rect x="{X0}" y="{y-5}" width="{W+10}" height="10" rx="5" fill="#1a2025"/>'
                 f'<g filter="url(#g)" opacity=".5"><rect x="{X0}" y="{y-5}" width="{bw:.1f}" height="10" rx="5" fill="{c}"><animate attributeName="width" values="0;0;{bw:.1f}" keyTimes="{kt}" keySplines="{spl}" calcMode="spline" dur="{dur:.2f}s" fill="freeze"/></rect></g>'
                 f'<rect x="{X0}" y="{y-5}" width="{bw:.1f}" height="10" rx="5" fill="{c}"><animate attributeName="width" values="0;0;{bw:.1f}" keyTimes="{kt}" keySplines="{spl}" calcMode="spline" dur="{dur:.2f}s" fill="freeze"/></rect>'
                 f'<circle cx="{X0+bw:.1f}" cy="{y}" r="9" fill="{BG}" stroke="{c}" stroke-width="4.5" filter="url(#g2)"><animate attributeName="cx" values="{X0};{X0};{X0+bw:.1f}" keyTimes="{kt}" keySplines="{spl}" calcMode="spline" dur="{dur:.2f}s" fill="freeze"/></circle>'
                 f'<text x="724" y="{y+5}" font-family="{FONT}" font-size="15" font-weight="700" fill="{c}">{pct:.2f}%</text>'
                 f'<text x="866" y="{y+4}" text-anchor="end" font-family="{FONT}" font-size="11" fill="{MUTED}">{mb(b)}</text></g>')
    today = datetime.date.today().isoformat()
    o.append(f'<text x="36" y="{h-38}" font-family="{FONT}" font-size="10.5" fill="{MUTED}">Method: GitHub Languages API (Linguist), bytes summed across {len(per_repo)} public non-fork repositories with code ({mb(total)} total).</text>'
             f'<text x="36" y="{h-20}" font-family="{FONT}" font-size="10.5" fill="{MUTED}">Repository counts are not used. Large committed files weigh heavily; refreshed {today}.</text></svg>')
    return "\n".join(o)


if __name__ == "__main__":
    totals, per_repo = collect()
    total = sum(totals.values())
    for k, v in sorted(totals.items(), key=lambda kv: -kv[1]):
        print(f"{k:12s} {v:>10,d} bytes  {v/total*100:6.2f}%")
    open(os.path.join(ASSETS, "metro-map.svg"), "w", encoding="utf-8").write(metro(per_repo, totals, avatar_data_uri()))
    open(os.path.join(ASSETS, "language-stats.svg"), "w", encoding="utf-8").write(stats(totals, per_repo))
    print("wrote assets/metro-map.svg and assets/language-stats.svg")
