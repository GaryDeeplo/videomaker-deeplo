"""KIT DE COMPOSANTS ANIMÉS « niveau création » : primitives partagées (caméra interne, profondeur, curseur scénarisé,
clic avec onde, chiffres qui roulent, reflet, données denses à graine fixe) et composants construits dessus. Tout est
calculé ici en Python (géométrie, trajets, temps) : la page ne fait que jouer des tweens GSAP déterministes, avec les
courbes de la marque (motion.py : d.out, d.inOut, d.in, d.pop) et le flou de mouvement du moteur.

Chorégraphie en 5 actes, qui se chevauchent : établir (la carte se pose pendant que la caméra bouge déjà), peupler
(le contenu arrive en cascade), agir (curseur, flux, rapprochement de la caméra), payoff (chiffre qui roule, reflet,
calé sur le mot dit), respirer (recul, dérive). Aucun temps mort de plus de 0,8 s.

Composants : calendar (calendrier) ici ; les autres familles dans scripts/kit_<famille>.py, chacune avec
TYPES = {"<type>": fonction(b, sid, s0, d, W, ph, u, esc) -> (html, js)} et css(W, ph, acc, on_acc). Enregistrées toutes
seules (lookup) : un type du kit passe avant l'ancien composant du même nom ; "niveau": "propre" dans le temps fort
garde l'ancien.
"""
import calendar as _cal
import importlib
import random
from pathlib import Path

_MODS = None


def modules():
    """Modules de familles scripts/kit_*.py (chargés une fois)."""
    global _MODS
    if _MODS is None:
        _MODS = []
        for f in sorted(Path(__file__).resolve().parent.glob("kit_*.py")):
            try:
                _MODS.append(importlib.import_module(f.stem))
            except Exception as e:  # noqa: BLE001  (un module cassé ne doit pas bloquer les autres)
                print(f"kit : {f.name} ignoré ({e})")
    return _MODS


def lookup(typ):
    """Fonction du composant « niveau création » pour ce type de temps fort, sinon None."""
    if typ in TYPES:
        return TYPES[typ]
    for m in modules():
        if typ in getattr(m, "TYPES", {}):
            return m.TYPES[typ]
    return None

MONTHS = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
ARROW = ('<svg viewBox="0 0 24 24"><path d="M4 2.5 L4 19.5 L8.6 15.2 L11.6 21.8 L14.4 20.6 L11.5 14.2 L17.8 14.2 Z" fill="#111" '
         'stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>')


def tw(sel, frm, to, t, imm=False):
    """Un tween fromTo (dicts JS déjà écrits en texte)."""
    return f'  tl.fromTo("{sel}", {{ {frm} }}, {{ {to}, immediateRender: {"true" if imm else "false"} }}, {round(t, 3)});'


def to_(sel, to, t):
    return f'  tl.to("{sel}", {{ {to} }}, {round(t, 3)});'


def roll_html(n, cls="kc-roll"):
    """Chiffres qui roulent un par un (une colonne 0-9 par chiffre, chasse fixe)."""
    cols = "".join(f'<span class="kc-rd"><span class="kc-rc">{"".join(f"<i>{k}</i>" for k in range(10))}</span></span>' for _ in str(n))
    return f'<span class="{cls}">{cols}</span>'


def roll_js(sel, n, t, dur=0.7):
    """Chaque colonne descend jusqu'à son chiffre ; les unités arrivent en dernier, en ressort."""
    s, out = str(n), []
    for k, ch in enumerate(s):
        out.append(f'  tl.fromTo(document.querySelectorAll("{sel} .kc-rc")[{k}], {{ yPercent: 0 }}, {{ yPercent: {-10 * int(ch)}, '
                   f'duration: {round(dur + 0.12 * (len(s) - 1 - k), 3)}, ease: "d.pop", immediateRender: false }}, {round(t + 0.04 * k, 3)});')
    return out


