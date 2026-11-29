"""KIT « niveau création » — famille DONNÉES : revenus (revenue) et tableau de bord (kpi).

Même contrat que kit.py : TYPES = {"revenue": fn, "kpi": fn}, fn(b, sid, s0, d, W, ph, u, esc) -> (html, js) et
css(W, ph, acc, on_acc). Toute la géométrie (courbes lissées monotones, échantillonnage à longueur d'arc égale pour le
point « live », barres, traits de rappel, trajets des pastilles) est calculée ici en Python ; la page ne joue que des
tweens GSAP déterministes avec les courbes de la marque (d.out, d.inOut, d.in, d.pop). Les nombres montent en compteur
kilométrique (une colonne par chiffre, chasse fixe, report vers l'avant), jamais en textContent qui papillote.

  {"type": "revenue", "word": "…", "title": "Ceux qui ont compris en premier", "value": 8431.65, "currency": "€",
   "points": [2, 3, 3, 5, 8], "labels": ["juil.", "août", "sept.", "oct.", "nov."], "delta": "+18 %",
   "payments": [{"label": "Paiement reçu", "sub": "Campagne UGC", "amount": "+1 200,00 €"}], "label": "Revenus"}
      (value = total final ; chaque paiement « plonge » dans le total qui s'incrémente de son montant ;
       delta sinon trend, sinon calculé sur points s'ils sont donnés ; labels facultatifs)
  {"type": "kpi", "word": "…", "title": "Un mois de contenu", "label": "Tableau de bord", "period": "30 derniers jours",
   "cards": [{"label": "Vues", "value": 128400, "unit": "", "delta": "+32 %", "points": [3, 4, 4, 6, 9]}, …],
   "bars": {"labels": ["lun", "mar", …], "values": [12, 18, …], "highlight": 4, "unit": "", "note": "record de la semaine"}}
      (3 cartes au plus ; highlight = index ou libellé de la barre clé, sinon la plus haute)
Chiffres et textes : uniquement ceux du JSON ; le remplissage (quadrillage, chrome d'appli) est neutre.
"""
import math
import re

ARROW_IN = ('<svg viewBox="0 0 24 24"><path d="M17 7 L7 17 M7 9 L7 17 L15 17" fill="none" stroke="currentColor" stroke-width="2.6" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>')
NNBSP = chr(0x202F)  # espace fine insécable (milliers)
NCELL = 21  # colonne du compteur : vide, 0-9, 0-9 (le report part vers l'avant)


# ---------------------------------------------------------------- outils

def tw(sel, frm, to, t, imm=False):
    return f'  tl.fromTo("{sel}", {{ {frm} }}, {{ {to}, immediateRender: {"true" if imm else "false"} }}, {round(t, 3)});'


def to_(sel, to, t):
    return f'  tl.to("{sel}", {{ {to} }}, {round(t, 3)});'


def fr_num(v, dec=0):
    """8431.65 -> « 8 431,65 » (espace fine insécable, virgule décimale)."""
    s = f"{abs(float(v)):,.{dec}f}".replace(",", NNBSP).replace(".", ",")
    return ("-" if float(v) < 0 else "") + s


def num(x):
    """Nombre depuis le JSON : 1200, "1 200,00 €", "+1.200,50", "12,5 k" -> float (None si illisible)."""
    if isinstance(x, (int, float)):
        return float(x)
    s = re.sub(r"[\s\u202f\u00a0]", "", str(x or ""))
    neg = s.startswith(("-", "−"))
    s = re.sub(r"[^0-9.,]", "", s)
    if not s:
        return None
    if "," in s and "." in s:  # le dernier séparateur est la décimale
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) != 3 else s.replace(",", "")
    elif s.count(".") > 1 or (s.count(".") == 1 and len(s.split(".")[-1]) == 3 and len(s) > 4):
        s = s.replace(".", "")
    try:
        return -float(s) if neg else float(s)
    except ValueError:
        return None


def decimals(x):
    """Décimales à afficher pour une valeur du JSON (gardées telles que données, 2 au plus)."""
    if isinstance(x, int):
        return 0
    if isinstance(x, float):
        return 0 if x == int(x) else min(2, len(repr(x).split(".")[-1]))
    m = re.search(r"[.,](\d{1,2})(?!\d)", str(x))
    return len(m.group(1)) if m else 0


def _hex(c):
    c = str(c).lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) if re.fullmatch(r"[0-9a-fA-F]{6}", c) else None


def ink_acc(acc):
    """Accent lisible en trait fin sur surface claire (un jaune vif est assombri)."""
    rgb = _hex(acc)
    if not rgb:
        return acc
    lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    if lum < 150:
        return acc
    k = 0.32 if lum > 200 else 0.18
    return "#" + "".join(f"{round(c * (1 - k) + 0x17 * k):02x}" for c in rgb)


def words(text, esc, cls="kd-w"):
    return " ".join(f'<span class="{cls}">{esc(w)}</span>' for w in str(text).split())


def delta_html(txt, esc, cls="kd-dl"):
    t = str(txt).strip()
    down = t.startswith(("-", "−", "▼"))
    t = t.lstrip("▲▼ ")
    return f'<span class="{cls}{" dn" if down else ""}"><i>{"▼" if down else "▲"}</i>{esc(t)}</span>'


# ---------------------------------------------------------------- compteur kilométrique

