"""KIT · FAMILLE MONTAGE (niveau création) : timeline d'un logiciel de montage et tableau de tâches (kanban).
Même contrat que kit.py : TYPES = {"timeline": fn, "kanban": fn}, fn(b, sid, s0, d, W, ph, u, esc) -> (html, js) et
css(W, ph, acc, on_acc). Toute la géométrie est calculée ici (positions des clips avant / après chaque coupe, trajets du
curseur, décalages FLIP des cartes, instants où la tête de lecture franchit un raccord) : la page ne joue que des tweens
GSAP déterministes aux courbes de la marque (d.out, d.inOut, d.in, d.pop). Remplissage de densité neutre (vignettes
abstraites aux teintes dérivées de l'accent, formes d'onde, barres) : aucun texte inventé, les mots affichés viennent du JSON.

TIMELINE (compatible avec l'ancien JSON d'objets.py : title, tracks, label) :
  {"type": "timeline", "word": "…", "title": "Ce montage entier", "tracks": 4, "label": "monté par Claude",
   "duree": 30, "brut": 47, "clips": ["Accroche", "Démo", "Preuve", "Appel"], "coupes": 3, "projet": "reel_v3"}
    tracks  2 à 5 pistes (V3 V2 V1 / A1 A2 ; la dernière piste vidéo porte les vignettes, A1 la voix, A2 la musique)
    duree   durée finale du montage (secondes ou "0:30") : le compteur roule jusqu'à elle
    brut    durée du rush avant montage (facultatif) : le compteur part d'elle et descend à chaque coupe ;
            sans brut, il roule de 00:00 jusqu'à la durée finale au moment du payoff (jamais de chiffre inventé)
    clips   noms des plans gardés (affichés sur les clips de V1), 6 au plus ; sinon 5 plans sans nom
    coupes  nombre de passages retirés (silences, ratés) : 1 à 3 (2 au plus si le temps fort dure moins de 2,6 s)
    projet  nom du projet affiché en petit dans l'inspecteur (facultatif)

KANBAN :
  {"type": "kanban", "word": "…", "title": "Tout est suivi.", "board": "Production vidéo",
   "columns": [{"title": "À faire", "cards": ["Dérush", {"text": "Sous-titres", "tag": "Texte", "sub": "Lun."}]},
               {"title": "En cours", "cards": ["Montage"], "count": 4},
               {"title": "Terminé", "cards": ["Script"]}],
   "move": {"from": 0, "card": 0, "to": 1, "index": 0}, "then": {"from": 1, "card": 0, "to": 2}}
    columns 2 à 4 colonnes (3 conseillé) ; cartes = texte ou {"text", "tag", "sub"} ; "count" facultatif = compteur affiché
            (sinon le nombre de cartes), il roule de ±1 à chaque déplacement
    move    carte attrapée : colonne "from", "card" = rang dans la colonne (ou son texte), vers la colonne "to" au rang
            "index" (0 = en haut, par défaut) ; défaut : 1re carte de la 1re colonne vers le haut de la 2e
    then    2e déplacement facultatif (joué si le temps fort dure au moins 4,2 s), ou "moves": [{…}, {…}]
    label   facultatif : pastille finale sur la carte déplacée (sinon une coche si elle arrive dans la dernière colonne)
"""
import colorsys
import math
import random
import re

from kit import ARROW

BLADE = ('<svg viewBox="0 0 32 32"><rect x="5" y="9" width="22" height="14" rx="3.2" fill="#f5f5f7" stroke="#111" stroke-width="1.6"/>'
         '<rect x="10" y="14.6" width="12" height="2.8" rx="1.4" fill="#111"/><circle cx="10" cy="16" r="2.2" fill="#111"/>'
         '<circle cx="22" cy="16" r="2.2" fill="#111"/></svg>')
ICO_SEL = '<svg viewBox="0 0 24 24"><path d="M6 3 L6 19 L10.2 15.2 L13 21 L15.6 19.8 L12.9 14 L18.5 14 Z" fill="currentColor"/></svg>'
ICO_CUT = ('<svg viewBox="0 0 24 24"><rect x="3" y="7" width="18" height="10" rx="2.4" fill="none" stroke="currentColor" stroke-width="2"/>'
           '<rect x="7.5" y="11" width="9" height="2" rx="1" fill="currentColor"/></svg>')
ICO_SNAP = ('<svg viewBox="0 0 24 24"><path d="M7 4 v8 a5 5 0 0 0 10 0 V4" fill="none" stroke="currentColor" stroke-width="2.2"/>'
            '<path d="M5 4 h4 M15 4 h4" stroke="currentColor" stroke-width="2.2"/></svg>')
ICO_EYE = ('<svg viewBox="0 0 24 24"><path d="M2 12 C5 6 19 6 22 12 C19 18 5 18 2 12 Z" fill="none" stroke="currentColor" stroke-width="2"/>'
           '<circle cx="12" cy="12" r="3" fill="currentColor"/></svg>')
ICO_SPK = ('<svg viewBox="0 0 24 24"><path d="M4 9 h4 l5 -4 v14 l-5 -4 H4 Z" fill="currentColor"/>'
           '<path d="M16 9 a4 4 0 0 1 0 6" fill="none" stroke="currentColor" stroke-width="2"/></svg>')
ICO_CHECK = '<svg viewBox="0 0 24 24"><path d="M5 12.5 L10 17.5 L19 7" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
ICO_T = '<svg viewBox="0 0 24 24"><path d="M5 5 H19 M12 5 V20" stroke="currentColor" stroke-width="3" stroke-linecap="round"/></svg>'


# ---------------------------------------------------------------- primitives du module
def _split(vars_):
    """'a: 1, b: 'x, y'' -> [('a', '1'), ('b', "'x, y'")] (virgules de premier niveau seulement)."""
    out, depth, q, cur = [], 0, None, ""
    for ch in vars_:
        if q:
            q = None if ch == q else q
        elif ch in "'\"":
            q = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(cur)
            cur = ""
            continue
        cur += ch
    out.append(cur)
    return [(x.split(":", 1)[0].strip(), x.split(":", 1)[1].strip()) for x in out if ":" in x]


def fx(sel, frm, to, t):
    """Un tween fromTo explicite (les valeurs de départ s'enchaînent : juste à n'importe quelle image, dans les deux sens).
    Une propriété posée seulement au départ (position, origine) est recopiée à l'arrivée : GSAP n'anime que l'arrivée."""
    keys = {k for k, _ in _split(to)}
    extra = "".join(f", {k}: {v}" for k, v in _split(frm) if k not in keys)
    return f'  tl.fromTo("{sel}", {{ {frm} }}, {{ {to}{extra}, immediateRender: false }}, {round(t, 3)});'


def tt(sel, to, t):
    return f'  tl.to("{sel}", {{ {to} }}, {round(t, 3)});'


def cls_at(sel, cls, on, at):
    """Ajoute / retire une classe à un instant, de façon réversible (un petit tween porte l'état)."""
    return (f'  (function () {{ var el = document.querySelector("{sel}"), o = {{ v: 0 }};'
            f' tl.fromTo(o, {{ v: 0 }}, {{ v: 1, duration: 0.01, immediateRender: false, onUpdate: function () {{'
            f' el.classList.toggle("{cls}", {"o.v > 0.5" if on else "o.v < 0.5"}); }} }}, {round(at, 3)}); }})();')


PAL_HUES = (0.0, 0.5, 0.06, -0.08, 0.55, 0.12)  # vignettes : rotations de teinte autour de l'accent
TAG_HUES = (0.0, 0.5, 0.33, 0.75, 0.15)  # étiquettes et avatars du kanban


def _rgb(c):
    c = str(c or "").strip().lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    try:
        return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return (1.0, 0.83, 0.0)


def _hex(h, l, s):
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def _hls(c):
    return colorsys.rgb_to_hls(*_rgb(c))


def _rgba(c, a):
    r, g, b = _rgb(c)
    return f"rgba({round(r * 255)},{round(g * 255)},{round(b * 255)},{a})"


def tint(acc, dh=0.0, l=None, s=None):
    """Teinte dérivée de l'accent : rotation de teinte, luminosité et saturation imposées."""
    h, l0, s0 = _hls(acc)
    s0 = max(s0, 0.35)
    return _hex(h + dh, l0 if l is None else l, s0 if s is None else s)


def bez(x1, y1, x2, y2):
    """Bézier cubique (même calcul que motion.py) : progression -> valeur."""
    def at(t, p1, p2):
        return ((1 - 3 * p2 + 3 * p1) * t + (3 * p2 - 6 * p1)) * t * t + 3 * p1 * t

    def f(x):
        if x <= 0:
            return 0.0
        if x >= 1:
            return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(40):
            mid = (lo + hi) / 2
            if at(mid, x1, x2) < x:
                lo = mid
            else:
                hi = mid
        return at((lo + hi) / 2, y1, y2)
    return f


IN_OUT = bez(0.7, 0.0, 0.2, 1.0)  # d.inOut (style punchy)


def cross_time(x0, x1, xb, t0, dur, ease=IN_OUT):
    """Instant où un mouvement x0 -> x1 (courbe ease) franchit xb."""
    if (xb - x0) * (xb - x1) > 0 or x1 == x0:
        return None
    target = (xb - x0) / (x1 - x0)
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if ease(mid) < target:
            lo = mid
        else:
            hi = mid
    return t0 + dur * (lo + hi) / 2


def roll_html(s, cls):
    """Compteur qui roule : une fenêtre par chiffre (deux cases rendues à la volée : jamais de colonne 0-9 qui déborde
    du panneau), les autres caractères fixes. Départ vide ; roll_js fait arriver puis changer les chiffres."""
    out = []
    for ch in s:
        if ch.isdigit() or ch == " ":
            out.append('<span class="km-rd"><span class="km-rc"><i></i><i></i></span></span>')
        else:
            out.append(f'<span class="km-rs">{ch}</span>')
    return f'<span class="{cls}">{"".join(out)}</span>'


ROLL_FN = ('  window.kmRoll = window.kmRoll || function (el, v) { var b = Math.floor(v + 1e-6), f = Math.max(0, v - b), c = el.children, '
           'L = function (i) { return i >= 1 && i <= 10 ? String(i - 1) : ""; }; c[0].textContent = L(b); c[1].textContent = L(b + 1); '
           'el.style.transform = "translateY(" + (-f) + "em)"; };')


def roll_js(sel, a, b, t, dur=0.6):
    """Chaque chiffre passe de celui de a à celui de b (même gabarit ; espace = vide) en défilant, ressort d.pop ;
    les unités arrivent en dernier. La position est un nombre porté par le tween : juste à n'importe quelle image."""
    idx = lambda ch: 0 if ch == " " else int(ch) + 1  # noqa: E731
    cols = [(x, y) for x, y in zip(a, b) if x.isdigit() or x == " "]
    out, n = [ROLL_FN], len(cols)
    for k, (x, y) in enumerate(cols):
        if x == y:
            continue
        out.append(f'  (function () {{ var el = document.querySelectorAll("{sel} .km-rc")[{k}], o = {{ v: {idx(x)} }}; '
                   f'tl.fromTo(o, {{ v: {idx(x)} }}, {{ v: {idx(y)}, duration: {round(dur + 0.1 * (n - 1 - k), 3)}, ease: "d.pop", '
                   f'immediateRender: false, onUpdate: function () {{ kmRoll(el, o.v); }} }}, {round(t + 0.035 * k, 3)}); }})();')
    return out