def calendar(b, sid, s0, d, W, ph, u, esc):
    """Calendrier niveau création : vraie appli d'agenda dense, curseur qui crée l'événement sur le premier jour marqué,
    caméra qui glisse sur la colonne, jours suivants qui s'allument reliés par un trait, compteur qui roule, reflet.
    JSON : {"type": "calendar", "word": "…", "month": 10, "year": 2026, "marks": [5, 12, 19, 26], "title": "chaque semaine.",
            "event": "Tournage · 9h", "unit": "tournages ce mois-ci"}"""
    mo, yr = int(b.get("month", 10)), int(b.get("year", 2026))
    first, ndays = _cal.monthrange(yr, mo)
    marks = [int(x) for x in b.get("marks", []) if 1 <= int(x) <= ndays][:7]  # une semaine entière au plus
    rows = (first + ndays + 6) // 7
    rng = random.Random(f"{sid}-{mo}-{yr}")
    f = max(0.6, min(1.0, d / 3.4))  # chorégraphie resserrée si le temps fort est court
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731

    m, pad = round(56 * u), round(30 * u)
    CW = W - 2 * m
    title_h = round(96 * u) if b.get("title") else 0
    top = round(ph * 0.035) + title_h
    head_h, wk_h = round(86 * u), round(40 * u)
    cw = (CW - 2 * pad) / 7
    avail = ph * 0.86 - top - (2 * pad + head_h + wk_h)  # au-dessus de la couture des sous-titres
    ch = max(54 * u, min(cw * 0.92, avail / rows))
    CH = round(2 * pad + head_h + wk_h + rows * ch)
    gx0, gy0 = pad, pad + head_h + wk_h  # origine de la grille dans la carte

    def cell_xy(day):
        k = first + day - 1
        return gx0 + (k % 7) * cw, gy0 + (k // 7) * ch

    cells = []
    for k in range(rows * 7):
        day = k - first + 1
        r_, c_ = divmod(k, 7)
        x, y = gx0 + c_ * cw, gy0 + r_ * ch
        cls = "kc-cell" + (" kc-we" if c_ >= 5 else "") + (" kc-out" if not 1 <= day <= ndays else "")
        inner = ""
        if 1 <= day <= ndays:
            mk = day in marks
            evs = ""
            if not mk:  # densité : agenda vivant (barres neutres, sans texte inventé)
                for _ in range(rng.choice((0, 0, 1, 1, 2))):
                    evs += f'<span class="kc-ev"><i></i><b style="width:{rng.randint(38, 78)}%"></b></span>'
            else:
                j = marks.index(day)
                evs = f'<span class="kc-mk chip m{j}"><i>↻</i>{esc(b.get("event", ""))}</span>'
            inner = f'<span class="kc-dn">{day}</span>{evs}'
            if mk:
                cls += f" mk mk{marks.index(day)}"
        cells.append(f'<div class="{cls}" style="left:{x:.1f}px;top:{y:.1f}px;width:{cw:.1f}px;height:{ch:.1f}px" data-rc="{r_ + c_}">{inner}</div>')
    heads = "".join(f'<b style="left:{gx0 + k * cw:.1f}px;width:{cw:.1f}px">{x}</b>'
                    for k, x in enumerate(("lun", "mar", "mer", "jeu", "ven", "sam", "dim")))
    # trait qui relie les jours marqués (centres des pastilles)
    pts = [(cell_xy(dd)[0] + cw * 0.5, cell_xy(dd)[1] + ch * 0.62) for dd in marks]
    line = ""
    if len(pts) > 1:
        dpath = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        line = f'<svg class="kc-line" width="{CW}" height="{CH}" viewBox="0 0 {CW} {CH}"><path d="{dpath}" pathLength="1000"/></svg>'
    title = ""
    if b.get("title"):
        title = '<div class="kc-title">' + " ".join(f'<span class="kc-w">{esc(w)}</span>' for w in str(b["title"]).split()) + '</div>'
    n = len(marks)
    chip = (f'<div class="kc-chip">{roll_html(n)}<span class="kc-ct">{esc(b.get("unit", "fois ce mois-ci"))}</span></div>' if n else "")
    cur0 = (CW + round(80 * u), CH + round(120 * u))
    tx, ty = (pts[0][0] - round(6 * u), pts[0][1] - round(26 * u)) if pts else (CW * 0.5, CH * 0.5)
    html = (f'{title}<div class="kc-stage" style="top:{top}px;left:{m}px;width:{CW}px;height:{CH}px">'
            f'<div class="kc-cam"><div class="kc-card" style="width:{CW}px;height:{CH}px">'
            f'<div class="kc-head"><span class="kc-month">{MONTHS[mo].capitalize()} <em>{yr}</em></span>'
            f'<span class="kc-nav"><i>‹</i><i>›</i></span><span class="kc-today">Aujourd’hui</span></div>'
            f'<div class="kc-wk">{heads}</div>{"".join(cells)}{line}<div class="kc-sheen"></div></div>'
            f'<div class="kc-rip done" style="left:{tx + round(6 * u):.0f}px;top:{ty + round(26 * u):.0f}px"></div>'
            f'<div class="kc-arrow" style="left:0;top:0">{ARROW}</div>{chip}</div></div>')
    S = f"#{sid}"
    js = []
    # 1. établir : la carte se pose, inclinée, pendant que la caméra glisse déjà
    js.append(tw(f"{S} .kc-card", "opacity: 0, rotationX: 18, y: 60, z: -200, scale: 0.92, transformPerspective: 1600, transformOrigin: '50% 100%'",
                 "opacity: 1, rotationX: 7, y: 0, z: 0, scale: 1, duration: 0.55, ease: 'd.out'", T(0.0)))
    js.append(tw(f"{S} .kc-cam", "scale: 0.97, x: 18", "scale: 1, x: 0, duration: 1.1, ease: 'd.inOut'", T(0.0)))
    if title:
        js.append(f'  tl.fromTo("{S} .kc-w", {{ yPercent: 105, clipPath: "inset(-25% -8% 105% -8%)" }}, {{ yPercent: 0, clipPath: "inset(-25% -8% -14% -8%)", '
                  f'duration: 0.6, stagger: 0.07, ease: "power4.out", immediateRender: false }}, {T(0.05)});')
    js.append(tw(f"{S} .kc-head > *", "opacity: 0, y: 12", "opacity: 1, y: 0, duration: 0.35, stagger: 0.05, ease: 'd.out'", T(0.15)))
    # 2. peupler : cascade en diagonale depuis le coin haut gauche (distance ligne + colonne)
    js.append(f'  document.querySelectorAll("{S} .kc-cell").forEach(function (c) {{ var k = +c.dataset.rc; '
              f'tl.fromTo(c, {{ opacity: 0, y: 10 }}, {{ opacity: 1, y: 0, duration: 0.32, ease: "d.out", immediateRender: false }}, {T(0.22)} + k * {round(0.022 * f, 4)}); }});')
    js.append(tw(f"{S} .kc-wk b", "opacity: 0", "opacity: 1, duration: 0.25, stagger: 0.02", T(0.2)))
    if pts:
        # 3. agir : le curseur arrive en arc (x et y sur deux courbes), survole, clique ; l'événement se déploie
        js.append(tw(f"{S} .kc-arrow", f"x: {cur0[0]}, y: {cur0[1]}, opacity: 0", "opacity: 1, duration: 0.12", T(0.62)))
        js.append(to_(f"{S} .kc-arrow", f"x: {tx:.0f}, duration: 0.42, ease: 'd.out'", T(0.62)))
        js.append(to_(f"{S} .kc-arrow", f"y: {ty:.0f}, duration: 0.42, ease: 'd.inOut'", T(0.62)))
        js.append(to_(f"{S} .mk0", "y: -4, boxShadow: '0 10px 24px rgba(0,0,0,.14)', duration: 0.18, ease: 'd.out'", T(0.92)))  # survol
        js.append(tw(f"{S} .kc-arrow", "scale: 1", "scale: 0.86, duration: 0.07, yoyo: true, repeat: 1, ease: 'd.inOut'", T(1.06)))
        js.append(tw(f"{S} .kc-rip", "scale: 0, opacity: 0.55", "scale: 2.6, opacity: 0, duration: 0.5, ease: 'd.out'", T(1.08)))
        js.append(to_(f"{S} .mk0", "y: 0, duration: 0.25, ease: 'd.pop'", T(1.1)))
        js.append(tw(f"{S} .m0", "scaleX: 0, opacity: 0, transformOrigin: '0% 50%'", "scaleX: 1, opacity: 1, duration: 0.42, ease: 'd.pop'", T(1.1)))
        # caméra : rapprochement sur la colonne des jours marqués
        ox, oy = pts[0][0], sum(p[1] for p in pts) / len(pts)
        js.append(tw(f"{S} .kc-cam", f"scale: 1, transformOrigin: '{ox:.0f}px {oy:.0f}px'", "scale: 1.07, duration: 0.8, ease: 'd.inOut'", T(1.15)))
        for j in range(1, len(pts)):  # les jours suivants s'allument, l'un après l'autre
            js.append(tw(f"{S} .m{j}", "scaleX: 0, opacity: 0, transformOrigin: '0% 50%'", "scaleX: 1, opacity: 1, duration: 0.36, ease: 'd.pop'", T(1.3 + 0.17 * j)))
            js.append(tw(f"{S} .mk{j} .kc-dn", "scale: 1", "scale: 1.3, duration: 0.12, yoyo: true, repeat: 1, ease: 'd.inOut'", T(1.3 + 0.17 * j)))
        if line:
            js.append(tw(f"{S} .kc-line path", "strokeDashoffset: 1000", f"strokeDashoffset: 0, duration: {round(0.17 * len(pts) + 0.2, 2)}, ease: 'd.inOut'", T(1.3)))  # propriété CSS (le CSS fixe le départ)
        js.append(to_(f"{S} .kc-arrow", f"x: {cur0[0]}, y: {cur0[1] * 0.6:.0f}, opacity: 0, duration: 0.5, ease: 'd.in'", T(1.55)))
        # 4. payoff : le reste s'efface, le compteur flottant roule, un reflet balaie la carte
        js.append(to_(f"{S} .kc-cell:not(.mk)", "opacity: 0.5, duration: 0.35, ease: 'd.out'", T(2.0)))
        if chip:
            js.append(to_(f"{S} .kc-nav, {S} .kc-today", "opacity: 0, y: -10, duration: 0.25, ease: 'd.in'", T(1.85)))
            js.append(tw(f"{S} .kc-chip", "opacity: 0, y: 24, scale: 0.8, z: 0", "opacity: 1, y: 0, scale: 1, z: 60, duration: 0.45, ease: 'd.pop'", T(1.95)))
            js += roll_js(f"{S} .kc-chip", n, T(2.02))
        js.append(tw(f"{S} .kc-sheen", "xPercent: -140", "xPercent: 140, duration: 0.8, ease: 'd.inOut'", T(2.05)))
    # 5. respirer : léger recul, l'inclinaison retombe à plat en ressort, dérive lente jusqu'à la fin
    js.append(to_(f"{S} .kc-cam", "scale: 1.03, duration: 0.7, ease: 'd.inOut'", T(2.45)))
    js.append(to_(f"{S} .kc-card", "rotationX: 0, duration: 0.8, ease: 'd.pop'", T(2.45)))
    if d > 3.4 * f + 0.3:
        js.append(tw(f"{S} .kc-stage", "y: 0", f"y: {-round(10 * u)}, duration: {round(d - 3.2 * f, 2)}, ease: 'none'", T(3.2)))
    return html, js


def css(W, ph, acc, on_acc):
    """Styles du kit et de toutes les familles kit_*.py."""
    return _css(W, ph, acc, on_acc) + _css_big(W, ph, acc, on_acc) + _css_more(W, ph, acc, on_acc) + "".join(m.css(W, ph, acc, on_acc) for m in modules() if hasattr(m, "css"))


def _css(W, ph, acc, on_acc):
    """Styles du kit : surface claire de vraie appli, ombres en 3 couches (ambiante, principale, contact), liseré clair."""
    u = W / 1080
    e3 = (f"0 0 0 1px rgba(0,0,0,.06), 0 {round(2*u)}px {round(4*u)}px rgba(0,0,0,.08), 0 {round(18*u)}px {round(40*u)}px rgba(0,0,0,.22), "
          f"0 {round(50*u)}px {round(90*u)}px rgba(0,0,0,.18)")
    return f"""
  .kc-title {{ position: absolute; left: {round(56*u)}px; right: {round(56*u)}px; top: {round(ph*0.035)}px; font-size: {round(64*u)}px; font-weight: 800;
              letter-spacing: -.03em; line-height: 1; color: #fff; text-shadow: 0 2px 14px rgba(0,0,0,.35); }}
  .kc-title .kc-w {{ display: inline-block; margin-right: .22em; }}
  .kc-stage {{ position: absolute; perspective: {round(1600*u)}px; }}
  .kc-cam {{ position: absolute; inset: 0; transform-style: preserve-3d; }}
  .kc-card {{ position: absolute; left: 0; top: 0; border-radius: {round(30*u)}px; background: linear-gradient(180deg, #ffffff 0%, #f7f7f5 100%);
             box-shadow: {e3}; overflow: hidden; color: #17171a; font-family: inherit; }}
  .kc-card::before {{ content: ""; position: absolute; inset: 0; border-radius: inherit; box-shadow: inset 0 1px 0 rgba(255,255,255,.9); pointer-events: none; }}
  .kc-head {{ position: absolute; left: {round(30*u)}px; right: {round(30*u)}px; top: {round(30*u)}px; height: {round(60*u)}px; display: flex; align-items: center; gap: {round(18*u)}px; }}
  .kc-month {{ font-size: {round(40*u)}px; font-weight: 750; letter-spacing: -.02em; }}
  .kc-month em {{ font-style: normal; color: #9a9aa2; font-weight: 600; }}
  .kc-nav {{ margin-left: auto; display: flex; gap: {round(8*u)}px; }}
  .kc-nav i {{ font-style: normal; width: {round(46*u)}px; height: {round(46*u)}px; border-radius: {round(12*u)}px; border: 1px solid #e6e6e3; display: flex;
              align-items: center; justify-content: center; font-size: {round(30*u)}px; color: #55555c; }}
  .kc-today {{ padding: {round(10*u)}px {round(18*u)}px; border-radius: {round(12*u)}px; background: #17171a; color: #fff; font-size: {round(22*u)}px; font-weight: 650; }}
  .kc-wk b {{ position: absolute; top: {round(30*u + 86*u)}px; text-align: left; padding-left: {round(10*u)}px; font-size: {round(20*u)}px; font-weight: 600;
             color: #9a9aa2; text-transform: uppercase; letter-spacing: .06em; box-sizing: border-box; }}
  .kc-cell {{ position: absolute; box-sizing: border-box; border-top: 1px solid #ececea; border-left: 1px solid #ececea; padding: {round(8*u)}px {round(8*u)}px 0;
             background: #fff; }}
  .kc-cell.kc-we {{ background: #fafaf8; }}
  .kc-cell.kc-out {{ background: repeating-linear-gradient(135deg, #f6f6f4 0 {round(6*u)}px, #fbfbfa {round(6*u)}px {round(12*u)}px); }}
  .kc-dn {{ display: inline-block; font-size: {round(22*u)}px; font-weight: 650; color: #3c3c42; font-variant-numeric: tabular-nums; transform-origin: 0 50%; }}
  .kc-cell.mk .kc-dn {{ color: {acc}; font-weight: 800; }}
  .kc-ev {{ display: flex; align-items: center; gap: {round(5*u)}px; margin-top: {round(6*u)}px; height: {round(16*u)}px; padding: 0 {round(6*u)}px;
           border-radius: {round(6*u)}px; background: #f1f1ef; }}
  .kc-ev i {{ flex: none; width: {round(7*u)}px; height: {round(7*u)}px; border-radius: 50%; background: #b9b9c0; }}
  .kc-ev b {{ display: block; height: {round(5*u)}px; border-radius: 3px; background: #d4d4d8; }}
  .kc-mk {{ display: flex; align-items: center; gap: {round(5*u)}px; margin-top: {round(6*u)}px; padding: {round(5*u)}px {round(7*u)}px; border-radius: {round(8*u)}px;
           background: {acc}; color: {on_acc}; font-size: {round(18*u)}px; font-weight: 750; white-space: nowrap; overflow: hidden;
           box-shadow: 0 {round(4*u)}px {round(10*u)}px rgba(0,0,0,.16); opacity: 0; }}
  .kc-mk i {{ font-style: normal; opacity: .8; }}
  .kc-line {{ position: absolute; left: 0; top: 0; overflow: visible; pointer-events: none; }}
  .kc-line path {{ fill: none; stroke: {acc}; stroke-width: {max(2, round(3*u))}; stroke-dasharray: 1000; stroke-dashoffset: 1000; stroke-linecap: round; opacity: .55; }}
  .kc-sheen {{ position: absolute; top: -10%; bottom: -10%; left: 0; width: 45%; pointer-events: none; transform: translateX(-140%) skewX(-18deg);
              background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,.55) 50%, rgba(255,255,255,0) 100%); mix-blend-mode: soft-light; }}
  .kc-arrow {{ position: absolute; width: {round(46*u)}px; height: {round(46*u)}px; filter: drop-shadow(0 {round(4*u)}px {round(6*u)}px rgba(0,0,0,.35)); opacity: 0;
              transform-origin: 15% 10%; z-index: 5; }}
  .kc-arrow svg {{ width: 100%; height: 100%; display: block; }}
  .kc-rip {{ position: absolute; width: {round(70*u)}px; height: {round(70*u)}px; margin: {-round(35*u)}px 0 0 {-round(35*u)}px; border-radius: 50%;
            border: {max(2, round(3*u))}px solid {acc}; opacity: 0; z-index: 4; }}
  .kc-chip {{ position: absolute; right: {round(22*u)}px; top: {round(14*u)}px; display: flex; align-items: center; gap: {round(14*u)}px; padding: {round(10*u)}px {round(20*u)}px;
             border-radius: {round(18*u)}px; background: #17171a; color: #fff; box-shadow: 0 {round(20*u)}px {round(44*u)}px rgba(0,0,0,.35), 0 0 0 1px rgba(255,255,255,.08);
             opacity: 0; z-index: 6; }}
  .kc-ct {{ font-size: {round(21*u)}px; font-weight: 600; color: rgba(255,255,255,.75); max-width: {round(260*u)}px; line-height: 1.15; }}
  .kc-roll {{ display: inline-flex; font-size: {round(54*u)}px; font-weight: 800; letter-spacing: -.02em; line-height: 1; color: {acc};
             font-variant-numeric: tabular-nums; }}
  .kc-rd {{ display: inline-block; height: 1em; overflow: hidden;
           -webkit-mask-image: linear-gradient(180deg, transparent 0%, #000 18%, #000 82%, transparent 100%);
           mask-image: linear-gradient(180deg, transparent 0%, #000 18%, #000 82%, transparent 100%); }}
  .kc-rc {{ display: block; }}
  .kc-rc i {{ display: block; height: 1em; font-style: normal; text-align: center; }}"""



def big(b, sid, s0, d, W, ph, u, esc):
    """Grand chiffre ou année qui roule chiffre par chiffre (teaser, date, record), titre révélé par masque au-dessus,
    sous-titre en dessous, reflet au payoff. JSON : {"type": "big", "word": "…", "value": "2027", "title": "Un nouveau projet",
    "sub": "arrive courant 2027"} (value : chiffres seulement ; préfixe et suffixe facultatifs : "pre", "post")."""
    val = "".join(ch for ch in str(b.get("value", "")) if ch.isdigit()) or "0"
    f = max(0.6, min(1.0, d / 3.0))
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731
    S = f"#{sid}"
    fs = round(min(W * 0.72 / max(2, len(val) + len(b.get("pre", "")) + len(b.get("post", ""))) / 0.66, ph * 0.4))  # marge : jamais au bord
    title = "".join(f'<span class="kb-w">{esc(w)}</span>' for w in str(b.get("title", "")).split())
    html = (f'<div class="kb-wrap" style="top:{round(ph * 0.12)}px">'
            + (f'<div class="kb-t">{title}</div>' if title else "")
            + f'<div class="kb-n" style="font-size:{fs}px">{esc(b.get("pre", ""))}{roll_html(val, "kb-roll")}{esc(b.get("post", ""))}</div>'
            + (f'<div class="kb-s">{esc(b["sub"])}</div>' if b.get("sub") else "") + '</div>')
    js = []
    if title:
        js.append(f'  tl.fromTo("{S} .kb-w", {{ yPercent: 105, clipPath: "inset(-25% -8% 105% -8%)" }}, {{ yPercent: 0, clipPath: "inset(-25% -8% -14% -8%)", '
                  f'duration: 0.6, stagger: 0.07, ease: "power4.out", immediateRender: false }}, {T(0.0)});')
    js.append(tw(f"{S} .kb-n", "opacity: 0, y: 40, scale: 0.94", "opacity: 1, y: 0, scale: 1, duration: 0.5, ease: 'd.out'", T(0.15)))
    js += roll_js(f"{S} .kb-n", val, T(0.2), dur=0.9)
    js.append(tw(f"{S} .kb-n", "letterSpacing: '0.02em'", "letterSpacing: '-0.04em', duration: 1.1, ease: 'd.out'", T(0.15)))  # les chiffres se resserrent en roulant
    if b.get("sub"):
        js.append(tw(f"{S} .kb-s", "opacity: 0, y: 16", "opacity: 1, y: 0, duration: 0.4, ease: 'd.out'", T(1.0)))
    js.append(tw(f"{S} .kb-wrap", "scale: 1", f"scale: 1.04, duration: {round(max(0.5, d - 0.3), 2)}, ease: 'none'", T(0.3)))
    return html, js


def _css_big(W, ph, acc, on_acc):
    u = W / 1080
    return f"""
  .kb-wrap {{ position: absolute; left: {round(40*u)}px; right: {round(40*u)}px; text-align: center; color: #fff; }}
  .kb-t {{ font-size: {round(56*u)}px; font-weight: 750; letter-spacing: -.02em; line-height: 1.05; text-shadow: 0 2px 16px rgba(0,0,0,.35); }}
  .kb-t .kb-w {{ display: inline-block; margin: 0 .12em; }}
  .kb-n {{ position: relative; display: inline-block; margin-top: {round(10*u)}px; font-weight: 800; letter-spacing: -.04em; line-height: 1; color: #fff;
          text-shadow: 0 {round(10*u)}px {round(40*u)}px rgba(0,0,0,.35); overflow: hidden; padding: 0 .04em; }}
  .kb-roll {{ display: inline-flex; font-variant-numeric: tabular-nums; }}
  .kb-roll .kc-rd {{ height: 1em; }}
  .kb-sheen {{ position: absolute; top: 0; bottom: 0; left: 0; width: 40%; transform: translateX(-160%) skewX(-18deg); pointer-events: none;
              background: linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.5), rgba(255,255,255,0)); mix-blend-mode: soft-light; }}
  .kb-s {{ margin-top: {round(14*u)}px; font-size: {round(34*u)}px; font-weight: 600; color: {acc}; text-shadow: 0 2px 12px rgba(0,0,0,.4); }}"""


def chips(b, sid, s0, d, W, ph, u, esc):
    """Mots qui popent en pastilles (verbes, bénéfices dits à la suite) : une pastille par mot, à la cadence de la parole
    ("every" : écart en s entre deux mots, mesuré sur les mots dits), picto Lucide, ressort, légère rotation qui se pose,
    puis toutes respirent ensemble. JSON : {"type": "chips", "word": "<1er mot>", "items": [{"label": "Rencontrer",
    "icon": "users"}, …], "every": 0.75, "title": "…"}"""
    import panel
    items = [x if isinstance(x, dict) else {"label": str(x)} for x in b.get("items", [])][:5]
    every = float(b.get("every", 0.7))
    S = f"#{sid}"
    n = max(1, len(items))
    gap, row_h = round(22 * u), round(118 * u)
    top = round(ph * 0.16) + (round(80 * u) if b.get("title") else 0)
    rots = [-4, 3, -2, 4, -3]
    cards = "".join(
        f'<div class="kp-chip kp{j}" style="top:{top + j * (row_h + gap)}px">'
        f'<span class="kp-ic">{panel.icon(it.get("icon", "sparkles"))}</span><span class="kp-l">{esc(it.get("label", ""))}</span></div>'
        for j, it in enumerate(items))
    title = ('<div class="kp-t">' + "".join(f'<span class="kp-w">{esc(w)}</span>' for w in str(b["title"]).split()) + '</div>') if b.get("title") else ""
    html = f'<div class="kp-wrap">{title}{cards}</div>'
    js = []
    if title:
        js.append(f'  tl.fromTo("{S} .kp-w", {{ yPercent: 105, clipPath: "inset(-25% -8% 105% -8%)" }}, {{ yPercent: 0, clipPath: "inset(-25% -8% -14% -8%)", '
                  f'duration: 0.55, stagger: 0.06, ease: "power4.out", immediateRender: false }}, {round(s0, 3)});')
    for j in range(len(items)):
        t = round(s0 + 0.05 + j * every, 3)
        js.append(tw(f"{S} .kp{j}", f"opacity: 0, scale: 0.6, x: {round((40 if j % 2 else -40) * u)}, rotation: {rots[j % 5] * 3}",
                     f"opacity: 1, scale: 1, x: 0, rotation: {rots[j % 5]}, duration: 0.55, ease: 'd.pop'", t))
        js.append(tw(f"{S} .kp{j} .kp-ic", "scale: 0.3, rotation: -30", "scale: 1, rotation: 0, duration: 0.5, ease: 'd.pop'", t + 0.08))
    t_end = s0 + 0.05 + (n - 1) * every + 0.6
    js.append(to_(f"{S} .kp-chip", "rotation: 0, duration: 0.6, ease: 'd.inOut', stagger: 0.04", t_end))
    js.append(tw(f"{S} .kp-wrap", "y: 0", f"y: {-round(12 * u)}, duration: {round(max(0.5, d - 0.4), 2)}, ease: 'none'", s0 + 0.3))
    return html, js


def poll(b, sid, s0, d, W, ph, u, esc):
    """Sondage façon story : la question se révèle, les choix arrivent, le curseur touche un choix, la barre se remplit en
    ressort et la coche apparaît ; aucun pourcentage inventé (pas de chiffre affiché).
    JSON : {"type": "poll", "word": "…", "question": "On choisit ensemble ?", "options": ["Choix A", "Choix B"], "pick": 0}"""
    opts = [str(x) for x in (b.get("options") or ["Choix A", "Choix B"])][:3]
    pick = int(b.get("pick", 0))
    f = max(0.6, min(1.0, d / 3.2))
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731
    S = f"#{sid}"
    CW = round(W * 0.78)
    x0 = round((W - CW) / 2)
    top = round(ph * 0.16)
    oh, og, qh = round(96 * u), round(18 * u), round(150 * u)
    CH = qh + len(opts) * (oh + og) + round(40 * u)
    rows = "".join(f'<div class="kq-o kq{j}" style="top:{qh + j * (oh + og)}px;height:{oh}px"><i class="kq-f"></i><span class="kq-l">{esc(o)}</span>'
                   f'<span class="kq-ok">✓</span></div>' for j, o in enumerate(opts))
    q = "".join(f'<span class="kq-w">{esc(w)}</span>' for w in str(b.get("question", "")).split())
    ty = top + qh + pick * (oh + og) + oh // 2
    rx = x0 + round(CW * 0.62)
    html = (f'<div class="kq-card" style="left:{x0}px;top:{top}px;width:{CW}px;height:{CH}px"><div class="kq-q">{q}</div>{rows}'
            f'<i class="kq-sheen"></i></div><div class="kc-rip done kq-rip" style="left:{rx}px;top:{ty}px"></div>'
            f'<div class="kc-arrow kq-cur" style="left:0;top:0">{ARROW}</div>')
    cx, cy = rx - round(6 * u), ty - round(26 * u)
    js = [tw(f"{S} .kq-card", "opacity: 0, y: 60, rotation: -3, scale: 0.9", "opacity: 1, y: 0, rotation: -1.5, scale: 1, duration: 0.55, ease: 'd.out'", T(0.0)),
          f'  tl.fromTo("{S} .kq-w", {{ yPercent: 105, clipPath: "inset(-25% -8% 105% -8%)" }}, {{ yPercent: 0, clipPath: "inset(-25% -8% -14% -8%)", '
          f'duration: 0.55, stagger: 0.06, ease: "power4.out", immediateRender: false }}, {T(0.12)});',
          tw(f"{S} .kq-o", "opacity: 0, x: -30", "opacity: 1, x: 0, duration: 0.4, stagger: 0.1, ease: 'd.out'", T(0.35)),
          tw(f"{S} .kq-cur", f"x: {W + 60}, y: {cy + round(260 * u)}, opacity: 0", "opacity: 1, duration: 0.1", T(0.8)),
          to_(f"{S} .kq-cur", f"x: {cx}, duration: 0.45, ease: 'd.out'", T(0.8)),
          to_(f"{S} .kq-cur", f"y: {cy}, duration: 0.45, ease: 'd.inOut'", T(0.8)),
          tw(f"{S} .kq-cur", "scale: 1", "scale: 0.86, duration: 0.07, yoyo: true, repeat: 1, ease: 'd.inOut'", T(1.28)),
          tw(f"{S} .kq-rip", "scale: 0, opacity: 0.55", "scale: 2.6, opacity: 0, duration: 0.5, ease: 'd.out'", T(1.3)),
          tw(f"{S} .kq{pick} .kq-f", "scaleX: 0", "scaleX: 1, duration: 0.7, ease: 'd.pop'", T(1.32)),
          to_(f"{S} .kq{pick}", "scale: 1.03, duration: 0.25, ease: 'd.pop'", T(1.32)),
          tw(f"{S} .kq{pick} .kq-ok", "scale: 0, opacity: 0", "scale: 1, opacity: 1, duration: 0.4, ease: 'd.pop'", T(1.6)),
          to_(f"{S} .kq-o:not(.kq{pick})", "opacity: 0.55, duration: 0.3", T(1.6)),
          to_(f"{S} .kq-cur", f"x: {W + 60}, opacity: 0, duration: 0.5, ease: 'd.in'", T(1.9)),
          tw(f"{S} .kq-sheen", "xPercent: -150", "xPercent: 150, duration: 0.8, ease: 'd.inOut'", T(1.95)),
          to_(f"{S} .kq-card", "rotation: 0, duration: 0.8, ease: 'd.pop'", T(2.2))]
    return html, js


def _css_more(W, ph, acc, on_acc):
    u = W / 1080
    e3 = f"0 0 0 1px rgba(0,0,0,.06), 0 {round(18*u)}px {round(40*u)}px rgba(0,0,0,.22), 0 {round(50*u)}px {round(90*u)}px rgba(0,0,0,.16)"
    return f"""
  .kp-wrap {{ position: absolute; inset: 0; }}
  .kp-t {{ position: absolute; left: 0; right: 0; top: {round(ph*0.05)}px; text-align: center; font-size: {round(54*u)}px; font-weight: 750; color: #fff;
          letter-spacing: -.02em; text-shadow: 0 2px 14px rgba(0,0,0,.35); }}
  .kp-t .kp-w {{ display: inline-block; margin: 0 .12em; }}
  .kp-chip {{ position: absolute; left: 50%; display: flex; align-items: center; gap: {round(20*u)}px; height: {round(118*u)}px; padding: 0 {round(42*u)}px 0 {round(22*u)}px;
             margin-left: {-round(300*u)}px; width: {round(600*u)}px; box-sizing: border-box; border-radius: 99px; background: #fff; color: #17171a; box-shadow: {e3}; opacity: 0; }}
  .kp-chip.kp1, .kp-chip.kp3 {{ margin-left: {-round(250*u)}px; }}
  .kp-ic {{ flex: none; width: {round(76*u)}px; height: {round(76*u)}px; border-radius: 50%; background: {acc}; color: {on_acc}; display: flex; align-items: center; justify-content: center; }}
  .kp-ic svg {{ width: 56%; height: 56%; }}
  .kp-l {{ font-size: {round(52*u)}px; font-weight: 750; letter-spacing: -.02em; }}
  .kq-card {{ position: absolute; border-radius: {round(34*u)}px; background: #fff; color: #17171a; box-shadow: {e3}; overflow: hidden; opacity: 0; }}
  .kq-q {{ position: absolute; left: {round(36*u)}px; right: {round(36*u)}px; top: {round(36*u)}px; font-size: {round(50*u)}px; font-weight: 800; letter-spacing: -.02em; line-height: 1.05; }}
  .kq-q .kq-w {{ display: inline-block; margin-right: .22em; }}
  .kq-o {{ position: absolute; left: {round(36*u)}px; right: {round(36*u)}px; border-radius: {round(22*u)}px; background: #f2f1ee; overflow: hidden; display: flex;
          align-items: center; padding: 0 {round(28*u)}px; box-sizing: border-box; opacity: 0; }}
  .kq-f {{ position: absolute; inset: 0; background: {acc}; transform-origin: 0 50%; transform: scaleX(0); }}
  .kq-l {{ position: relative; font-size: {round(40*u)}px; font-weight: 700; }}
  .kq-ok {{ position: relative; margin-left: auto; width: {round(52*u)}px; height: {round(52*u)}px; border-radius: 50%; background: #17171a; color: #fff;
           display: flex; align-items: center; justify-content: center; font-size: {round(30*u)}px; opacity: 0; }}
  .kq-sheen {{ position: absolute; top: -10%; bottom: -10%; left: 0; width: 45%; transform: translateX(-150%) skewX(-18deg); pointer-events: none;
              background: linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.55), rgba(255,255,255,0)); mix-blend-mode: soft-light; }}"""


TYPES = {"calendar": calendar, "big": big, "chips": chips, "poll": poll}