class Odo:
    """Chiffres qui roulent par étapes (0 -> v1 -> v2 …), une colonne par chiffre, chasse fixe, alignés à droite.
    Les séparateurs (espace fine, virgule) n'apparaissent que quand un chiffre les précède."""

    def __init__(self, values, dec):
        self.dec = dec
        strs = [fr_num(abs(v), dec) for v in values]
        self.L = max(len(s) for s in strs)
        self.stages = [s.rjust(self.L) for s in strs]
        self.tpl = max(strs, key=len).rjust(self.L)
        self.cols = [i for i, ch in enumerate(self.tpl) if ch.isdigit()]

    def html(self, cls="kd-od"):
        out = []
        for ch in self.tpl:
            if ch.isdigit():
                cells = "<i></i>" + "".join(f'<i data-d="{k % 10}"></i>' for k in range(20))  # chiffre en ::before (cellules hors fenêtre : pas de texte caché)
                out.append(f'<span class="kd-c"><span class="kd-r">{cells}</span></span>')
            else:
                out.append(f'<span class="kd-s">{"," if ch == "," else "&#8239;"}</span>')
        return f'<span class="{cls}">{"".join(out)}</span>'

    def js(self, sel, times, dur=0.7, durs=None):
        """times[j] : instant où l'étape j commence à rouler. Les colonnes changées roulent de gauche à droite,
        les unités arrivent en dernier, en ressort."""
        js, prev, seps = [], {i: 0 for i in self.cols}, {}
        col_k = {i: k for k, i in enumerate(self.cols)}
        sep_k = {i: k for k, i in enumerate(i for i, ch in enumerate(self.tpl) if not ch.isdigit())}
        for j, (t, s) in enumerate(zip(times, self.stages)):
            dj = durs[j] if durs else dur
            changed = []
            for i in self.cols:
                ch = s[i]
                new = 0 if ch == " " else 1 + int(ch)
                old = prev[i]
                if new == old:
                    continue
                to = new if (new == 0 or old == 0 or new >= old) else new + 10  # report vers l'avant
                changed.append((i, old, to))
                prev[i] = new
            for r, (i, old, to) in enumerate(changed):
                js.append(f'  tl.fromTo(document.querySelectorAll("{sel} .kd-r")[{col_k[i]}], {{ yPercent: {-old * 100 / NCELL:.4f} }}, '
                          f'{{ yPercent: {-to * 100 / NCELL:.4f}, duration: {round(dj + 0.06 * r, 3)}, ease: "d.pop", immediateRender: false }}, '
                          f'{round(t + 0.04 * r, 3)});')
            for i, ch in enumerate(self.tpl):
                if ch.isdigit():
                    continue
                vis = s[i] != " "
                if vis != seps.get(i, False):
                    js.append(f'  tl.fromTo(document.querySelectorAll("{sel} .kd-s")[{sep_k[i]}], {{ opacity: {0 if vis else 1} }}, '
                              f'{{ opacity: {1 if vis else 0}, duration: 0.12, immediateRender: false }}, {round(t + 0.05, 3)});')
                    seps[i] = vis
        return js


# ---------------------------------------------------------------- courbes

def mono_curve(P):
    """Courbe lissée monotone (Fritsch-Carlson : jamais de bosse au-dessus d'un point) -> (d, segments de Bézier)."""
    if len(P) == 1:
        P = [P[0], (P[0][0] + 1, P[0][1])]
    n = len(P)
    dx = [P[i + 1][0] - P[i][0] or 1e-6 for i in range(n - 1)]
    sl = [(P[i + 1][1] - P[i][1]) / dx[i] for i in range(n - 1)]
    m = [sl[0]] + [0 if sl[i - 1] * sl[i] <= 0 else (sl[i - 1] + sl[i]) / 2 for i in range(1, n - 1)] + [sl[-1]]
    for i in range(n - 1):
        if sl[i] == 0:
            m[i] = m[i + 1] = 0
            continue
        a, b_ = m[i] / sl[i], m[i + 1] / sl[i]
        h = a * a + b_ * b_
        if h > 9:
            t = 3 / math.sqrt(h)
            m[i], m[i + 1] = t * a * sl[i], t * b_ * sl[i]
    segs, dstr = [], f"M {P[0][0]:.1f} {P[0][1]:.1f}"
    for i in range(n - 1):
        h = dx[i] / 3
        c1 = (P[i][0] + h, P[i][1] + m[i] * h)
        c2 = (P[i + 1][0] - h, P[i + 1][1] - m[i + 1] * h)
        segs.append((P[i], c1, c2, P[i + 1]))
        dstr += f" C {c1[0]:.1f} {c1[1]:.1f}, {c2[0]:.1f} {c2[1]:.1f}, {P[i + 1][0]:.1f} {P[i + 1][1]:.1f}"
    return dstr, segs


def arc_samples(segs, n=96):
    """n points à longueur d'arc égale : le point « live » colle au trait qui se dessine (stroke-dashoffset)."""
    pts = []
    for p0, c1, c2, p1 in segs:
        for k in range(0 if not pts else 1, 33):
            t = k / 32
            a, b_, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
            pts.append((a * p0[0] + b_ * c1[0] + c * c2[0] + d * p1[0], a * p0[1] + b_ * c1[1] + c * c2[1] + d * p1[1]))
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.dist(pts[i - 1], pts[i]))
    tot, out, j = cum[-1] or 1, [], 0
    for k in range(n):
        s = tot * k / (n - 1)
        while j < len(cum) - 2 and cum[j + 1] < s:
            j += 1
        r = (s - cum[j]) / ((cum[j + 1] - cum[j]) or 1)
        out.append((pts[j][0] + (pts[j + 1][0] - pts[j][0]) * r, pts[j][1] + (pts[j + 1][1] - pts[j][1]) * r))
    return out


def card_in(S, T, js, title=True):
    """Acte 1 commun : la carte se pose, inclinée, pendant que la caméra glisse déjà."""
    js.append(tw(f"{S} .kd-card", "opacity: 0, rotationX: 18, y: 60, z: -200, scale: 0.92, transformPerspective: 1600, transformOrigin: '50% 100%'",
                 "opacity: 1, rotationX: 7, y: 0, z: 0, scale: 1, duration: 0.55, ease: 'd.out'", T(0.0)))
    js.append(tw(f"{S} .kd-cam", "scale: 0.97, x: 18", "scale: 1, x: 0, duration: 1.1, ease: 'd.inOut'", T(0.0)))
    if title:
        js.append(f'  tl.fromTo("{S} .kd-title .kd-w", {{ yPercent: 105, clipPath: "inset(-25% -8% 105% -8%)" }}, {{ yPercent: 0, '
                  f'clipPath: "inset(-25% -8% -14% -8%)", duration: 0.6, stagger: 0.07, ease: "power4.out", immediateRender: false }}, {T(0.05)});')
    js.append(tw(f"{S} .kd-head > *", "opacity: 0, y: 12", "opacity: 1, y: 0, duration: 0.35, stagger: 0.05, ease: 'd.out'", T(0.15)))


def breathe(S, T, d, f, u, js, at):
    """Acte 5 commun : léger recul, l'inclinaison retombe à plat en ressort, dérive lente jusqu'à la fin."""
    js.append(to_(f"{S} .kd-cam", "scale: 1.03, duration: 0.7, ease: 'd.inOut'", T(at)))
    js.append(to_(f"{S} .kd-card", "rotationX: 0, duration: 0.8, ease: 'd.pop'", T(at)))
    end = at + 0.75
    if d > end * f + 0.3:
        js.append(tw(f"{S} .kd-stage", "y: 0", f"y: {-round(10 * u)}, duration: {round(d - end * f, 2)}, ease: 'none'", T(end)))