def mmss(sec):
    sec = max(0, int(round(sec)))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def secs(v):
    """30, "30", "0:30", "1:05" -> secondes (None si absent)."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.match(r"^\s*(?:(\d+):)?(\d+(?:[.,]\d+)?)\s*s?\s*$", str(v))
    if not m:
        return None
    return int(m.group(1) or 0) * 60 + float(m.group(2).replace(",", "."))


# ---------------------------------------------------------------- vignettes abstraites
def scene(kind, w, h, cols, pid, sx=0.5, grey=False):
    """Plan abstrait (ciel, sol, silhouette) en SVG, sans texte : « face » (plan taille), « wide » (paysage), « obj » (produit)."""
    c1, c2, c3, c4 = ("var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)") if cols is None else cols
    g = (f'<linearGradient id="{pid}g" x1="0" y1="0" x2="0.3" y2="1"><stop offset="0" style="stop-color:{c1}"/>'
         f'<stop offset="1" style="stop-color:{c2}"/></linearGradient>'
         f'<radialGradient id="{pid}r" cx="{sx:.2f}" cy="0.35" r="0.7"><stop offset="0" stop-color="#fff" stop-opacity=".38"/>'
         f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>')
    body = f'<rect width="{w:.1f}" height="{h:.1f}" fill="url(#{pid}g)"/><rect width="{w:.1f}" height="{h:.1f}" fill="url(#{pid}r)"/>'
    cx = w * sx
    if kind == "face":
        body += (f'<rect x="0" y="{h * 0.78:.1f}" width="{w:.1f}" height="{h * 0.22:.1f}" style="fill:{c3}" opacity=".55"/>'
                 f'<circle cx="{cx:.1f}" cy="{h * 0.43:.1f}" r="{h * 0.16:.1f}" style="fill:{c4}"/>'
                 f'<rect x="{cx - h * 0.33:.1f}" y="{h * 0.64:.1f}" width="{h * 0.66:.1f}" height="{h * 0.6:.1f}" rx="{h * 0.22:.1f}" style="fill:{c4}"/>')
    elif kind == "wide":
        body += (f'<circle cx="{cx:.1f}" cy="{h * 0.36:.1f}" r="{h * 0.12:.1f}" fill="#fff" opacity=".55"/>'
                 f'<path d="M0 {h * 0.7:.1f} Q {w * 0.25:.1f} {h * 0.5:.1f} {w * 0.5:.1f} {h * 0.66:.1f} T {w:.1f} {h * 0.6:.1f} V {h:.1f} H 0 Z" style="fill:{c3}"/>'
                 f'<path d="M0 {h * 0.84:.1f} Q {w * 0.4:.1f} {h * 0.7:.1f} {w:.1f} {h * 0.82:.1f} V {h:.1f} H 0 Z" style="fill:{c4}" opacity=".8"/>')
    else:
        body += (f'<rect x="0" y="{h * 0.7:.1f}" width="{w:.1f}" height="{h * 0.3:.1f}" style="fill:{c3}"/>'
                 f'<ellipse cx="{cx:.1f}" cy="{h * 0.72:.1f}" rx="{h * 0.3:.1f}" ry="{h * 0.05:.1f}" fill="#000" opacity=".25"/>'
                 f'<rect x="{cx - h * 0.17:.1f}" y="{h * 0.3:.1f}" width="{h * 0.34:.1f}" height="{h * 0.42:.1f}" rx="{h * 0.06:.1f}" style="fill:{c4}"/>'
                 f'<rect x="{cx - h * 0.1:.1f}" y="{h * 0.36:.1f}" width="{h * 0.2:.1f}" height="{h * 0.05:.1f}" rx="{h * 0.02:.1f}" fill="#fff" opacity=".5"/>')
    return g, body


def strip_svg(kind, w, h, cols, pid, sx, grey=False):
    """Pellicule d'un clip : la vignette répétée (motif SVG), une fine séparation entre images."""
    fw = h * 16 / 9
    g, body = scene(kind, fw, h, None, pid + "f", sx)
    sep = f'<rect x="{fw - 1.2:.1f}" y="0" width="1.2" height="{h:.1f}" fill="#000" opacity=".35"/>'
    flt = ' style="filter:grayscale(.85) brightness(.62)"' if grey else ""
    return (f'<svg class="km-strip km-pal{cols}" width="{w:.1f}" height="{h:.1f}"{flt}><defs>{g}<pattern id="{pid}" width="{fw:.1f}" height="{h:.1f}" '
            f'patternUnits="userSpaceOnUse">{body}{sep}</pattern></defs><rect width="{w:.1f}" height="{h:.1f}" fill="url(#{pid})"/></svg>')


def wave_path(rng, w, h, speech=True, step=4.0, bw=2.2):
    """Forme d'onde en miroir (barres) : la voix = syllabes en bouffées, le silence = bruit de fond à peine visible."""
    n = max(2, int(w / step))
    if speech:
        bumps = [(rng.uniform(0, w), rng.uniform(w * 0.02, w * 0.07) + 6, rng.uniform(0.45, 1.0)) for _ in range(max(2, int(w / 26)))]
    else:
        bumps = [(rng.uniform(0, w), rng.uniform(6, 14), rng.uniform(0.08, 0.16)) for _ in range(max(1, int(w / 120)))]
    d = []
    for k in range(n):
        x = k * step + 1
        a = sum(p * math.exp(-((x - c) / s) ** 2) for c, s, p in bumps)
        a = min(1.0, a) * (0.85 + 0.15 * rng.random()) + (0.05 + 0.04 * rng.random())
        hh = max(1.2, a * h * 0.46)
        d.append(f"M{x:.1f} {h / 2 - hh:.1f}h{bw}v{2 * hh:.1f}h-{bw}Z")
    return "".join(d)