def frame(b, W, ph, u, esc):
    """Titre facultatif + zone de la carte (au-dessus de la couture des sous-titres, ph*0.86)."""
    m = round(56 * u)
    CW = W - 2 * m
    title_h = round(96 * u) if b.get("title") else 0
    top = round(ph * 0.035) + title_h
    CH = round(max(420 * u, min(ph * 0.86 - top, 760 * u)))
    title = f'<div class="kd-title">{words(b["title"], esc)}</div>' if b.get("title") else ""
    return m, CW, CH, top, title


# ---------------------------------------------------------------- revenus

def revenue(b, sid, s0, d, W, ph, u, esc):
    """Revenus niveau création : total en compteur kilométrique, courbe lissée qui se dessine avec son aire en dégradé et
    un point « live » qui la suit, pastilles de paiement qui arrivent puis plongent dans le total (qui s'incrémente de
    leur montant), pastille de variation au bout de la courbe, reflet."""
    cur = str(b.get("currency", "€"))
    total = num(b.get("value", 0)) or 0.0
    dec = decimals(b.get("value", 0))
    pays = [p for p in b.get("payments", []) if isinstance(p, dict)][:3]
    # temps fort court (cartes : ~1,6 s) : on garde les derniers paiements qui tiennent sans précipiter la chorégraphie
    span = lambda n: (max(1.95, 0.72 + 0.6 * (n - 1) + 0.92) if n else 1.95) + 1.2  # noqa: E731
    while pays and d / span(len(pays)) < 0.62:
        pays = pays[1:]
    amts = [num(p.get("amount")) for p in pays]
    # étapes du total : avant les paiements, puis + chaque montant (le dernier tombe pile sur value)
    if pays and all(a is not None and a > 0 for a in amts) and sum(amts) < total:
        stages = [total - sum(amts)]
        for a in amts:
            stages.append(stages[-1] + a)
        stages[-1] = total
    elif pays:
        stages = [total * (k + 1) / (len(pays) + 2) for k in range(len(pays) + 1)] + [total]
        stages = stages[:1] + stages[-len(pays):]
    else:
        stages = [total]
    od = Odo(stages, dec)
    given_pts = bool(b.get("points"))
    pts = [num(x) or 0.0 for x in (b.get("points") or [1, 2, 2, 3, 5, 8])][:24] or [1.0, 2.0]
    delta = b.get("delta") or b.get("trend")
    if not delta and given_pts and len(pts) > 1 and pts[0] > 0:
        pc = (pts[-1] - pts[0]) / pts[0] * 100
        delta = ("+" if pc >= 0 else "−") + fr_num(abs(pc), 0 if abs(pc) >= 10 else 1) + NNBSP + "%"

    f = max(0.42, min(1.0, d / span(len(pays))))  # chorégraphie resserrée si le temps fort est court
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731
    m, CW, CH, top, title = frame(b, W, ph, u, esc)
    pad = round(36 * u)
    head_h = round(50 * u)
    before = cur in ("$", "£", "US$", "CHF")
    nch = od.L + len(cur) + 1
    fs = round(min(124 * u, CW * 0.64 / (nch * 0.6)))
    amt_top = pad + head_h + round(14 * u)
    amt_w = nch * 0.6 * fs
    labels = [str(x) for x in (b.get("labels") or [])][:len(pts)] if b.get("labels") else []
    lab_h = round(38 * u) if labels else 0
    cx0, cy0 = pad, amt_top + fs + round(40 * u)
    cw_ = CW - 2 * pad
    ch_ = CH - pad - lab_h - cy0
    lo = min(pts) - (max(pts) - min(pts)) * 0.35 if min(pts) >= 0 else min(pts)
    lo = max(0.0, lo) if min(pts) >= 0 else lo
    hi = (max(pts) - lo) * 1.14 + lo or 1
    inset = round(14 * u)
    P = [(inset + (cw_ - 2 * inset) * i / max(1, len(pts) - 1), ch_ - ch_ * (y - lo) / (hi - lo)) for i, y in enumerate(pts)]
    dline, segs = mono_curve(P)
    samp = arc_samples(segs)
    ex, ey = P[-1]
    darea = dline + f" L {P[-1][0]:.1f} {ch_} L {P[0][0]:.1f} {ch_} Z"
    grid = "".join(f'<line x1="0" x2="{cw_}" y1="{ch_ * k / 4:.1f}" y2="{ch_ * k / 4:.1f}" class="{"kd-base" if k == 4 else "kd-gl"}" pathLength="1000"/>'
                   for k in range(5))
    xl = "".join(f'<span class="kd-xl" style="left:{P[min(i, len(P) - 1)][0]:.1f}px">{esc(t)}</span>' for i, t in enumerate(labels))
    tag_h = round(54 * u)
    # au-dessus et à gauche du bout de la courbe (déborde dans la marge sous le total s'il le faut), sinon à gauche
    tag_style = (f"right:{cw_ - ex + round(30 * u):.0f}px;top:{ey - tag_h / 2:.0f}px" if ey - tag_h - round(22 * u) < -round(34 * u)
                 else f"right:{cw_ - ex + round(6 * u):.0f}px;top:{ey - tag_h - round(22 * u):.0f}px")
    dtag = f'<div class="kd-tag" style="{tag_style}">{delta_html(delta, esc, "kd-dl kd-big")}</div>' if delta else ""
    chart = (f'<div class="kd-chart" style="left:{cx0}px;top:{cy0}px;width:{cw_}px;height:{ch_}px">'
             f'<svg width="{cw_}" height="{ch_}" viewBox="0 0 {cw_} {ch_}"><defs>'
             f'<linearGradient id="kdg-{sid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="kd-g0"/><stop offset="1" class="kd-g1"/></linearGradient>'
             f'<clipPath id="kdc-{sid}"><rect class="kd-cr" x="0" y="-20" width="0" height="{ch_ + 40}"/></clipPath></defs>{grid}'
             f'<path class="kd-area" d="{darea}" fill="url(#kdg-{sid})" clip-path="url(#kdc-{sid})"/>'
             f'<path class="kd-ln" d="{dline}" pathLength="1000"/></svg>'
             f'<div class="kd-vl" style="height:{ch_}px"></div><div class="kd-live"><i></i><b></b></div>{dtag}{xl}</div>')
    amount = (f'<div class="kd-amt" style="left:{pad}px;top:{amt_top}px;font-size:{fs}px">'
              + (f'<span class="kd-cur pre">{esc(cur)}</span>' if before else "") + od.html()
              + ("" if before else f'<span class="kd-cur">{esc(cur)}</span>') + '</div>')
    head = (f'<div class="kd-head"><span class="kd-lab">{esc(b.get("label", "Revenus"))}</span>'
            f'<span class="kd-on"><i></i>En direct</span><span class="kd-more"><i></i><i></i><i></i></span></div>')
    pw, phh = round(440 * u), round(86 * u)
    px, py = CW - pw + round(28 * u), amt_top + (fs - phh) / 2
    toasts = "".join(f'<div class="kd-pay p{j}" style="left:{px:.0f}px;top:{py:.0f}px;width:{pw}px;height:{phh}px">'
                     f'<span class="kd-pi">{ARROW_IN}</span><span class="kd-pt"><b>{esc(p.get("label", "Paiement reçu"))}</b>'
                     f'<small>{esc(p.get("sub", ""))}</small></span><span class="kd-pa">{esc(p.get("amount", ""))}</span></div>'
                     for j, p in enumerate(pays))
    hx, hy = pad + amt_w * (0.86 if not before else 0.9), amt_top + fs * 0.5  # point d'impact : côté des unités
    html = (f'{title}<div class="kd-stage" style="top:{top}px;left:{m}px;width:{CW}px;height:{CH}px"><div class="kd-cam">'
            f'<div class="kd-card" style="width:{CW}px;height:{CH}px">{head}{amount}{chart}<div class="kd-sheen"></div></div>'
            f'<div class="kd-rip" style="left:{hx:.0f}px;top:{hy:.0f}px"></div>{toasts}</div></div>')

    S = f"#{sid}"
    js = []
    card_in(S, T, js, bool(title))
    js.append(tw(f"{S} .kd-on i", "opacity: 1", f"opacity: 0.25, duration: 0.45, yoyo: true, repeat: {max(1, int(d / 0.9) * 2 - 1)}, ease: 'd.inOut'", T(0.4)))
    # 2. peupler : quadrillage qui se trace, total qui roule depuis le vide jusqu'au solde d'avant les paiements
    js.append(tw(f"{S} .kd-chart line", "strokeDashoffset: 1000", "strokeDashoffset: 0, duration: 0.6, stagger: 0.05, ease: 'd.out'", T(0.2)))
    if labels:
        js.append(tw(f"{S} .kd-xl", "opacity: 0, y: 8", "opacity: 1, y: 0, duration: 0.3, stagger: 0.04, ease: 'd.out'", T(0.4)))
    js.append(tw(f"{S} .kd-cur", "opacity: 0, x: -10", "opacity: 1, x: 0, duration: 0.3, ease: 'd.out'", T(0.3)))
    t_draw, dur_draw = 0.38, 1.55
    roll_t = [T(0.3)]
    # 3. agir : la courbe se dessine, le point live la suit (même tween : trait, aire, point, repère vertical)
    js.append(tw(f"{S} .kd-live, {S} .kd-vl", "opacity: 0, scale: 0.4", "opacity: 1, scale: 1, duration: 0.25, ease: 'd.pop'", T(t_draw)))
    arr = "[" + ",".join(f"[{x:.1f},{y:.1f}]" for x, y in samp) + "]"
    js.append(f'  (function () {{ var S = document.querySelector("{S}"), P = {arr}, N = P.length, L = S.querySelector(".kd-ln"), '
              f'R = S.querySelector(".kd-cr"), D = S.querySelector(".kd-live"), V = S.querySelector(".kd-vl"), o = {{ v: 0 }};'
              f' function put(v) {{ var q = v * (N - 1), i = Math.min(N - 2, Math.floor(q)), r = q - i, x = P[i][0] + (P[i + 1][0] - P[i][0]) * r,'
              f' y = P[i][1] + (P[i + 1][1] - P[i][1]) * r; L.style.strokeDashoffset = 1000 * (1 - v); R.setAttribute("width", v >= 1 ? {cw_} : x);'
              f' gsap.set(D, {{ x: x, y: y }}); gsap.set(V, {{ x: x }}); }} put(0);'
              f' tl.fromTo(o, {{ v: 0 }}, {{ v: 1, duration: {round(dur_draw * f, 3)}, ease: "d.inOut", immediateRender: false, '
              f'onUpdate: function () {{ put(o.v); }} }}, {T(t_draw)}); }})();')
    t_end = t_draw + dur_draw
    halo_from = T(t_draw + 0.2)
    reps = max(1, int((s0 + d - halo_from) / 1.1))
    js.append(tw(f"{S} .kd-live b", "scale: 0.6, opacity: 0.55", f"scale: 2.6, opacity: 0, duration: 1.1, repeat: {reps - 1}, ease: 'd.out'", halo_from))
    # pastilles de paiement : arrivent en ressort, se posent, plongent en arc dans le total qui roule au contact
    t_p, step = 0.72, 0.6  # la suivante arrive quand la précédente a quitté sa place
    for j in range(len(pays)):
        ta = t_p + step * j
        sj = f"{S} .p{j}"
        dx = hx - (px + pw / 2)
        dy = hy - (py + phh / 2)
        js.append(tw(sj, "opacity: 0", "opacity: 1, duration: 0.14, ease: 'd.out'", T(ta)))
        js.append(tw(sj, f"x: {round(140 * u)}, y: 0, scale: 0.86, rotation: 4",
                     "x: 0, y: 0, scale: 1, rotation: 0, duration: 0.42, ease: 'd.pop'", T(ta)))
        tdv = ta + 0.5
        js.append(to_(sj, f"x: {dx:.0f}, duration: 0.38, ease: 'd.inOut'", T(tdv)))
        js.append(to_(sj, f"y: {dy - 46 * u:.0f}, duration: 0.17, ease: 'd.out'", T(tdv)))
        js.append(to_(sj, f"y: {dy:.0f}, duration: 0.21, ease: 'd.in'", T(tdv + 0.17)))
        js.append(to_(sj, "scale: 0.18, rotation: -6, duration: 0.38, ease: 'd.in'", T(tdv)))
        js.append(to_(sj, "opacity: 0, duration: 0.12, ease: 'd.in'", T(tdv + 0.28)))
        hit = tdv + 0.36
        roll_t.append(T(hit))
        js.append(tw(f"{S} .kd-amt", "scale: 1", "scale: 1.045, duration: 0.11, yoyo: true, repeat: 1, ease: 'd.inOut'", T(hit)))
        js.append(tw(f"{S} .kd-rip", "scale: 0, opacity: 0.6", "scale: 2.4, opacity: 0, duration: 0.5, ease: 'd.out'", T(hit)))
    js += od.js(f"{S} .kd-amt", roll_t, durs=[0.75] + [0.45] * len(pays))
    # caméra : rapprochement vers le bout de la courbe pendant qu'elle finit de se dessiner
    js.append(tw(f"{S} .kd-cam", f"scale: 1, transformOrigin: '{cx0 + ex:.0f}px {cy0 + ey:.0f}px'", "scale: 1.06, duration: 0.9, ease: 'd.inOut'", T(1.2)))
    # 4. payoff : la variation éclot au bout de la courbe, le chrome s'efface, reflet
    t_pay = max(t_end + 0.02, t_p + step * (len(pays) - 1) + 0.92) if pays else t_end + 0.02
    if dtag:
        js.append(tw(f"{S} .kd-tag", "opacity: 0, scale: 0.6, y: 14", "opacity: 1, scale: 1, y: 0, duration: 0.45, ease: 'd.pop'", T(t_end - 0.05)))
    js.append(to_(f"{S} .kd-on, {S} .kd-more, {S} .kd-gl", "opacity: 0.35, duration: 0.35, ease: 'd.out'", T(t_pay)))
    js.append(tw(f"{S} .kd-amt", "scale: 1", "scale: 1.06, duration: 0.16, yoyo: true, repeat: 1, ease: 'd.inOut'", T(t_pay + 0.05)))
    js.append(tw(f"{S} .kd-sheen", "xPercent: -140", "xPercent: 140, duration: 0.8, ease: 'd.inOut'", T(t_pay + 0.1)))
    breathe(S, T, d, f, u, js, t_pay + 0.45)
    return html, js


# ---------------------------------------------------------------- tableau de bord

def kpi(b, sid, s0, d, W, ph, u, esc):
    """Tableau de bord niveau création : 3 cartes KPI (compteurs, variations, sparklines qui se dessinent), barres qui
    poussent, caméra interne qui plonge sur la barre clé, trait de rappel qui annote la donnée clé, le reste s'efface."""
    cards = [c for c in b.get("cards", []) if isinstance(c, dict)][:3]
    bars = b.get("bars") or {}
    bv = [num(x) or 0.0 for x in bars.get("values", [])][:12]
    bl = [str(x) for x in bars.get("labels", [])][:len(bv)]
    hl = bars.get("highlight")
    if isinstance(hl, str) and hl in bl:
        hl = bl.index(hl)
    hl = int(hl) if isinstance(hl, (int, float)) and 0 <= int(hl) < len(bv) else (bv.index(max(bv)) if bv else None)

    f = max(0.42, min(1.0, d / (3.85 if (b.get("bars") or {}).get("values") else 2.7)))
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731
    m, CW, CH, top, title = frame(b, W, ph, u, esc)
    pad = round(32 * u)
    head_h = round(50 * u)
    gap = round(18 * u)
    kh = round(max(170 * u, min(CH * 0.31, 222 * u))) if cards else 0
    ky = pad + head_h + round(20 * u)
    nk = max(1, len(cards))
    kw = (CW - 2 * pad - (nk - 1) * gap) / nk
    pk = round(20 * u)
    sp_h = round(kh * 0.26)
    S = f"#{sid}"
    js = []
    kcards, odos = [], []
    for k, c in enumerate(cards):
        v = num(c.get("value", 0)) or 0.0
        od = Odo([v], decimals(c.get("value", 0)))
        odos.append(od)
        unit = str(c.get("unit", "") or "")
        fs = round(min(60 * u, (kw - 2 * pk) / ((od.L + len(unit) * 0.8 + (1 if v < 0 else 0)) * 0.62)))
        spark, sp_end = "", None
        cp = [num(x) or 0.0 for x in (c.get("points") or [])][:24]
        if len(cp) > 1:
            sw = kw - 2 * pk
            lo_, hi_ = min(cp), max(cp)
            rng = (hi_ - lo_) or 1
            Q = [(sw * i / (len(cp) - 1), sp_h - 4 * u - (sp_h - 10 * u) * (y - lo_) / rng) for i, y in enumerate(cp)]
            dq, _ = mono_curve(Q)
            sp_end = Q[-1]
            spark = (f'<svg class="kd-sp" width="{sw:.0f}" height="{sp_h}" viewBox="0 0 {sw:.0f} {sp_h}" style="left:{pk}px;bottom:{pk}px">'
                     f'<path d="{dq}" pathLength="1000"/><circle cx="{Q[-1][0]:.1f}" cy="{Q[-1][1]:.1f}" r="0"/></svg>')
        dl = delta_html(c["delta"], esc) if c.get("delta") not in (None, "") else ""
        kcards.append(f'<div class="kd-k k{k}" style="left:{pad + k * (kw + gap):.1f}px;top:{ky}px;width:{kw:.1f}px;height:{kh}px">'
                      f'<span class="kd-kl">{esc(c.get("label", ""))}</span>{dl}'
                      f'<div class="kd-kv" style="font-size:{fs}px">{"−" if v < 0 else ""}{od.html()}'
                      + (f'<small>{esc(unit)}</small>' if unit else "") + f'</div>{spark}</div>')
    # barres
    by0 = ky + kh + (round(30 * u) if cards else 0)
    lab_h = round(36 * u) if bl else round(8 * u)
    bh = CH - pad - lab_h - by0
    bw_ = CW - 2 * pad
    nb = max(1, len(bv))
    slot = bw_ / nb
    bwid = slot * (0.56 if nb > 4 else 0.42)
    vmax = max(bv) if bv else 1
    scale = bh * 0.6 / (vmax or 1)
    bars_html, bx_c, btop = [], [], []
    for i, v in enumerate(bv):
        h = max(round(6 * u), v * scale)
        x = slot * i + (slot - bwid) / 2
        bx_c.append(x + bwid / 2)
        btop.append(bh - h)
        key = " key" if i == hl else ""
        bars_html.append(f'<div class="kd-bar b{i}{key}" style="left:{x:.1f}px;width:{bwid:.1f}px;height:{h:.1f}px">'
                         + ('<i></i>' if key else "") + '</div>')
    blabs = "".join(f'<span class="kd-bl{" key" if i == hl else ""}" style="left:{bx_c[i]:.1f}px;top:{bh + round(10 * u)}px">{esc(t)}</span>'
                    for i, t in enumerate(bl))
    grid = "".join(f'<line x1="0" x2="{bw_}" y1="{bh - bh * 0.6 * k / 3:.1f}" y2="{bh - bh * 0.6 * k / 3:.1f}" class="{"kd-base" if k == 0 else "kd-gl"}" '
                   f'pathLength="1000"/>' for k in range(4))
    ann, zx, zy = "", CW / 2, by0 + bh / 2
    if hl is not None:
        bx, bt = bx_c[hl], btop[hl]
        zx, zy = pad + bx, by0 + bt
        side = -1 if bx > bw_ * 0.55 else 1
        lab_hh = round(66 * u)
        ly = min(bt - round(46 * u), max(lab_hh / 2 - round(10 * u), bh * 0.4 - round(40 * u)))
        ex1 = bx + side * round(34 * u)
        ex2 = ex1 + side * round(70 * u)
        lead = f"M {bx:.1f} {bt - 8 * u:.1f} L {ex1:.1f} {ly:.1f} L {ex2:.1f} {ly:.1f}"
        hv = bv[hl]
        aod = Odo([hv], decimals(bars["values"][hl]))
        odos.append(aod)
        bunit = str(bars.get("unit", "") or "")
        pos = (f"left:{ex2 + 10 * u:.0f}px" if side > 0 else f"right:{bw_ - ex2 + 10 * u:.0f}px")
        note = f'<small>{esc(bars["note"])}</small>' if bars.get("note") else ""
        ann = (f'<svg class="kd-lead" width="{bw_}" height="{bh}" viewBox="0 0 {bw_} {bh}"><path d="{lead}" pathLength="1000"/></svg>'
               f'<span class="kd-dot" style="left:{bx:.1f}px;top:{bt - 8 * u:.1f}px"></span>'
               f'<div class="kd-ann {"r" if side < 0 else "l"}" style="{pos};top:{ly - lab_hh / 2:.0f}px;height:{lab_hh}px">'
               f'<b>{aod.html("kd-od kd-aod")}' + (f'<em>{esc(bunit)}</em>' if bunit else "") + f'</b>{note}</div>')
    chart = (f'<div class="kd-bars" style="left:{pad}px;top:{by0}px;width:{bw_}px;height:{bh}px">'
             f'<svg class="kd-grid" width="{bw_}" height="{bh}" viewBox="0 0 {bw_} {bh}">{grid}</svg>{"".join(bars_html)}{blabs}{ann}</div>') if bv else ""
    period = f'<span class="kd-per">{esc(b["period"])}</span>' if b.get("period") else ""
    head = (f'<div class="kd-head"><span class="kd-lab kd-strong">{esc(b.get("label", "Tableau de bord"))}</span>{period}'
            f'<span class="kd-av"><i></i><i></i></span></div>')
    html = (f'{title}<div class="kd-stage" style="top:{top}px;left:{m}px;width:{CW}px;height:{CH}px"><div class="kd-cam">'
            f'<div class="kd-card" style="width:{CW}px;height:{CH}px"><div class="kd-world">{head}{"".join(kcards)}{chart}</div>'
            f'<div class="kd-sheen"></div></div></div></div>')

    card_in(S, T, js, bool(title))
    # 2. peupler : cartes KPI en cascade, compteurs, sparklines, variations
    js.append(tw(f"{S} .kd-k", "opacity: 0, y: 26, scale: 0.96", "opacity: 1, y: 0, scale: 1, duration: 0.45, stagger: 0.08, ease: 'd.out'", T(0.18)))
    for k in range(len(cards)):
        js += odos[k].js(f"{S} .k{k} .kd-kv", [T(0.32 + 0.1 * k)], dur=0.7)
        js.append(tw(f"{S} .k{k} .kd-sp path", "strokeDashoffset: 1000", "strokeDashoffset: 0, duration: 0.8, ease: 'd.inOut'",
                     T(0.4 + 0.1 * k)))
        js.append(tw(f"{S} .k{k} .kd-sp circle", "attr: { r: 0 }", f"attr: {{ r: {max(3, round(5 * u))} }}, duration: 0.3, ease: 'd.pop'", T(1.12 + 0.1 * k)))
        js.append(tw(f"{S} .k{k} .kd-dl", "opacity: 0, scale: 0.6, x: -8", "opacity: 1, scale: 1, x: 0, duration: 0.38, ease: 'd.pop'", T(0.86 + 0.1 * k)))
    if bv:
        js.append(tw(f"{S} .kd-grid line", "strokeDashoffset: 1000", "strokeDashoffset: 0, duration: 0.55, stagger: 0.05, ease: 'd.out'",
                     T(0.62)))
        js.append(tw(f"{S} .kd-bar", "scaleY: 0, transformOrigin: '50% 100%'",
                     f"scaleY: 1, duration: 0.55, stagger: {round(0.045 * f, 3)}, ease: 'd.out'", T(0.78)))
        js.append(tw(f"{S} .kd-bl", "opacity: 0, y: 8", "opacity: 1, y: 0, duration: 0.3, stagger: 0.03, ease: 'd.out'", T(0.8)))
    if hl is not None:
        # 3. agir : la caméra plonge dans la fenêtre sur la barre clé, qui se remplit de l'accent ; trait de rappel
        js.append(tw(f"{S} .kd-world", f"scale: 1, transformOrigin: '{zx:.0f}px {zy:.0f}px'", "scale: 1.12, duration: 0.8, ease: 'd.inOut'", T(1.42)))
        js.append(tw(f"{S} .kd-bar.key i", "scaleY: 0, transformOrigin: '50% 100%'", "scaleY: 1, duration: 0.45, ease: 'd.out'", T(1.58)))
        js.append(tw(f"{S} .kd-bl.key", "color: '#9a9aa2'", "color: '#17171a', duration: 0.3", T(1.6)))
        js.append(tw(f"{S} .kd-dot", "scale: 0", "scale: 1, duration: 0.35, ease: 'd.pop'", T(1.88)))
        js.append(tw(f"{S} .kd-lead path", "strokeDashoffset: 1000", "strokeDashoffset: 0, duration: 0.38, ease: 'd.inOut'", T(1.92)))
        ins = "inset(0% 100% 0% 0%)" if "kd-ann l" in ann else "inset(0% 0% 0% 100%)"
        js.append(tw(f"{S} .kd-ann", f"clipPath: '{ins}', opacity: 1", "clipPath: 'inset(0% 0% 0% 0%)', opacity: 1, duration: 0.42, ease: 'd.out'", T(2.2)))
        js += odos[-1].js(f"{S} .kd-ann", [T(2.24)], dur=0.6)
        # 4. payoff : la caméra recule, tout le reste s'efface, la barre clé et sa note restent ; reflet
        js.append(to_(f"{S} .kd-world", "scale: 1.06, duration: 0.85, ease: 'd.inOut'", T(2.62)))
        js.append(to_(f"{S} .kd-k, {S} .kd-bar:not(.key), {S} .kd-bl:not(.key), {S} .kd-grid, {S} .kd-head", "opacity: 0.28, duration: 0.45, ease: 'd.out'", T(2.66)))
        js.append(to_(f"{S} .kd-bar.key", "boxShadow: '0 0 0 6px rgba(255,255,255,1), 0 18px 40px rgba(0,0,0,.22)', duration: 0.4, ease: 'd.out'", T(2.7)))
        t_br = 3.1
    else:
        t_br = 1.9
    js.append(tw(f"{S} .kd-sheen", "xPercent: -140", "xPercent: 140, duration: 0.8, ease: 'd.inOut'", T(t_br - 0.4)))
    breathe(S, T, d, f, u, js, t_br)
    return html, js