# ---------------------------------------------------------------- TIMELINE
def timeline(b, sid, s0, d, W, ph, u, esc):
    """Timeline de montage niveau création : règle de timecode, pistes vidéo à vignettes, voix en forme d'onde, musique,
    tête de lecture. Les passages ratés (silences) sont coupés à la lame puis supprimés : les plans suivants se rapprochent
    sous nos yeux (décalage calculé), la caméra se rapproche de la coupe, le compteur de durée roule, pastille finale."""
    rng = random.Random(f"km-tl-{sid}-{b.get('title', '')}")
    dur_f, dur_b = secs(b.get("duree")), secs(b.get("brut"))
    names = [str(x) for x in (b.get("clips") or [])][:6]
    nk = len(names) if len(names) >= 2 else 5
    nr = max(1, min(3, int(b.get("coupes", 3)), nk - 1))
    if d < 2.6:
        nr = min(nr, 2 if d >= 2.3 else 1)
    f = max(0.6, min(1.0, d / 3.7))
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731
    S = f"#{sid}"
    js = []

    # --- géométrie
    m, pad = round(56 * u), round(24 * u)
    CW = W - 2 * m
    title_h = round(96 * u) if b.get("title") else 0
    top = round(ph * 0.035) + title_h
    avail = ph * 0.86 - top
    n = max(2, min(5, int(b.get("tracks", 4) or 4)))
    rows = {2: ["V1", "A1"], 3: ["V2", "V1", "A1"], 4: ["V2", "V1", "A1", "A2"], 5: ["V3", "V2", "V1", "A1", "A2"]}[n]
    base_h = {"V3": 40, "V2": 44, "V1": 100, "A1": 72, "A2": 44}
    rgap, rh_, hdrw, gap = round(5 * u), round(34 * u), round(70 * u), round(16 * u)
    lanes0 = sum(base_h[r] for r in rows) * u + rgap * (len(rows) - 1)
    fixed = 2 * pad + gap + rh_
    HV = max(round(150 * u), min(round(236 * u), avail - fixed - lanes0))
    k_l = max(0.7, min(1.18, (avail - fixed - HV) / lanes0))
    rhs = {r: round(base_h[r] * u * k_l) for r in rows}
    lanes_h = sum(rhs.values()) + rgap * (len(rows) - 1)
    CH = round(fixed + HV + lanes_h)
    top += max(0, round((avail - CH) * 0.45))  # place en trop : la carte se centre dans la zone utile
    VW = round(HV * 16 / 9)
    tx0 = pad + hdrw
    TW = CW - pad - tx0
    ry = pad + HV + gap  # haut de la règle
    ly = ry + rh_  # haut des pistes
    row_y, y = {}, 0
    for r in rows:
        row_y[r] = y
        y += rhs[r] + rgap

    # --- plans : gardés (K) et passages retirés (R), en ordre
    gaps = sorted(rng.sample(range(1, nk), nr))
    seq = []
    for i in range(nk):
        if i in gaps:
            seq.append({"k": "R", "w": rng.uniform(0.34, 0.55)})
        seq.append({"k": "K", "w": rng.uniform(0.85, 1.45), "i": i})
    if dur_b and dur_f and dur_b > dur_f:  # la part retirée suit les durées annoncées (le timecode de fin = la durée finale)
        frac = max(0.12, min(0.55, 1 - dur_f / dur_b))
        kw = sum(s["w"] for s in seq if s["k"] == "K")
        rw = sum(s["w"] for s in seq if s["k"] == "R")
        for s in seq:
            if s["k"] == "R":
                s["w"] *= kw * frac / (1 - frac) / rw
    tot = sum(s["w"] for s in seq)
    seq_w = TW * 0.985
    for s in seq:
        s["w"] = s["w"] / tot * seq_w
    x = 0.0
    for s in seq:
        s["x"] = x
        x += s["w"]
    keep_w = sum(s["w"] for s in seq if s["k"] == "K")
    rejects = [j for j, s in enumerate(seq) if s["k"] == "R"]
    scale_s = dur_b or (dur_f * seq_w / keep_w if dur_f else 60.0)
    pps = seq_w / scale_s
    # teintes des plans : rotations autour de l'accent (chaudes / froides en alternance), silhouettes sombres
    kinds = ["face", "wide", "face", "obj", "face", "wide"]
    last_k = 0
    for s in seq:  # teintes : classes km-pal<i> (rotations autour de l'accent, écrites par css())
        if s["k"] == "K":
            last_k = s["i"]
            s["kind"], s["pal"], s["sx"] = kinds[s["i"] % len(kinds)], s["i"] % len(PAL_HUES), (0.5, 0.38, 0.62, 0.5, 0.42, 0.58)[s["i"] % 6]
        else:  # le silence fait partie de la prise précédente
            s["kind"], s["pal"], s["sx"] = kinds[last_k % len(kinds)], last_k % len(PAL_HUES), 0.5

    # --- HTML : inspecteur (moniteur + durée), règle, pistes
    vlayers = []
    for j, s in enumerate(seq):
        g, body = scene(s["kind"], VW, HV, None, f"{sid}v{j}", s["sx"])
        grey = ' style="filter:grayscale(.85) brightness(.6)"' if s["k"] == "R" else ""
        vlayers.append(f'<svg class="km-vf km-vf{j} km-pal{s["pal"]}" width="{VW}" height="{HV}" viewBox="0 0 {VW} {HV}"{grey}>'
                       f'<defs>{g}</defs>{body}</svg>')
    viewer = (f'<div class="km-view" style="left:{pad}px;top:{pad}px;width:{VW}px;height:{HV}px">{"".join(vlayers)}'
              f'<div class="km-vsafe"></div><div class="km-vred"></div></div>')
    late = "" if dur_b else " km-late"  # sans durée brute : la durée n'apparaît qu'au payoff (aucun chiffre inventé avant)
    if dur_f is not None:
        a0 = mmss(dur_b) if dur_b else "00:00"
        big = roll_html(a0, "km-dur" + late)
    else:
        big = ""
    ix = pad + VW + round(22 * u)
    iw = CW - pad - ix
    proj = f'<span class="km-proj">{esc(b["projet"])}</span>' if b.get("projet") else ""
    inspector = (f'<div class="km-insp" style="left:{ix}px;top:{pad}px;width:{iw}px;height:{HV}px">'
                 f'<div class="km-tools"><i class="km-t0 on">{ICO_SEL}</i><i class="km-t1">{ICO_CUT}</i><i class="km-t2">{ICO_SNAP}</i>{proj}</div>'
                 + (f'<div class="km-dlab{late}">Durée</div>{big}' if big else "")
                 + f'<div class="km-tc">00:00:00:00</div></div>')
    # règle : graduations (secondes), étiquettes toutes les 5 / 10 / 15 s selon l'échelle
    step = next((st for st in (1, 2, 5, 10, 15, 30, 60, 120) if st * pps >= 118 * u), 300)
    minor = step / 5
    tick_d, labels = [], []
    kk = 0
    while kk * minor * pps <= TW + 1:
        xx = kk * minor * pps
        major = kk % 5 == 0
        tick_d.append(f"M{xx:.1f} {rh_ if not major else rh_ * 0.35:.1f}V{rh_}" if not major else f"M{xx:.1f} {rh_ * 0.3:.1f}V{rh_}")
        if not major:
            tick_d[-1] = f"M{xx:.1f} {rh_ * 0.68:.1f}V{rh_}"
        if major and xx < TW - 50 * u:
            labels.append(f'<b style="left:{xx + 6 * u:.1f}px">{mmss(kk * minor)}</b>')
        kk += 1
    ruler = (f'<div class="km-ruler" style="left:{tx0}px;top:{ry}px;width:{TW}px;height:{rh_}px">'
             f'<svg width="{TW}" height="{rh_}"><path d="{"".join(tick_d)}"/></svg>{"".join(labels)}</div>')
    heads = "".join(f'<div class="km-th km-th{q}" style="left:{pad}px;top:{ly + row_y[r]}px;width:{hdrw - round(8 * u)}px;height:{rhs[r]}px">'
                    f'<b>{r}</b><i>{ICO_EYE if r[0] == "V" else ICO_SPK}</i></div>' for q, r in enumerate(rows))
    bands = "".join(f'<div class="km-band{" km-bv1" if r == "V1" else ""}" style="top:{row_y[r]}px;height:{rhs[r]}px"></div>' for r in rows)
    vrows = [r for r in rows if r[0] == "V" and r != "V1"]
    segs = []
    for j, s in enumerate(seq):
        w = s["w"]
        inset = 1.5 * u
        parts = []
        hv = rhs["V1"]
        lab = (f'<span class="km-cn">{esc(names[s["i"]])}</span>' if s["k"] == "K" and names else "")
        parts.append(f'<div class="km-v1" style="top:{row_y["V1"]}px;left:{inset:.1f}px;width:{w - 2 * inset:.1f}px;height:{hv}px">'
                     f'{strip_svg(s["kind"], w - 2 * inset, hv, s["pal"], f"{sid}s{j}", s["sx"], grey=s["k"] == "R")}{lab}'
                     f'<i class="km-hatch"></i><i class="km-red"></i></div>')
        ha = rhs["A1"]
        wp = wave_path(rng, w - 2 * inset, ha, speech=s["k"] == "K")
        parts.append(f'<div class="km-a1{" km-sil" if s["k"] == "R" else ""}" style="top:{row_y["A1"]}px;left:{inset:.1f}px;width:{w - 2 * inset:.1f}px;height:{ha}px">'
                     f'<svg width="{w - 2 * inset:.1f}" height="{ha}"><path d="{wp}"/></svg><i class="km-red"></i></div>')
        if s["k"] == "K":
            for q, r in enumerate(vrows):  # titres / incrustations posés sur certains plans
                if rng.random() < (0.62 if q == 0 else 0.4) and w > 60 * u:
                    ow = w * rng.uniform(0.38, 0.7)
                    ox = rng.uniform(0.08, max(0.1, 0.92 - ow / w)) * w
                    parts.append(f'<div class="km-v2{" km-v3" if q else ""}" style="top:{row_y[r]}px;left:{ox:.1f}px;width:{ow:.1f}px;height:{rhs[r]}px">'
                                 f'<i>{ICO_T}</i><b></b></div>')
        segs.append(f'<div class="km-sg km-sg{j}{" km-rj" if s["k"] == "R" else ""}" style="left:{s["x"]:.1f}px;width:{w:.1f}px;height:{lanes_h}px">'
                    f'{"".join(parts)}</div>')
    music = ""
    if "A2" in rows:
        hm = rhs["A2"]
        mp = wave_path(random.Random(f"{sid}-mu"), seq_w, hm, speech=True, step=3.0, bw=1.6)
        ramp = (f'<svg class="km-ramp" width="{seq_w:.1f}" height="{hm}"><path d="M0 {hm * 0.32:.1f} H{keep_w - 70 * u:.1f} L{keep_w:.1f} {hm * 0.9:.1f}"/></svg>')
        music = (f'<div class="km-mu" style="top:{row_y["A2"]}px;width:{seq_w:.1f}px;height:{hm}px">'
                 f'<svg width="{seq_w:.1f}" height="{hm}"><path d="{mp}"/></svg>{ramp}</div>')
    endm = f'<div class="km-end" style="left:{keep_w:.1f}px;height:{lanes_h}px"></div>'
    vtop = row_y["V1"]
    cuts = []  # traits de coupe : 2 coups de lame sur le 1er passage, puis un trait par raccord
    for c in range(2 + nr):
        cuts.append(f'<i class="km-cut km-cut{c}" style="top:{vtop - 4 * u:.0f}px;height:{row_y["A1"] + rhs["A1"] - vtop + 8 * u:.0f}px"></i>')
    lanes = (f'<div class="km-lanes" style="left:{tx0}px;top:{ly}px;width:{TW}px;height:{lanes_h}px">{bands}{music}{"".join(segs)}{endm}'
             f'{"".join(cuts)}<i class="km-guide" style="top:{vtop}px;height:{row_y["A1"] + rhs["A1"] - vtop}px"></i></div>')
    phd = (f'<div class="km-ph" style="left:{tx0}px;top:{ry}px;height:{rh_ + lanes_h + round(6 * u)}px">'
           f'<svg class="km-phh" viewBox="0 0 20 24"><path d="M1 1 H19 V15 L10 23 L1 15 Z"/></svg><i></i></div>')
    chip = ""
    if b.get("label"):
        chip = (f'<div class="km-chip" style="top:{ly + row_y[rows[0]] - (10 if rows[0] != "V1" else -10) * u:.0f}px"><i>{ICO_CHECK}</i>'
                f'<span>{esc(b["label"])}</span></div>')
    title = ""
    if b.get("title"):
        title = f'<div class="km-title" style="top:{top - title_h}px">' + " ".join(f'<span class="km-w">{esc(w)}</span>' for w in str(b["title"]).split()) + '</div>'
    cur0 = (CW + round(90 * u), CH + round(140 * u))
    html = (f'<div class="km-stage" style="top:{top}px;left:{m}px;width:{CW}px;height:{CH}px">'
            f'<div class="km-cam"><div class="km-card km-nle" style="width:{CW}px;height:{CH}px">'
            f'{viewer}{inspector}{ruler}{heads}{lanes}{phd}<div class="km-sheen"></div></div>'
            f'<div class="km-rip" style="left:0;top:0"></div><div class="km-rip km-rip2" style="left:0;top:0"></div>'
            f'<div class="km-blade" style="left:0;top:0">{BLADE}</div>{chip}</div></div>{title}')

    # --- 1. établir : la carte se pose, inclinée, pendant que la caméra glisse déjà
    js.append(fx(f"{S} .km-card", "opacity: 0, rotationX: 16, y: 60, z: -200, scale: 0.92, transformPerspective: 1600, transformOrigin: '50% 100%'",
                 "opacity: 1, rotationX: 6, y: 0, z: 0, scale: 1, duration: 0.55, ease: 'd.out'", T(0.0)))
    js.append(fx(f"{S} .km-cam", "scale: 0.97, x: 18", "scale: 1, x: 0, duration: 1.0, ease: 'd.inOut'", T(0.0)))
    if title:
        js.append(f'  tl.fromTo("{S} .km-w", {{ yPercent: 105, clipPath: "inset(-25% -8% 105% -8%)" }}, {{ yPercent: 0, clipPath: "inset(-25% -8% -14% -8%)", '
                  f'duration: 0.6, stagger: 0.07, ease: "d.out", immediateRender: false }}, {T(0.05)});')
    js.append(fx(f"{S} .km-view", "opacity: 0, scale: 0.94", "opacity: 1, scale: 1, duration: 0.45, ease: 'd.out'", T(0.12)))
    js.append(fx(f"{S} .km-insp > *:not(.km-late)", "opacity: 0, y: 12", "opacity: 1, y: 0, duration: 0.35, stagger: 0.05, ease: 'd.out'", T(0.16)))
    if big and dur_b:
        js += roll_js(f"{S} .km-dur", re.sub(r"\d", " ", a0), a0, T(0.24), 0.55)
    # --- 2. peupler : règle, têtes de piste, clips qui s'étirent de gauche à droite, ondes qui montent
    js.append(fx(f"{S} .km-ruler svg", "clipPath: 'inset(0% 100% 0% 0%)'", "clipPath: 'inset(0% 0% 0% 0%)', duration: 0.55, ease: 'd.inOut'", T(0.16)))
    js.append(fx(f"{S} .km-ruler b", "opacity: 0, y: 6", "opacity: 1, y: 0, duration: 0.25, stagger: 0.04, ease: 'd.out'", T(0.22)))
    js.append(fx(f"{S} .km-th", "opacity: 0, x: -14", "opacity: 1, x: 0, duration: 0.3, stagger: 0.05, ease: 'd.out'", T(0.2)))
    js.append(fx(f"{S} .km-band", "opacity: 0", "opacity: 1, duration: 0.3, stagger: 0.04", T(0.2)))
    for j, s in enumerate(seq):
        tj = T(0.26 + 0.34 * s["x"] / seq_w)
        js.append(fx(f"{S} .km-sg{j} .km-v1", "scaleX: 0, opacity: 0, transformOrigin: '0% 50%'", "scaleX: 1, opacity: 1, duration: 0.34, ease: 'd.out'", tj))
        js.append(fx(f"{S} .km-sg{j} .km-a1 svg", "scaleY: 0, transformOrigin: '50% 50%'", "scaleY: 1, duration: 0.4, ease: 'd.pop'", tj + 0.05))
        js.append(fx(f"{S} .km-sg{j} .km-a1", "opacity: 0", "opacity: 1, duration: 0.2", tj))
        if s["k"] == "K" and vrows:
            js.append(f'  if (document.querySelector("{S} .km-sg{j} .km-v2")) tl.fromTo("{S} .km-sg{j} .km-v2", {{ scale: 0.6, opacity: 0 }}, '
                      f'{{ scale: 1, opacity: 1, duration: 0.36, stagger: 0.06, ease: "d.pop", immediateRender: false }}, {round(tj + 0.18, 3)});')
    if music:
        js.append(fx(f"{S} .km-mu", "clipPath: 'inset(0px 100% 0px 0px round 6px)'", "clipPath: 'inset(0px 0% 0px 0px round 6px)', duration: 0.6, ease: 'd.inOut'", T(0.34)))
    # --- 3. agir : la tête de lecture file jusqu'au premier passage raté, la lame coupe, le passage saute, les plans se rapprochent
    sidn = re.sub(r"\W", "_", sid)
    js.append(f'  function kmtc_{sidn}(t) {{ var x = gsap.getProperty(t.targets()[0], "x"), s = Math.max(0, x / {pps:.4f}), '
              f'f = Math.floor((s % 1) * 25), z = function (v) {{ return (v < 10 ? "0" : "") + v; }}; '
              f'document.querySelector("{S} .km-tc").textContent = "00:" + z(Math.floor(s / 60)) + ":" + z(Math.floor(s % 60)) + ":" + z(f); }}')
    ph_state = [0.0]

    def ph_move(x1, t0, dur_, ease="d.inOut"):
        js.append(f'  tl.fromTo("{S} .km-ph", {{ x: {ph_state[0]:.1f} }}, {{ x: {x1:.1f}, duration: {round(dur_, 3)}, ease: "{ease}", immediateRender: false, '
                  f'onUpdate: function () {{ kmtc_{sidn}(this); }} }}, {round(t0, 3)});')
        ph_state[0] = x1

    vstate = {j: (1 if j == 0 else 0) for j in range(len(seq))}

    def view(j, t):  # coupe franche du moniteur sur le plan j
        for q in range(len(seq)):
            want = 1 if q == j else 0
            if vstate[q] != want:
                js.append(fx(f"{S} .km-vf{q}", f"opacity: {vstate[q]}", f"opacity: {want}, duration: 0.001", t))
                vstate[q] = want

    js.append(fx(f"{S} .km-ph", "opacity: 0", "opacity: 1, duration: 0.2", T(0.3)))
    r0 = rejects[0]
    xr0 = seq[r0]["x"]
    t_sw, d_sw = T(0.42), 0.6 * f
    ph_move(xr0, t_sw, d_sw)
    for j, s in enumerate(seq):
        if 0 < s["x"] < xr0 + 0.5:
            tc = cross_time(0.0, xr0, s["x"], t_sw, d_sw)
            if tc is not None:
                view(j, round(tc, 3))
    view(r0, round(t_sw + d_sw - 0.01, 3))
    # la lame arrive en arc, l'outil « lame » s'allume dans l'inspecteur
    yb = ly + vtop + rhs["V1"] * 0.5
    bx0, bx1 = tx0 + xr0, tx0 + xr0 + seq[r0]["w"]
    js.append(cls_at(f"{S} .km-t0", "on", False, T(0.8)))
    js.append(cls_at(f"{S} .km-t1", "on", True, T(0.8)))
    js.append(fx(f"{S} .km-blade", f"x: {cur0[0]}, y: {cur0[1]}, opacity: 0", "opacity: 1, duration: 0.12", T(0.62)))
    js.append(tt(f"{S} .km-blade", f"x: {bx0:.0f}, duration: {round(0.36 * f, 3)}, ease: 'd.out'", T(0.62)))
    js.append(tt(f"{S} .km-blade", f"y: {yb:.0f}, duration: {round(0.36 * f, 3)}, ease: 'd.inOut'", T(0.62)))
    js.append(fx(f"{S} .km-guide", f"x: {xr0:.1f}, opacity: 0", "opacity: 1, duration: 0.12", T(0.9)))
    # caméra : rapprochement sur la coupe (le bas de la carte reste au-dessus de la couture des sous-titres)
    oy = ly + vtop + rhs["V1"] * 0.6
    room = ph * 0.86 + 24 * u - (top + CH)
    zs = round(max(1.06, min(1.18, 1 + room / max(1.0, CH - oy))), 3)
    ox = bx0 + seq[r0]["w"] / 2
    js.append(fx(f"{S} .km-cam", f"scale: 1, transformOrigin: '{ox:.0f}px {oy:.0f}px'", f"scale: {zs}, duration: {round(0.8 * f, 3)}, ease: 'd.inOut'", T(0.76)))
    for c, (bx, tcut) in enumerate(((bx0, 0.98), (bx1, 1.18))):
        tc_ = T(tcut)
        if c:
            js.append(tt(f"{S} .km-blade", f"x: {bx:.0f}, duration: {round(0.15 * f, 3)}, ease: 'd.inOut'", tc_ - 0.17 * f))
            js.append(tt(f"{S} .km-guide", f"x: {bx - tx0:.1f}, duration: {round(0.15 * f, 3)}, ease: 'd.inOut'", tc_ - 0.17 * f))
        js.append(fx(f"{S} .km-blade", "scale: 1", "scale: 0.84, duration: 0.06, yoyo: true, repeat: 1, ease: 'd.inOut'", tc_))
        rp = f"{S} .km-rip" + (".km-rip2" if c else ":not(.km-rip2)")
        js.append(fx(rp, f"x: {bx:.0f}, y: {yb:.0f}, scale: 0, opacity: 0.7", "scale: 2.2, opacity: 0, duration: 0.42, ease: 'd.out'", tc_ + 0.02))
        js.append(fx(f"{S} .km-cut{c}", f"x: {bx - tx0:.1f}, scaleY: 0, opacity: 1", "scaleY: 1, duration: 0.12, ease: 'd.out'", tc_ + 0.02))
        js.append(tt(f"{S} .km-cut{c}", "opacity: 0, duration: 0.3, ease: 'd.in'", tc_ + 0.4 * f))
    js.append(tt(f"{S} .km-guide", "opacity: 0, duration: 0.12", T(1.22)))
    # le passage coupé se soulève (rouge), tombe et disparaît ; les plans suivants glissent pour fermer le trou
    offs = {j: 0.0 for j in range(len(seq))}

    def drop(j, tf, quick):
        js.append(fx(f"{S} .km-sg{j} .km-red", "opacity: 0", "opacity: 1, duration: 0.1", tf))
        js.append(fx(f"{S} .km-sg{j}", "y: 0, scale: 1", f"y: {-round(8 * u)}, scale: 0.97, duration: {0.12 if quick else 0.16}, ease: 'd.out'", tf + 0.03))
        js.append(tt(f"{S} .km-sg{j}", f"y: {round(26 * u)}, opacity: 0, scale: 0.9, duration: {0.16 if quick else 0.2}, ease: 'd.in'", tf + (0.14 if quick else 0.18) * f))

    def close(gone, t0, dcl):  # chaque plan à droite glisse d'un seul geste jusqu'à sa nouvelle place
        moved = 0
        for j in range(len(seq)):
            if j in gone or j in removed_set:
                continue
            new = sum(seq[r]["w"] for r in list(removed_set) + gone if r < j)
            if abs(new - offs[j]) > 0.1:
                js.append(fx(f"{S} .km-sg{j}", f"x: {-offs[j]:.1f}", f"x: {-new:.1f}, duration: {dcl}, ease: 'd.inOut'", t0 + 0.012 * moved))
                offs[j] = new
                moved += 1
        removed_set.update(gone)

    removed_set = set()
    rest = [r for r in rejects if r != r0]
    drop(r0, T(1.24), False)
    dcl = round(0.38 * f, 3)
    t_close = T(1.56)
    close([r0], t_close, dcl)
    js.append(fx(f"{S} .km-cut2", f"x: {xr0:.1f}, scaleY: 0, opacity: 1", "scaleY: 1, duration: 0.12, ease: 'd.out'", t_close + dcl * 0.8))
    js.append(tt(f"{S} .km-cut2", "opacity: 0, duration: 0.35, ease: 'd.in'", t_close + dcl * 0.8 + 0.22))
    view(r0 + 1, round(t_close + dcl * 0.55, 3))  # raccord : le moniteur passe au plan suivant
    cur_dur = dur_b
    if dur_f is not None and dur_b:
        nxt = dur_f if not rest else dur_b - (dur_b - dur_f) * seq[r0]["w"] / sum(seq[r]["w"] for r in rejects)
        js += roll_js(f"{S} .km-dur", mmss(cur_dur), mmss(nxt), t_close + 0.04, 0.5)
        cur_dur = nxt
    js.append(fx(f"{S} .km-blade", "opacity: 1", "opacity: 0, duration: 0.28, ease: 'd.in'", T(1.62)))
    js.append(tt(f"{S} .km-blade", f"x: {cur0[0]}, y: {cur0[1] * 0.7:.0f}, duration: 0.45, ease: 'd.in'", T(1.62)))
    js.append(cls_at(f"{S} .km-t1", "on", False, T(1.7)))
    js.append(cls_at(f"{S} .km-t0", "on", True, T(1.7)))
    js.append(tt(f"{S} .km-cam", f"scale: 1.02, duration: {round(0.8 * f, 3)}, ease: 'd.inOut'", T(1.82)))
    tx_ = t_close + dcl
    if rest:  # passages suivants : repérés et retirés tout seuls, ensemble, pendant que la caméra recule
        for q, rj in enumerate(rest):
            drop(rj, T(1.92) + 0.08 * q, True)
        t2 = T(2.22)
        close(rest, t2, round(0.4 * f, 3))
        for q, rj in enumerate(rest):
            jx = seq[rj]["x"] - sum(seq[r]["w"] for r in rejects if r < rj)
            js.append(fx(f"{S} .km-cut{3 + q}", f"x: {jx:.1f}, scaleY: 0, opacity: 1", "scaleY: 1, duration: 0.12, ease: 'd.out'", t2 + 0.34 * f + 0.04 * q))
            js.append(tt(f"{S} .km-cut{3 + q}", "opacity: 0, duration: 0.35, ease: 'd.in'", t2 + 0.34 * f + 0.04 * q + 0.22))
        if dur_f is not None and dur_b:
            js += roll_js(f"{S} .km-dur", mmss(cur_dur), mmss(dur_f), t2 + 0.04, 0.55)
        tx_ = t2 + 0.4 * f
    music_w = seq_w
    # --- 4. payoff : la musique se cale sur la nouvelle fin, le compteur se pose, la pastille surgit, reflet
    t_pay = max(tx_ + 0.02, T(2.6 if rest else 2.0))
    if music:
        js.append(fx(f"{S} .km-mu", "clipPath: 'inset(0px 0% 0px 0px round 6px)'",
                     f"clipPath: 'inset(0px {music_w - keep_w:.1f}px 0px 0px round 6px)', duration: 0.4, ease: 'd.inOut'", t_pay - 0.2))
        js.append(fx(f"{S} .km-ramp", "opacity: 0", "opacity: 1, duration: 0.3", t_pay))
    js.append(fx(f"{S} .km-end", "opacity: 0, scaleY: 0.4", "opacity: 1, scaleY: 1, duration: 0.3, ease: 'd.out'", t_pay - 0.05))
    if dur_f is not None:
        if not dur_b:
            js.append(fx(f"{S} .km-late", "opacity: 0, y: 12", "opacity: 1, y: 0, duration: 0.3, stagger: 0.05, ease: 'd.out'", t_pay - 0.25))
            js += roll_js(f"{S} .km-dur", re.sub(r"\d", " ", mmss(dur_f)), mmss(dur_f), t_pay - 0.18, 0.6)
        js.append(cls_at(f"{S} .km-dur", "fin", True, t_pay + 0.15))
        js.append(fx(f"{S} .km-dur", "scale: 1", "scale: 1.08, duration: 0.14, yoyo: true, repeat: 1, ease: 'd.inOut'", t_pay + 0.15))
    if chip:
        js.append(fx(f"{S} .km-chip", "opacity: 0, y: 24, scale: 0.8, z: 0", "opacity: 1, y: 0, scale: 1, z: 60, duration: 0.45, ease: 'd.pop'", t_pay + 0.1))
    js.append(fx(f"{S} .km-sheen", "xPercent: -140", "xPercent: 140, duration: 0.8, ease: 'd.inOut'", t_pay + 0.12))
    # --- 5. respirer : l'inclinaison retombe, la tête de lecture rejoue le montage fini, dérive lente
    js.append(tt(f"{S} .km-card", "rotationX: 0, duration: 0.8, ease: 'd.pop'", t_pay + 0.2))
    tp0 = t_pay + 0.25
    tp1 = s0 + d - 0.12
    if tp1 - tp0 > 0.4:
        x_start = ph_state[0]
        ph_move(keep_w, tp0, tp1 - tp0, "none")
        bounds = []
        for j, s in enumerate(seq):
            if s["k"] == "K":
                fxp = s["x"] - offs[j]
                if fxp > x_start + 1:
                    bounds.append((fxp, j))
        for fxp, j in bounds:
            view(j, round(tp0 + (fxp - x_start) / (keep_w - x_start) * (tp1 - tp0), 3))
    if d > 3.7 * f + 0.3:
        js.append(fx(f"{S} .km-stage", "y: 0", f"y: {-round(10 * u)}, duration: {round(d - 3.4 * f, 2)}, ease: 'none'", T(3.4)))
    return html, js