# ---------------------------------------------------------------- styles

def css(W, ph, acc, on_acc):
    u = W / 1080
    ia = ink_acc(acc)
    r = lambda x: round(x * u)  # noqa: E731
    e3 = (f"0 0 0 1px rgba(0,0,0,.06), 0 {r(2)}px {r(4)}px rgba(0,0,0,.08), 0 {r(18)}px {r(40)}px rgba(0,0,0,.22), "
          f"0 {r(50)}px {r(90)}px rgba(0,0,0,.18)")
    e2 = f"0 0 0 1px rgba(0,0,0,.05), 0 {r(2)}px {r(3)}px rgba(0,0,0,.06), 0 {r(12)}px {r(28)}px rgba(0,0,0,.14)"
    return f"""
  .kd-title {{ position: absolute; left: {r(56)}px; right: {r(56)}px; top: {round(ph*0.035)}px; font-size: {r(64)}px; font-weight: 800;
              letter-spacing: -.03em; line-height: 1; color: #fff; text-shadow: 0 2px 14px rgba(0,0,0,.35); }}
  .kd-title .kd-w {{ display: inline-block; margin-right: .22em; }}
  #panel.light:not(.cards) .kd-title {{ color: #17171a; text-shadow: none; }}
  .kd-stage {{ position: absolute; perspective: {r(1600)}px; }}
  .kd-cam {{ position: absolute; inset: 0; transform-style: preserve-3d; }}
  .kd-card {{ position: absolute; left: 0; top: 0; border-radius: {r(30)}px; background: linear-gradient(180deg, #ffffff 0%, #f7f7f5 100%);
             box-shadow: {e3}; overflow: hidden; color: #17171a; font-family: inherit; }}
  .kd-card::before {{ content: ""; position: absolute; inset: 0; border-radius: inherit; box-shadow: inset 0 1px 0 rgba(255,255,255,.9); pointer-events: none; z-index: 3; }}
  .kd-world {{ position: absolute; inset: 0; }}
  .kd-head {{ position: absolute; left: {r(34)}px; right: {r(34)}px; top: {r(30)}px; height: {r(50)}px; display: flex; align-items: center; gap: {r(16)}px; }}
  .kd-lab {{ font-size: {r(27)}px; font-weight: 650; color: #6b6b72; letter-spacing: -.01em; }}
  .kd-lab.kd-strong {{ font-size: {r(34)}px; font-weight: 760; color: #17171a; letter-spacing: -.02em; }}
  .kd-on {{ display: flex; align-items: center; gap: {r(8)}px; padding: {r(6)}px {r(14)}px; border-radius: 99px; background: #f0f0ee; font-size: {r(19)}px;
           font-weight: 650; color: #55555c; }}
  .kd-on i {{ width: {r(9)}px; height: {r(9)}px; border-radius: 50%; background: #22a861; box-shadow: 0 0 0 {r(3)}px rgba(34,168,97,.18); }}
  .kd-more {{ margin-left: auto; display: flex; gap: {r(5)}px; padding: {r(14)}px {r(12)}px; border-radius: {r(12)}px; border: 1px solid #e6e6e3; }}
  .kd-more i {{ width: {r(6)}px; height: {r(6)}px; border-radius: 50%; background: #8b8b93; }}
  .kd-per {{ padding: {r(8)}px {r(16)}px; border-radius: {r(12)}px; border: 1px solid #e6e6e3; font-size: {r(20)}px; font-weight: 600; color: #55555c; }}
  .kd-av {{ margin-left: auto; display: flex; }}
  .kd-av i {{ width: {r(40)}px; height: {r(40)}px; border-radius: 50%; border: {r(3)}px solid #fff; margin-left: {-r(10)}px;
             background: linear-gradient(135deg, #e4e4e7, #c9c9cf); }}
  .kd-av i + i {{ background: linear-gradient(135deg, #d9d9de, #b4b4bb); }}
  /* compteur kilométrique */
  .kd-od {{ display: inline-flex; font-variant-numeric: tabular-nums; }}
  .kd-c {{ display: inline-block; height: 1em; overflow: hidden;
          -webkit-mask-image: linear-gradient(180deg, transparent 0%, #000 16%, #000 84%, transparent 100%);
          mask-image: linear-gradient(180deg, transparent 0%, #000 16%, #000 84%, transparent 100%); }}
  .kd-r {{ display: block; }}
  .kd-r i {{ display: block; height: 1em; font-style: normal; text-align: center; }}
  .kd-r i::before {{ content: attr(data-d); }}
  .kd-s {{ display: inline-block; opacity: 0; }}
  .kd-amt {{ position: absolute; display: flex; align-items: baseline; line-height: 1; font-weight: 800; letter-spacing: -.035em; color: #17171a;
            transform-origin: 0% 60%; white-space: nowrap; }}
  .kd-cur {{ margin-left: .16em; font-size: .62em; font-weight: 700; color: #9a9aa2; letter-spacing: 0; }}
  .kd-cur.pre {{ margin: 0 .08em 0 0; }}
  .kd-chart {{ position: absolute; }}
  .kd-chart svg, .kd-grid, .kd-lead {{ position: absolute; left: 0; top: 0; overflow: visible; }}
  .kd-gl {{ stroke: #e4e4e2; stroke-width: {max(1, r(1.5))}; stroke-dasharray: 1000; stroke-dashoffset: 1000; }}
  .kd-base {{ stroke: #d2d2d0; stroke-width: {max(1, r(2))}; stroke-dasharray: 1000; stroke-dashoffset: 1000; }}
  .kd-g0 {{ stop-color: {acc}; stop-opacity: .42; }}
  .kd-g1 {{ stop-color: {acc}; stop-opacity: 0; }}
  .kd-ln {{ fill: none; stroke: {ia}; stroke-width: {max(3, r(5))}; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 1000; stroke-dashoffset: 1000; }}
  .kd-vl {{ position: absolute; left: 0; top: 0; width: 0; border-left: {max(1, r(2))}px dashed {ia}; opacity: 0; margin-left: -1px;
           -webkit-mask-image: linear-gradient(180deg, transparent, #000 30%); mask-image: linear-gradient(180deg, transparent, #000 30%); }}
  .kd-live {{ position: absolute; left: 0; top: 0; width: 0; height: 0; opacity: 0; z-index: 2; }}
  .kd-live i, .kd-live b {{ position: absolute; left: {-r(11)}px; top: {-r(11)}px; width: {r(22)}px; height: {r(22)}px; border-radius: 50%; }}
  .kd-live i {{ background: {ia}; border: {r(4)}px solid #fff; box-sizing: border-box; box-shadow: 0 {r(3)}px {r(10)}px rgba(0,0,0,.25); z-index: 1; }}
  .kd-live b {{ background: {acc}; opacity: 0; }}
  .kd-xl {{ opacity: 0; position: absolute; top: 100%; margin-top: {r(12)}px; transform: translateX(-50%); font-size: {r(19)}px; font-weight: 600; color: #9a9aa2;
           white-space: nowrap; }}
  .kd-tag {{ position: absolute; opacity: 0; z-index: 3; transform-origin: 100% 100%; }}
  .kd-dl {{ display: inline-flex; align-items: center; gap: {r(5)}px; padding: {r(5)}px {r(11)}px; border-radius: 99px; background: {acc}; color: {on_acc};
           font-size: {r(19)}px; font-weight: 750; white-space: nowrap; font-variant-numeric: tabular-nums; }}
  .kd-dl i {{ font-style: normal; font-size: .7em; }}
  .kd-dl.dn {{ background: #fde8e8; color: #c4322f; }}
  .kd-dl.kd-big {{ font-size: {r(27)}px; padding: {r(10)}px {r(18)}px; box-shadow: 0 {r(10)}px {r(24)}px rgba(0,0,0,.18); }}
  .kd-pay {{ position: absolute; box-sizing: border-box; display: flex; align-items: center; gap: {r(14)}px; padding: 0 {r(18)}px 0 {r(14)}px;
            border-radius: {r(22)}px; background: #17171a; color: #fff; opacity: 0; z-index: 6;
            box-shadow: 0 {r(22)}px {r(46)}px rgba(0,0,0,.38), 0 0 0 1px rgba(255,255,255,.08); }}
  .kd-pi {{ flex: none; width: {r(54)}px; height: {r(54)}px; border-radius: {r(16)}px; background: {acc}; color: {on_acc}; display: flex;
           align-items: center; justify-content: center; }}
  .kd-pi svg {{ width: 56%; height: 56%; }}
  .kd-pt {{ display: flex; flex-direction: column; min-width: 0; flex: 1; line-height: 1.15; }}
  .kd-pt b {{ font-size: {r(22)}px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .kd-pt small {{ font-size: {r(18)}px; color: rgba(255,255,255,.6); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .kd-pa {{ font-size: {r(24)}px; font-weight: 800; color: {acc}; white-space: nowrap; font-variant-numeric: tabular-nums; }}
  .kd-rip {{ position: absolute; width: {r(80)}px; height: {r(80)}px; margin: {-r(40)}px 0 0 {-r(40)}px; border-radius: 50%;
            border: {max(2, r(4))}px solid {acc}; opacity: 0; z-index: 5; }}
  .kd-sheen {{ position: absolute; top: -10%; bottom: -10%; left: 0; width: 45%; pointer-events: none; transform: translateX(-140%) skewX(-18deg); z-index: 4;
              background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,.55) 50%, rgba(255,255,255,0) 100%); mix-blend-mode: soft-light; }}
  /* tableau de bord */
  .kd-k {{ position: absolute; opacity: 0; box-sizing: border-box; border-radius: {r(22)}px; background: #fff; box-shadow: {e2}; padding: {r(20)}px; }}
  .kd-kl {{ display: block; font-size: {r(21)}px; font-weight: 650; color: #6b6b72; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
           max-width: 62%; }}
  .kd-k .kd-dl {{ opacity: 0; position: absolute; right: {r(16)}px; top: {r(16)}px; font-size: {r(17)}px; padding: {r(4)}px {r(9)}px; }}
  .kd-kv {{ display: flex; align-items: baseline; margin-top: {r(12)}px; line-height: 1; font-weight: 800; letter-spacing: -.035em; white-space: nowrap; }}
  .kd-kv small {{ margin-left: .14em; font-size: .5em; font-weight: 700; color: #9a9aa2; letter-spacing: 0; }}
  .kd-sp {{ position: absolute; overflow: visible; }}
  .kd-sp path {{ fill: none; stroke: {ia}; stroke-width: {max(2, r(3.5))}; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 1000; stroke-dashoffset: 1000; }}
  .kd-sp circle {{ fill: {ia}; stroke: #fff; stroke-width: {max(1, r(2))}; }}
  .kd-bars {{ position: absolute; }}
  .kd-bar {{ position: absolute; bottom: 0; border-radius: {r(10)}px {r(10)}px {r(3)}px {r(3)}px; background: linear-gradient(180deg, #dcdce0, #e9e9ec); overflow: hidden;
             transform: scale(1, .001); transform-origin: 50% 100%; }}
  .kd-bar i {{ position: absolute; inset: 0; background: linear-gradient(180deg, {acc}, {ia}); transform: scale(1, .001); transform-origin: 50% 100%; }}
  .kd-bl {{ opacity: 0; position: absolute; transform: translateX(-50%); font-size: {r(19)}px; font-weight: 600; color: #9a9aa2; white-space: nowrap; }}
  .kd-lead path {{ fill: none; stroke: #17171a; stroke-width: {max(2, r(2.5))}; stroke-dasharray: 1000; stroke-dashoffset: 1000; stroke-linecap: round;
                  stroke-linejoin: round; }}
  .kd-dot {{ position: absolute; width: {r(18)}px; height: {r(18)}px; margin: {-r(9)}px 0 0 {-r(9)}px; border-radius: 50%; background: #17171a;
            border: {r(4)}px solid #fff; box-sizing: border-box; box-shadow: 0 {r(3)}px {r(8)}px rgba(0,0,0,.25); transform: scale(0); z-index: 2; }}
  .kd-ann {{ position: absolute; box-sizing: border-box; display: flex; flex-direction: column; justify-content: center; padding: 0 {r(18)}px;
            border-radius: {r(16)}px; background: #17171a; color: #fff; box-shadow: 0 {r(14)}px {r(30)}px rgba(0,0,0,.25); white-space: nowrap;
            clip-path: inset(0% 100% 0% 0%); z-index: 2; }}
  .kd-ann.r {{ clip-path: inset(0% 0% 0% 100%); align-items: flex-end; }}
  .kd-ann b {{ display: flex; align-items: baseline; font-size: {r(34)}px; font-weight: 800; letter-spacing: -.02em; line-height: 1; color: {acc}; }}
  .kd-ann em {{ font-style: normal; font-size: .6em; margin-left: .15em; }}
  .kd-ann small {{ margin-top: {r(4)}px; font-size: {r(17)}px; font-weight: 600; color: rgba(255,255,255,.7); }}"""


TYPES = {"revenue": revenue, "kpi": kpi}