# ---------------------------------------------------------------- KANBAN
def _card(c):
    if isinstance(c, dict):
        return {"text": str(c.get("text", "")), "tag": str(c.get("tag", "") or ""), "sub": str(c.get("sub", "") or "")}
    return {"text": str(c), "tag": "", "sub": ""}


def kanban(b, sid, s0, d, W, ph, u, esc):
    """Tableau de tâches niveau création : 3 colonnes denses, le curseur attrape une carte, la soulève (ombre, rotation),
    la porte en arc vers la colonne suivante ; les cartes des deux colonnes se décalent (FLIP calculé ici), les compteurs
    roulent, la carte se pose en ressort et s'allume."""
    rng = random.Random(f"km-kb-{sid}-{b.get('title', '')}")
    cols_in = [c for c in (b.get("columns") or []) if isinstance(c, dict)][:4]
    if len(cols_in) < 2:
        cols_in = [{"title": "À faire", "cards": []}, {"title": "En cours", "cards": []}, {"title": "Terminé", "cards": []}]
    nc = len(cols_in)
    moves = b.get("moves") or [mv for mv in (b.get("move"), b.get("then")) if isinstance(mv, dict)]
    moves = [mv for mv in moves if isinstance(mv, dict)][:2] or [{"from": 0, "card": 0, "to": 1, "index": 0}]
    if d < 4.2:
        moves = moves[:1]
    S = f"#{sid}"
    js = []

    # --- géométrie
    m, pad = round(56 * u), round(26 * u)
    CW = W - 2 * m
    title_h = round(96 * u) if b.get("title") else 0
    top = round(ph * 0.035) + title_h
    CH = round(min(ph * 0.86 - top, 760 * u))
    top += max(0, round((ph * 0.86 - top - CH) * 0.45))
    head_h = round(70 * u)
    cg = round(16 * u)
    colw = (CW - 2 * pad - cg * (nc - 1)) / nc
    col_y = pad + head_h
    col_h = CH - col_y - pad
    ch_h = round(56 * u)  # en-tête de colonne
    cpad = round(12 * u)
    gapc = round(12 * u)
    inner = colw - 2 * cpad
    cpl = max(8, int((inner - 2 * 16 * u) / (26 * u * 0.5)))  # caractères par ligne (estimation, hauteur fixée + coupe à 2 lignes)

    def card_h(c):
        lines = 1 if len(c["text"]) <= cpl else 2
        return round((15 + (32 if c["tag"] else 0) + 32 * lines + 34 + 14) * u)

    # colonnes et cartes (ids stables) ; capacité : tout doit tenir même après les arrivées
    cols, cards, cid = [], {}, 0
    for c in cols_in:
        lst = []
        for x in (c.get("cards") or [])[:8]:
            cc = _card(x)
            if not cc["text"]:
                continue
            cc["id"], cc["h"] = cid, card_h(cc)
            cards[cid] = cc
            lst.append(cid)
            cid += 1
        cols.append(lst)
    counts = []
    for ci, c in enumerate(cols_in):
        try:
            counts.append(int(c.get("count")))
        except (TypeError, ValueError):
            counts.append(len(cols[ci]))

    def col_x(ci):
        return pad + ci * (colw + cg)

    def slots(lst):
        y, out = col_y + ch_h, {}
        for i in lst:
            out[i] = y
            y += cards[i]["h"] + gapc
        return out, y

    # résolution des déplacements (rang ou texte) sur l'état simulé
    plan, state = [], [list(x) for x in cols]
    for mv in moves:
        fr = max(0, min(nc - 1, int(mv.get("from", 0))))
        to = max(0, min(nc - 1, int(mv.get("to", min(nc - 1, fr + 1)))))
        if to == fr or not state[fr]:
            continue
        key = mv.get("card", 0)
        if isinstance(key, str) and not key.isdigit():
            pick = next((i for i in state[fr] if cards[i]["text"] == key), state[fr][0])
        else:
            pick = state[fr][max(0, min(len(state[fr]) - 1, int(key)))]
        idx = max(0, min(len(state[to]), int(mv.get("index", 0))))
        before = [list(x) for x in state]
        state[fr].remove(pick)
        state[to].insert(idx, pick)
        plan.append({"card": pick, "fr": fr, "to": to, "idx": idx, "before": before, "after": [list(x) for x in state]})
    # capacité : dans chaque état (départ, après chaque déplacement), la pile de chaque colonne doit tenir au-dessus du fondu
    room = col_h - ch_h - round(70 * u)
    moving = {mv["card"] for mv in plan}
    states = [cols] + [mv["before"] for mv in plan] + [mv["after"] for mv in plan]
    for ci in range(nc):
        while max(sum(cards[i]["h"] + gapc for i in st[ci]) for st in states) > room:
            drop_ = next((i for i in reversed(cols[ci]) if i not in moving), None)
            if drop_ is None:
                break
            for st in states:
                for lst in st:
                    if drop_ in lst:
                        lst.remove(drop_)
    nm = len(plan)
    f = max(0.45, min(1.0, d / (3.5 + 1.45 * max(0, nm - 1))))  # temps fort court (cartes : 1,5 s) : tout se joue, plus vite
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731

    # --- HTML
    colh = []
    for ci, c in enumerate(cols_in):
        cx = col_x(ci)
        _, yend = slots(cols[ci])
        fills = []
        fy = yend - col_y
        for q in range(4):  # densité : cartes neutres sous les vraies, fondues vers le bas
            fh = round((rng.choice((92, 108, 124))) * u)
            bars = "".join(f'<b style="width:{rng.randint(42, 88)}%"></b>' for _ in range(rng.choice((1, 2))))
            fills.append(f'<div class="km-fc" style="top:{fy:.0f}px;height:{fh}px"><i></i>{bars}<u></u></div>')
            fy += fh + gapc
        digits = len(str(max(counts[ci] + nm, 9)))
        cnt = roll_html(" " * digits, f"km-cnt km-cnt{ci}")
        colh.append(f'<div class="km-col km-col{ci}" style="left:{cx:.1f}px;top:{col_y}px;width:{colw:.1f}px;height:{col_h}px">'
                    f'<div class="km-chd"><i></i><span>{esc(str(c.get("title", "")))}</span>{cnt}<u>+</u></div>'
                    f'<div class="km-fl km-fl{ci}">{"".join(fills)}</div><div class="km-slot km-slot{ci}"></div></div>')
    tagc = {}
    for i in cards:
        t_ = cards[i]["tag"]
        if t_ and t_ not in tagc:
            tagc[t_] = len(tagc) % len(TAG_HUES)
    kc = []
    pos0 = {}
    for ci, lst in enumerate(cols):
        sl, _ = slots(lst)
        for i in lst:
            c = cards[i]
            pos0[i] = (col_x(ci) + cpad, sl[i])
            tg = ""
            if c["tag"]:
                tg = f'<span class="km-tag km-hue{tagc[c["tag"]]}">{esc(c["tag"])}</span>'
            av = f'<i class="km-av km-hue{rng.randrange(len(TAG_HUES))}"></i>'
            sub = f'<span class="km-sub">{esc(c["sub"])}</span>' if c["sub"] else f'<b style="width:{rng.randint(28, 46)}%"></b>'
            kc.append(f'<div class="km-kc km-kc{i}" style="left:{pos0[i][0]:.1f}px;top:{pos0[i][1]:.1f}px;width:{inner:.1f}px;height:{c["h"]}px">'
                      f'<i class="km-bar"></i>{tg}<p>{esc(c["text"])}</p><div class="km-ft">{av}{sub}<em class="km-ok">{ICO_CHECK}</em></div></div>')
    avs = "".join(f'<i class="km-hue{k}"></i>' for k in (1, 0, 2))
    head = (f'<div class="km-bh"><span class="km-bn">{esc(str(b.get("board", "")))}</span>'
            f'<span class="km-views"><i class="on"></i><i></i><i></i></span><span class="km-avs">{avs}</span><span class="km-add">+</span></div>')
    title = ""
    if b.get("title"):
        title = f'<div class="km-title" style="top:{top - title_h}px">' + " ".join(f'<span class="km-w">{esc(w)}</span>' for w in str(b["title"]).split()) + '</div>'
    lab = f'<div class="km-klab">{esc(b["label"])}</div>' if b.get("label") else ""
    html = (f'<div class="km-stage" style="top:{top}px;left:{m}px;width:{CW}px;height:{CH}px">'
            f'<div class="km-cam"><div class="km-card km-board" style="width:{CW}px;height:{CH}px">{head}{"".join(colh)}'
            f'<div class="km-ghost" style="width:{inner:.1f}px"></div>{"".join(kc)}{lab}<div class="km-sheen"></div>'
            f'<div class="km-fade"></div></div>'
            f'<div class="km-rip" style="left:0;top:0"></div><div class="km-arrow" style="left:0;top:0">{ARROW}</div></div></div>{title}')

    # --- 1. établir
    js.append(fx(f"{S} .km-card", "opacity: 0, rotationX: 16, y: 60, z: -200, scale: 0.92, transformPerspective: 1600, transformOrigin: '50% 100%'",
                 "opacity: 1, rotationX: 6, y: 0, z: 0, scale: 1, duration: 0.55, ease: 'd.out'", T(0.0)))
    js.append(fx(f"{S} .km-cam", "scale: 0.97, x: -18", "scale: 1, x: 0, duration: 1.0, ease: 'd.inOut'", T(0.0)))
    if title:
        js.append(f'  tl.fromTo("{S} .km-w", {{ yPercent: 105, clipPath: "inset(-25% -8% 105% -8%)" }}, {{ yPercent: 0, clipPath: "inset(-25% -8% -14% -8%)", '
                  f'duration: 0.6, stagger: 0.07, ease: "d.out", immediateRender: false }}, {T(0.05)});')
    js.append(fx(f"{S} .km-bh > *", "opacity: 0, y: 10", "opacity: 1, y: 0, duration: 0.32, stagger: 0.05, ease: 'd.out'", T(0.14)))
    # --- 2. peupler : colonnes qui montent en cascade, cartes qui tombent en place, compteurs qui roulent depuis zéro
    for ci in range(nc):
        js.append(fx(f"{S} .km-col{ci}", "opacity: 0, y: 26", "opacity: 1, y: 0, duration: 0.42, ease: 'd.out'", T(0.16 + 0.07 * ci)))
        js.append(fx(f"{S} .km-fl{ci} .km-fc", "opacity: 0, y: 14", "opacity: 1, y: 0, duration: 0.3, stagger: 0.05, ease: 'd.out'", T(0.4 + 0.07 * ci)))
        dg = len(str(max(counts[ci] + nm, 9)))
        js += roll_js(f"{S} .km-cnt{ci}", " " * dg, str(counts[ci]).rjust(dg), T(0.36 + 0.07 * ci), 0.55)
        for q, i in enumerate(cols[ci]):
            js.append(fx(f"{S} .km-kc{i}", "opacity: 0, y: 18, scale: 0.97", "opacity: 1, y: 0, scale: 1, duration: 0.36, ease: 'd.out'",
                         T(0.26 + 0.07 * ci + 0.06 * q)))
    # --- 3. agir : chaque déplacement
    off = {i: (0.0, 0.0) for i in cards}  # translation courante de chaque carte (depuis sa place de départ)
    fl_off = [0.0] * nc
    cnt = list(counts)
    cur = (CW + round(80 * u), CH + round(120 * u))  # curseur hors champ
    js.append(fx(f"{S} .km-arrow", f"x: {cur[0]}, y: {cur[1]}, opacity: 0", "opacity: 1, duration: 0.12", T(0.72)))
    t = T(0.72)
    SH0 = "0px 1px 2px rgba(0,0,0,0.06), 0px 2px 6px rgba(0,0,0,0.05)"
    SH1 = f"0px {round(30 * u)}px {round(50 * u)}px rgba(0,0,0,0.22), 0px {round(10 * u)}px {round(18 * u)}px rgba(0,0,0,0.12)"
    SHH = f"0px {round(8 * u)}px {round(18 * u)}px rgba(0,0,0,0.12), 0px 2px 6px rgba(0,0,0,0.06)"
    zs_all = []
    last_drop, last_card, last_to = t, None, 0
    for k, mv in enumerate(plan):
        sp = 1.0 if k == 0 else 0.78  # le 2e déplacement va plus vite
        i, fr, to = mv["card"], mv["fr"], mv["to"]
        c = cards[i]
        slb, _ = slots(mv["before"][fr])
        sla_to, _ = slots(mv["after"][to])
        # place actuelle (absolue) de la carte et sa cible
        cx0, cy0 = col_x(fr) + cpad, slb[i]
        cx1, cy1 = col_x(to) + cpad, sla_to[i]
        gx, gy = inner * 0.6, c["h"] * 0.42  # point de prise dans la carte
        # arrivée du curseur en arc
        d_arr = 0.45 * f * sp
        js.append(tt(f"{S} .km-arrow", f"x: {cx0 + gx:.0f}, duration: {round(d_arr, 3)}, ease: 'd.out'", t))
        js.append(tt(f"{S} .km-arrow", f"y: {cy0 + gy:.0f}, duration: {round(d_arr, 3)}, ease: 'd.inOut'", t))
        ox, oy = off[i]
        th = t + d_arr - 0.08 * f
        js.append(fx(f"{S} .km-kc{i}", f"y: {oy:.1f}, boxShadow: '{SH0}'", f"y: {oy - 3 * u:.1f}, boxShadow: '{SHH}', duration: 0.15, ease: 'd.out'", th))
        tp = t + d_arr + 0.1 * f * sp  # prise
        js.append(fx(f"{S} .km-arrow", "scale: 1", "scale: 0.86, duration: 0.08, ease: 'd.out'", tp))
        sgn = 1 if cx1 >= cx0 else -1
        js.append(fx(f"{S} .km-kc{i}", f"scale: 1, rotation: 0, boxShadow: '{SHH}', zIndex: 2",
                     f"scale: 1.05, rotation: {3 * sgn}, boxShadow: '{SH1}', zIndex: 30, duration: 0.24, ease: 'd.out'", tp))
        js.append(tt(f"{S} .km-kc{i}", f"y: {oy - 12 * u:.1f}, duration: 0.24, ease: 'd.out'", tp))
        js.append(tt(f"{S} .km-arrow", f"y: {cy0 + gy - 12 * u:.0f}, duration: 0.24, ease: 'd.out'", tp))
        # colonne de départ : les cartes du dessous remontent (FLIP)
        sla_fr, _ = slots(mv["after"][fr])
        q = 0
        for j in mv["after"][fr]:
            dy = sla_fr[j] - slb[j]
            if abs(dy) > 0.5:
                pos_y = sla_fr[j] - pos0[j][1]
                js.append(fx(f"{S} .km-kc{j}", f"y: {off[j][1]:.1f}", f"y: {pos_y:.1f}, duration: 0.4, ease: 'd.inOut'", tp + 0.1 * f + 0.03 * q))
                off[j] = (off[j][0], pos_y)
                q += 1
        dfl = -(c["h"] + gapc)
        js.append(fx(f"{S} .km-fl{fr}", f"y: {fl_off[fr]:.1f}", f"y: {fl_off[fr] + dfl:.1f}, duration: 0.4, ease: 'd.inOut'", tp + 0.1 * f + 0.03 * q))
        fl_off[fr] += dfl
        # transport en arc : x en douceur, y monte puis descend ; rotation selon la vitesse ; le curseur suit
        td = tp + 0.18 * f
        D = round(0.82 * f * sp, 3)
        ax0, ay0 = cx0 - pos0[i][0], cy0 - pos0[i][1] - 12 * u
        ax1, ay1 = cx1 - pos0[i][0], cy1 - pos0[i][1]
        peak = min(ay0, ay1) - 70 * u
        js.append(fx(f"{S} .km-kc{i}", f"x: {ax0:.1f}", f"x: {ax1:.1f}, duration: {D}, ease: 'd.inOut'", td))
        js.append(fx(f"{S} .km-kc{i}", f"y: {ay0:.1f}", f"y: {peak:.1f}, duration: {round(D * 0.42, 3)}, ease: 'power2.out'", td))
        js.append(fx(f"{S} .km-kc{i}", f"y: {peak:.1f}", f"y: {ay1:.1f}, duration: {round(D * 0.58, 3)}, ease: 'd.inOut'", td + D * 0.42))
        js.append(fx(f"{S} .km-kc{i}", f"rotation: {3 * sgn}", f"rotation: {6 * sgn}, duration: {round(D * 0.4, 3)}, ease: 'd.out'", td))
        js.append(fx(f"{S} .km-kc{i}", f"rotation: {6 * sgn}", f"rotation: {1.5 * sgn}, duration: {round(D * 0.6, 3)}, ease: 'd.inOut'", td + D * 0.4))
        hx0, hy0 = cx0 + gx, cy0 + gy - 12 * u
        hx1, hy1 = cx1 + gx, cy1 + gy
        hpk = peak + pos0[i][1] + gy
        js.append(fx(f"{S} .km-arrow", f"x: {hx0:.1f}", f"x: {hx1:.1f}, duration: {D}, ease: 'd.inOut'", td))
        js.append(fx(f"{S} .km-arrow", f"y: {hy0:.1f}", f"y: {hpk:.1f}, duration: {round(D * 0.42, 3)}, ease: 'power2.out'", td))
        js.append(fx(f"{S} .km-arrow", f"y: {hpk:.1f}", f"y: {hy1:.1f}, duration: {round(D * 0.58, 3)}, ease: 'd.inOut'", td + D * 0.42))
        # colonne d'arrivée : la place s'ouvre (FLIP), un fantôme pointillé marque l'emplacement
        to_slots_before, _ = slots(mv["before"][to])
        q = 0
        topen = td + D * 0.38
        for j in mv["after"][to]:
            if j == i:
                continue
            pos_y = sla_to[j] - pos0[j][1]
            if abs(pos_y - off[j][1]) > 0.5:
                js.append(fx(f"{S} .km-kc{j}", f"y: {off[j][1]:.1f}", f"y: {pos_y:.1f}, duration: 0.4, ease: 'd.inOut'", topen + 0.03 * q))
                off[j] = (off[j][0], pos_y)
                q += 1
        dfl = c["h"] + gapc
        js.append(fx(f"{S} .km-fl{to}", f"y: {fl_off[to]:.1f}", f"y: {fl_off[to] + dfl:.1f}, duration: 0.4, ease: 'd.inOut'", topen + 0.03 * q))
        fl_off[to] += dfl
        js.append(fx(f"{S} .km-ghost", f"x: {cx1:.1f}, y: {cy1:.1f}, height: {c['h']}, opacity: 0, scale: 0.94",
                     "opacity: 1, scale: 1, duration: 0.25, ease: 'd.out'", topen + 0.08))
        # dépose : la carte se pose en ressort, le curseur relâche, onde, compteurs
        tdp = td + D
        js.append(fx(f"{S} .km-kc{i}", f"scale: 1.05, rotation: {1.5 * sgn}, boxShadow: '{SH1}'",
                     f"scale: 1, rotation: 0, boxShadow: '{SH0}', duration: 0.45, ease: 'd.pop'", tdp))
        js.append(fx(f"{S} .km-kc{i}", "zIndex: 30", "zIndex: 3, duration: 0.01", tdp + 0.45))
        off[i] = (ax1, ay1)
        js.append(fx(f"{S} .km-arrow", "scale: 0.86", "scale: 1, duration: 0.12, ease: 'd.out'", tdp))
        js.append(fx(f"{S} .km-rip", f"x: {hx1:.0f}, y: {hy1:.0f}, scale: 0, opacity: 0.55", "scale: 2.6, opacity: 0, duration: 0.5, ease: 'd.out'", tdp + 0.02))
        js.append(fx(f"{S} .km-ghost", "opacity: 1", "opacity: 0, duration: 0.15", tdp))
        for ci_, dn in ((fr, -1), (to, 1)):
            dg = len(str(max(counts[ci_] + nm, 9)))
            a, b_ = str(cnt[ci_]).rjust(dg), str(max(0, cnt[ci_] + dn)).rjust(dg)
            js += roll_js(f"{S} .km-cnt{ci_}", a, b_, tdp + 0.04, 0.5)
            cnt[ci_] = max(0, cnt[ci_] + dn)
        js.append(fx(f"{S} .km-col{to} .km-chd i", "scale: 1", "scale: 1.6, duration: 0.14, yoyo: true, repeat: 1, ease: 'd.inOut'", tdp + 0.05))
        zs_all.append(((cx0 + cx1) / 2 + inner / 2, (cy0 + cy1) / 2 + c["h"] / 2, tp, tdp))
        last_drop, last_card, last_to = tdp, i, to
        cur = (hx1, hy1)
        t = tdp + 0.22 * f
    # caméra : rapprochement pendant le transport (le bas reste au-dessus de la couture)
    if zs_all:
        oxm = sum(z[0] for z in zs_all) / len(zs_all)
        oym = sum(z[1] for z in zs_all) / len(zs_all)
        room = ph * 0.86 + 20 * u - (top + CH)
        zs = round(max(1.04, min(1.08, 1 + room / max(1.0, CH - oym))), 3)
        js.append(fx(f"{S} .km-cam", f"scale: 1, transformOrigin: '{oxm:.0f}px {oym:.0f}px'", f"scale: {zs}, duration: 0.9, ease: 'd.inOut'", zs_all[0][2]))
        js.append(tt(f"{S} .km-arrow", f"x: {CW + round(80 * u)}, y: {cur[1] * 0.7:.0f}, opacity: 0, duration: 0.5, ease: 'd.in'", last_drop + 0.3))
        # --- 4. payoff : la carte déplacée s'allume (liseré d'accent, coche ou pastille), reflet sur le tableau
        tpay = last_drop + 0.12
        js.append(fx(f"{S} .km-kc{last_card} .km-bar", "scaleY: 0", "scaleY: 1, duration: 0.4, ease: 'd.pop'", tpay))
        if last_to == nc - 1 or b.get("label"):
            js.append(fx(f"{S} .km-kc{last_card} .km-ok", "scale: 0, opacity: 0", "scale: 1, opacity: 1, duration: 0.4, ease: 'd.pop'", tpay + 0.08))
        if lab:
            lx = col_x(last_to) + cpad + inner - 54 * u
            ly_ = cy1 - 20 * u
            js.append(fx(f"{S} .km-klab", f"x: {lx:.0f}, y: {ly_:.0f}, xPercent: -100, rotation: -4, opacity: 0, scale: 0.7",
                         "opacity: 1, scale: 1, duration: 0.45, ease: 'd.pop'", tpay + 0.12))
        js.append(fx(f"{S} .km-sheen", "xPercent: -140", "xPercent: 140, duration: 0.8, ease: 'd.inOut'", tpay + 0.1))
        js.append(tt(f"{S} .km-cam", "scale: 1.02, duration: 0.8, ease: 'd.inOut'", tpay + 0.3))
        js.append(tt(f"{S} .km-card", "rotationX: 0, duration: 0.8, ease: 'd.pop'", tpay + 0.3))
        t_end = tpay + 0.9
    else:
        t_end = T(1.4)
    # --- 5. respirer
    if s0 + d - t_end > 0.4:
        js.append(fx(f"{S} .km-stage", "y: 0", f"y: {-round(10 * u)}, duration: {round(s0 + d - t_end, 2)}, ease: 'none'", t_end))
    return html, js


# ---------------------------------------------------------------- styles
def css(W, ph, acc, on_acc):
    u = W / 1080
    e3 = (f"0 0 0 1px rgba(0,0,0,.06), 0 {round(2*u)}px {round(4*u)}px rgba(0,0,0,.08), 0 {round(18*u)}px {round(40*u)}px rgba(0,0,0,.22), "
          f"0 {round(50*u)}px {round(90*u)}px rgba(0,0,0,.18)")
    mono = "'IBM Plex Mono', ui-monospace, monospace"
    h, l, s = _hls(acc)
    acc_t = acc if l > 0.35 else _hex(h, 0.6, s)  # accent lisible sur le fond graphite
    aud = tint(acc, 0.36, 0.56, 0.62)
    mus = tint(acc, 0.6, 0.66, 0.55)
    pals = "".join(f"\n  .km-pal{i} {{ --c1: {tint(acc, dh, 0.78, 0.55)}; --c2: {tint(acc, dh + 0.04, 0.5, 0.5)}; --c3: {tint(acc, dh - 0.05, 0.32, 0.35)}; "
                   f"--c4: {tint(acc, dh + 0.5, 0.16, 0.25)}; }}" for i, dh in enumerate(PAL_HUES))
    hues = "".join(f"\n  .km-hue{i} {{ --tb: {tint(acc, dh, 0.9, 0.7)}; --tf: {tint(acc, dh, 0.28, 0.6)}; --a1: {tint(acc, dh, 0.7, 0.6)}; "
                   f"--a2: {tint(acc, dh + 0.12, 0.42, 0.5)}; }}" for i, dh in enumerate(TAG_HUES))
    dots = (f"\n  .km-col0 .km-chd > i {{ background: #b4b4bb; }} .km-col1 .km-chd > i {{ background: {acc}; }}"
            f" .km-col2 .km-chd > i {{ background: {tint(acc, 0.36, 0.45, 0.6)}; }} .km-col3 .km-chd > i {{ background: {tint(acc, 0.6, 0.55, 0.6)}; }}")
    return pals + hues + dots + f"""
  .km-title {{ position: absolute; left: {round(56*u)}px; right: {round(56*u)}px; top: {round(ph*0.035)}px; font-size: {round(64*u)}px; font-weight: 800;
              letter-spacing: -.03em; line-height: 1; color: #fff; text-shadow: 0 2px 14px rgba(0,0,0,.35); z-index: 8; pointer-events: none; }}
  .km-title .km-w {{ display: inline-block; margin-right: .22em; }}
  .km-stage {{ position: absolute; perspective: {round(1600*u)}px; }}
  .km-cam {{ position: absolute; inset: 0; transform-style: preserve-3d; }}
  .km-card {{ position: absolute; left: 0; top: 0; border-radius: {round(30*u)}px; overflow: hidden; font-family: inherit; }}
  .km-card::before {{ content: ""; position: absolute; inset: 0; border-radius: inherit; pointer-events: none; z-index: 40; }}
  .km-sheen {{ position: absolute; top: -10%; bottom: -10%; left: 0; width: 45%; pointer-events: none; transform: translateX(-140%) skewX(-18deg); z-index: 41;
              background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,.5) 50%, rgba(255,255,255,0) 100%); mix-blend-mode: soft-light; }}
  .km-rip {{ position: absolute; width: {round(70*u)}px; height: {round(70*u)}px; margin: {-round(35*u)}px 0 0 {-round(35*u)}px; border-radius: 50%;
            border: {max(2, round(3*u))}px solid {acc}; opacity: 0; z-index: 44; pointer-events: none; }}
  .km-rd {{ display: inline-block; height: 1em; width: .62em; overflow: hidden;
           -webkit-mask-image: linear-gradient(180deg, transparent 0%, #000 18%, #000 82%, transparent 100%);
           mask-image: linear-gradient(180deg, transparent 0%, #000 18%, #000 82%, transparent 100%); }}
  .km-rc {{ display: block; }}
  .km-rc i {{ display: block; height: 1em; font-style: normal; text-align: center; }}
  .km-rs {{ display: inline-block; }}
  /* ---- timeline : logiciel de montage, graphite */
  .km-nle {{ background: linear-gradient(180deg, #26272c 0%, #1c1d21 100%); color: #e9e9ec;
            box-shadow: 0 0 0 1px rgba(255,255,255,.10), {e3}; }}
  .km-nle::before {{ box-shadow: inset 0 1px 0 rgba(255,255,255,.14); }}
  .km-view {{ position: absolute; border-radius: {round(14*u)}px; overflow: hidden; background: #000;
             box-shadow: 0 0 0 1px rgba(255,255,255,.10), 0 {round(10*u)}px {round(24*u)}px rgba(0,0,0,.45); }}
  .km-vf {{ position: absolute; left: 0; top: 0; opacity: 0; }}
  .km-vf0 {{ opacity: 1; }}
  .km-vsafe {{ position: absolute; inset: 8%; border: 1px dashed rgba(255,255,255,.22); border-radius: 4px; }}
  .km-vred {{ position: absolute; inset: 0; opacity: 0; }}
  .km-insp {{ position: absolute; display: flex; flex-direction: column; justify-content: space-between; }}
  .km-tools {{ display: flex; align-items: center; gap: {round(8*u)}px; }}
  .km-tools i {{ width: {round(58*u)}px; height: {round(48*u)}px; border-radius: {round(10*u)}px; display: flex; align-items: center; justify-content: center;
                background: rgba(255,255,255,.06); color: #a2a2ab; box-shadow: inset 0 0 0 1px rgba(255,255,255,.07); }}
  .km-tools i svg {{ width: 56%; height: 56%; }}
  .km-tools i.on {{ background: {acc}; color: {on_acc}; box-shadow: 0 {round(4*u)}px {round(14*u)}px {_rgba(acc, .35)}; }}
  .km-proj {{ margin-left: auto; font: 500 {round(19*u)}px {mono}; color: #8b8b94; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
             max-width: 48%; }}
  .km-dlab {{ font-size: {round(19*u)}px; font-weight: 650; text-transform: uppercase; letter-spacing: .14em; color: #8b8b94; margin-top: {round(8*u)}px; }}
  .km-dur {{ display: inline-flex; align-self: flex-start; font-size: {round(92*u)}px; font-weight: 800; letter-spacing: -.03em; line-height: 1; color: #f4f4f6;
            font-variant-numeric: tabular-nums; transform-origin: 0 60%; }}
  .km-dur.fin {{ color: {acc_t}; }}
  .km-late {{ opacity: 0; }}
  .km-dur .km-rs {{ padding: 0 .02em; transform: translateY(-.04em); }}
  .km-tc {{ font: 500 {round(24*u)}px {mono}; color: {acc_t}; letter-spacing: .04em; padding: {round(8*u)}px {round(14*u)}px; border-radius: {round(10*u)}px;
           background: rgba(0,0,0,.28); align-self: flex-start; box-shadow: inset 0 0 0 1px rgba(255,255,255,.06); }}
  .km-ruler {{ position: absolute; }}
  .km-ruler svg {{ position: absolute; left: 0; top: 0; overflow: visible; }}
  .km-ruler path {{ stroke: rgba(255,255,255,.28); stroke-width: 1; fill: none; }}
  .km-ruler b {{ position: absolute; top: {-round(2*u)}px; font: 500 {round(18*u)}px {mono}; color: #8b8b94; line-height: 1.1; }}
  .km-th {{ position: absolute; display: flex; align-items: center; gap: {round(6*u)}px; padding-left: {round(10*u)}px; box-sizing: border-box;
           border-radius: {round(8*u)}px; background: rgba(255,255,255,.05); }}
  .km-th b {{ font: 600 {round(18*u)}px {mono}; color: #c9c9d0; }}
  .km-th i {{ width: {round(18*u)}px; height: {round(18*u)}px; color: #6f6f78; display: flex; }}
  .km-th i svg {{ width: 100%; height: 100%; }}
  .km-lanes {{ position: absolute; overflow: hidden; border-radius: {round(8*u)}px; }}
  .km-band {{ position: absolute; left: 0; right: 0; background: rgba(255,255,255,.035); border-radius: {round(6*u)}px; }}
  .km-band.km-bv1 {{ background: rgba(255,255,255,.05); }}
  .km-sg {{ position: absolute; top: 0; }}
  .km-v1 {{ position: absolute; border-radius: {round(7*u)}px; overflow: hidden; box-shadow: inset 0 0 0 {max(1, round(2*u))}px rgba(255,255,255,.18), 0 {round(3*u)}px {round(8*u)}px rgba(0,0,0,.35); }}
  .km-v1 .km-strip {{ position: absolute; left: 0; top: 0; }}
  .km-cn {{ position: absolute; left: {round(8*u)}px; top: {round(7*u)}px; padding: {round(3*u)}px {round(9*u)}px; border-radius: {round(6*u)}px;
           background: rgba(10,10,12,.62); color: #fff; font-size: {round(18*u)}px; font-weight: 650; white-space: nowrap; max-width: calc(100% - {round(16*u)}px);
           overflow: hidden; text-overflow: ellipsis; }}
  .km-hatch {{ position: absolute; inset: 0; opacity: 0; }}
  .km-rj .km-hatch {{ opacity: 1; background: repeating-linear-gradient(135deg, rgba(255,255,255,.10) 0 {round(5*u)}px, transparent {round(5*u)}px {round(11*u)}px); }}
  .km-red {{ position: absolute; inset: 0; opacity: 0; border-radius: inherit; background: rgba(255,72,72,.38); box-shadow: inset 0 0 0 {max(2, round(3*u))}px #ff5252; }}
  .km-a1 {{ position: absolute; border-radius: {round(7*u)}px; overflow: hidden; background: {_rgba(aud, .16)}; box-shadow: inset 0 0 0 1px {_rgba(aud, .35)}; }}
  .km-a1 svg {{ position: absolute; left: 0; top: 0; }}
  .km-a1 path {{ fill: {aud}; }}
  .km-a1.km-sil {{ background: rgba(255,255,255,.05); box-shadow: inset 0 0 0 1px rgba(255,255,255,.12); }}
  .km-a1.km-sil path {{ fill: rgba(255,255,255,.4); }}
  .km-v2 {{ position: absolute; border-radius: {round(6*u)}px; background: linear-gradient(180deg, {acc} 0%, {_hex(h, max(0, l - 0.12), s)} 100%);
           display: flex; align-items: center; gap: {round(6*u)}px; padding: 0 {round(8*u)}px; box-sizing: border-box; color: {on_acc};
           box-shadow: inset 0 1px 0 rgba(255,255,255,.35), 0 {round(3*u)}px {round(8*u)}px rgba(0,0,0,.3); }}
  .km-v2 i {{ flex: none; width: {round(18*u)}px; height: {round(18*u)}px; display: flex; }}
  .km-v2 i svg {{ width: 100%; height: 100%; }}
  .km-v2 b {{ flex: 1; height: {round(5*u)}px; border-radius: 3px; background: currentColor; opacity: .35; max-width: {round(90*u)}px; }}
  .km-v3 {{ background: linear-gradient(180deg, {mus} 0%, {_hex(_hls(mus)[0], 0.45, 0.45)} 100%); color: #101014; }}
  .km-mu {{ position: absolute; left: 0; border-radius: {round(6*u)}px; overflow: hidden; background: {_rgba(mus, .16)}; box-shadow: inset 0 0 0 1px {_rgba(mus, .38)}; }}
  .km-mu svg {{ position: absolute; left: 0; top: 0; }}
  .km-mu path {{ fill: {mus}; opacity: .85; }}
  .km-mu .km-ramp {{ opacity: 0; }}
  .km-mu .km-ramp path {{ fill: none; stroke: #fff; stroke-width: {max(1.5, round(2*u, 1))}; opacity: .9; }}
  .km-end {{ position: absolute; top: 0; width: 0; border-left: {max(2, round(2*u))}px dashed rgba(255,255,255,.5); opacity: 0; transform-origin: 50% 0; }}
  .km-cut {{ position: absolute; left: {-round(1.5*u)}px; width: {max(2, round(3*u))}px; background: #fff; border-radius: 2px; opacity: 0;
            box-shadow: 0 0 {round(12*u)}px {round(2*u)}px {_rgba(acc, .9)}; transform-origin: 50% 50%; z-index: 6; }}
  .km-guide {{ position: absolute; left: 0; width: 0; border-left: 1px solid rgba(255,255,255,.85); opacity: 0; z-index: 6; }}
  .km-ph {{ position: absolute; width: 0; z-index: 7; opacity: 0; }}
  .km-ph i {{ position: absolute; left: {-round(1*u)}px; top: {round(10*u)}px; bottom: 0; width: {max(2, round(2*u))}px; background: {acc};
             box-shadow: 0 0 {round(10*u)}px {_rgba(acc, .6)}; }}
  .km-phh {{ position: absolute; left: {-round(11*u)}px; top: 0; width: {round(22*u)}px; height: {round(26*u)}px; fill: {acc};
            filter: drop-shadow(0 {round(2*u)}px {round(3*u)}px rgba(0,0,0,.5)); }}
  .km-blade {{ position: absolute; width: {round(76*u)}px; height: {round(76*u)}px; margin: {-round(38*u)}px 0 0 {-round(38*u)}px; opacity: 0; z-index: 45;
              filter: drop-shadow(0 {round(4*u)}px {round(6*u)}px rgba(0,0,0,.45)); }}
  .km-blade svg {{ width: 100%; height: 100%; display: block; }}
  .km-chip {{ position: absolute; right: {round(20*u)}px; display: flex; align-items: center; gap: {round(12*u)}px;
             padding: {round(12*u)}px {round(22*u)}px {round(12*u)}px {round(14*u)}px; border-radius: {round(18*u)}px; background: {acc}; color: {on_acc};
             font-size: {round(32*u)}px; font-weight: 780; letter-spacing: -.015em; white-space: nowrap;
             box-shadow: 0 {round(20*u)}px {round(44*u)}px rgba(0,0,0,.4), inset 0 1px 0 rgba(255,255,255,.35); opacity: 0; z-index: 46; }}
  .km-chip i {{ width: {round(36*u)}px; height: {round(36*u)}px; border-radius: 50%; background: {on_acc}; color: {acc}; display: flex; align-items: center;
               justify-content: center; }}
  .km-chip i svg {{ width: 62%; height: 62%; }}
  /* ---- kanban : surface claire de vraie appli */
  .km-board {{ background: linear-gradient(180deg, #ffffff 0%, #f6f6f3 100%); color: #17171a; box-shadow: {e3}; }}
  .km-board::before {{ box-shadow: inset 0 1px 0 rgba(255,255,255,.9); }}
  .km-bh {{ position: absolute; left: {round(26*u)}px; right: {round(26*u)}px; top: {round(22*u)}px; height: {round(52*u)}px; display: flex; align-items: center;
           gap: {round(16*u)}px; }}
  .km-bn {{ font-size: {round(34*u)}px; font-weight: 760; letter-spacing: -.02em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .km-views {{ display: flex; gap: {round(4*u)}px; padding: {round(4*u)}px; border-radius: {round(11*u)}px; background: #efefec; }}
  .km-views i {{ width: {round(34*u)}px; height: {round(26*u)}px; border-radius: {round(8*u)}px; background:
                linear-gradient(#c9c9ce, #c9c9ce) 30% 50% / 18% 54% no-repeat, linear-gradient(#c9c9ce, #c9c9ce) 70% 50% / 18% 54% no-repeat; }}
  .km-views i.on {{ background-color: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.12); }}
  .km-avs {{ margin-left: auto; display: flex; }}
  .km-avs i {{ width: {round(38*u)}px; height: {round(38*u)}px; border-radius: 50%; border: {max(2, round(3*u))}px solid #fff; margin-left: {-round(10*u)}px;
              box-shadow: 0 1px 3px rgba(0,0,0,.15); }}
  .km-add {{ width: {round(42*u)}px; height: {round(42*u)}px; border-radius: {round(12*u)}px; background: #17171a; color: #fff; display: flex; align-items: center;
            justify-content: center; font-size: {round(30*u)}px; font-weight: 500; line-height: 1; }}
  .km-col {{ position: absolute; border-radius: {round(20*u)}px; background: #efefec; box-shadow: inset 0 0 0 1px rgba(0,0,0,.035); overflow: hidden; }}
  .km-chd {{ position: absolute; left: {round(16*u)}px; right: {round(12*u)}px; top: 0; height: {round(56*u)}px; display: flex; align-items: center; gap: {round(10*u)}px; }}
  .km-chd > i {{ flex: none; width: {round(12*u)}px; height: {round(12*u)}px; border-radius: 50%; }}
  .km-chd span {{ font-size: {round(23*u)}px; font-weight: 720; letter-spacing: -.01em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .km-cnt {{ display: inline-flex; font-size: {round(21*u)}px; font-weight: 700; color: #6b6b73; padding: {round(3*u)}px {round(9*u)}px; border-radius: 99px;
            background: rgba(0,0,0,.06); font-variant-numeric: tabular-nums; line-height: 1; }}
  .km-chd u {{ margin-left: auto; text-decoration: none; color: #a0a0a8; font-size: {round(26*u)}px; line-height: 1; }}
  .km-fl {{ position: absolute; left: {round(12*u)}px; right: {round(12*u)}px; top: 0; bottom: 0; }}
  .km-fc {{ position: absolute; left: 0; right: 0; border-radius: {round(14*u)}px; background: rgba(255,255,255,.62); box-shadow: 0 1px 2px rgba(0,0,0,.04);
           padding: {round(16*u)}px; box-sizing: border-box; }}
  .km-fc i {{ display: block; width: {round(70*u)}px; height: {round(14*u)}px; border-radius: 99px; background: #e4e4e0; margin-bottom: {round(12*u)}px; }}
  .km-fc b {{ display: block; height: {round(10*u)}px; border-radius: 99px; background: #e2e2de; margin-bottom: {round(9*u)}px; }}
  .km-fc u {{ position: absolute; left: {round(16*u)}px; bottom: {round(14*u)}px; width: {round(22*u)}px; height: {round(22*u)}px; border-radius: 50%; background: #e4e4e0; }}
  .km-fade {{ position: absolute; left: 0; right: 0; bottom: 0; height: {round(130*u)}px; pointer-events: none; z-index: 20;
             background: linear-gradient(180deg, rgba(246,246,243,0) 0%, rgba(246,246,243,.92) 80%); }}
  .km-kc {{ position: absolute; box-sizing: border-box; border-radius: {round(14*u)}px; background: #fff; padding: {round(16*u)}px {round(16*u)}px 0;
           box-shadow: 0px 1px 2px rgba(0,0,0,0.06), 0px 2px 6px rgba(0,0,0,0.05); border: 1px solid rgba(0,0,0,.05); z-index: 2; overflow: hidden;
           will-change: transform; }}
  .km-kc p {{ margin: 0; font-size: {round(26*u)}px; font-weight: 640; line-height: 1.24; letter-spacing: -.01em; color: #1b1b1f;
             display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
  .km-tag {{ background: var(--tb); color: var(--tf); display: inline-block; font-size: {round(17*u)}px; font-weight: 700; padding: {round(4*u)}px {round(10*u)}px; border-radius: {round(7*u)}px;
            margin-bottom: {round(8*u)}px; white-space: nowrap; }}
  .km-ft {{ position: absolute; left: {round(16*u)}px; right: {round(14*u)}px; bottom: {round(13*u)}px; height: {round(28*u)}px; display: flex; align-items: center;
           gap: {round(10*u)}px; }}
  .km-av, .km-avs i {{ background: linear-gradient(135deg, var(--a1), var(--a2)); }}
  .km-av {{ flex: none; width: {round(28*u)}px; height: {round(28*u)}px; border-radius: 50%; box-shadow: 0 0 0 2px #fff, 0 1px 2px rgba(0,0,0,.15); }}
  .km-ft b {{ display: block; height: {round(9*u)}px; border-radius: 99px; background: #e6e6e2; }}
  .km-sub {{ font-size: {round(18*u)}px; font-weight: 600; color: #8a8a92; white-space: nowrap; }}
  .km-ok {{ margin-left: auto; width: {round(30*u)}px; height: {round(30*u)}px; border-radius: 50%; background: {acc}; color: {on_acc}; display: flex;
           align-items: center; justify-content: center; opacity: 0; }}
  .km-ok svg {{ width: 62%; height: 62%; }}
  .km-bar {{ position: absolute; left: 0; top: 0; bottom: 0; width: {round(6*u)}px; background: {acc}; transform: scaleY(0); transform-origin: 50% 0; }}
  .km-ghost {{ position: absolute; left: 0; top: 0; border-radius: {round(14*u)}px; border: {max(2, round(2.5*u))}px dashed {acc}; background: {_rgba(acc, .10)};
              box-sizing: border-box; opacity: 0; z-index: 1; }}
  .km-klab {{ position: absolute; left: 0; top: 0; padding: {round(10*u)}px {round(18*u)}px; border-radius: {round(14*u)}px; background: #17171a; color: #fff;
             font-size: {round(24*u)}px; font-weight: 700; white-space: nowrap; box-shadow: 0 {round(14*u)}px {round(30*u)}px rgba(0,0,0,.3); opacity: 0; z-index: 35; }}
  .km-klab::before {{ content: ""; display: inline-block; width: {round(10*u)}px; height: {round(10*u)}px; border-radius: 50%; background: {acc};
                     margin-right: {round(10*u)}px; vertical-align: middle; transform: translateY(-1px); }}
  .km-arrow {{ position: absolute; width: {round(46*u)}px; height: {round(46*u)}px; filter: drop-shadow(0 {round(4*u)}px {round(6*u)}px rgba(0,0,0,.35)); opacity: 0;
              transform-origin: 15% 10%; z-index: 45; }}
  .km-arrow svg {{ width: 100%; height: 100%; display: block; }}"""


TYPES = {"timeline": timeline, "kanban": kanban}
