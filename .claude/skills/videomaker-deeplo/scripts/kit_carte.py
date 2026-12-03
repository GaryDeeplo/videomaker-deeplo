"""KIT « niveau création » — famille GÉO ET SCHÉMAS : globe (map) et schéma d'intégrations (beam).

Toute la géométrie est calculée ici en Python (projection orthographique, rotation du globe en images clés, arcs en
grand cercle avec altitude, trajets des faisceaux) ; la page ne fait que jouer des tweens GSAP déterministes (courbes de
la marque d.out / d.inOut / d.in / d.pop). Aucune couleur n'est tweenée : les états allumés sont des calques en CSS
dont on joue l'opacité (compatible verre : jamais d'opacité ni de filtre sur la carte entière).

  {"type": "map", "word": "…", "title": "Monté en français", "countries": ["France", "Belgique", "Suisse", "Canada"],
   "from": "France", "zoom": true, "label": "créateurs francophones", "notes": [{"text": "4 pays", "sub": "…"}],
   "unit": "pays"}
      globe qui tourne vers la zone pendant l'entrée, pays qui s'allument en vague (la comète partie de "from" allume
      chaque pays à son arrivée), points pulsés, zoom en 2 temps ("zoom": false : simple poussée), étiquettes ancrées
      avec trait de rappel, compteur qui monte d'un cran par pays. Noms en français ou en anglais (objets.FR).
  {"type": "beam", "word": "…", "title": "Tout est relié", "center": {"label": "Video Maker", "logo": "claude"},
   "items": [{"label": "GSAP", "logo": "gsap"}, {"label": "FFmpeg"}, "Pixabay"], "layout": "orbit" | "arc",
   "unit": "outils connectés"}
      nœud central, outils en orbite (ou en arc au-dessus), faisceaux de lumière qui relient chaque outil au centre un
      par un, compteur qui roule à chaque connexion, centre qui pulse au payoff, flux qui continue jusqu'à la fin.
      Logo : vrai logo (panel.logo, Simple Icons) si le nom est connu, sinon pastille à initiales.
"""
import json
import math
import random

from kit import roll_html, roll_js, to_, tw

D2R = math.pi / 180
ALIAS = {"gsap": "greensock", "lottie": "lottiefiles", "chatgpt": "openai", "after effects": "adobeaftereffects",
         "premiere": "adobepremierepro", "premiere pro": "adobepremierepro", "google calendar": "googlecalendar",
         "google agenda": "googlecalendar", "photoshop": "adobephotoshop", "illustrator": "adobeillustrator", "n8n": "n8n"}


# ---------------------------------------------------------------- primitives partagées de la famille
def _T(s0, f):
    return lambda x: round(s0 + x * f, 3)


def _words(text, esc, cls):
    return " ".join(f'<span class="{cls}"><span>{esc(w)}</span></span>' for w in str(text).split())


def _words_js(sel, t, stagger=0.07):
    return (f'  tl.fromTo("{sel}", {{ yPercent: 110 }}, {{ yPercent: 0, duration: 0.6, stagger: {stagger}, ease: "power4.out", '
            f'immediateRender: true }}, {round(t, 3)});')


def _step_count(sel, times, n):
    """Compteur qui monte d'un cran à chaque instant (n <= 9), sinon roule d'un coup au dernier instant."""
    if not times:
        return []
    if n > 9:
        return roll_js(sel, n, times[-1])
    return [f'  tl.fromTo(document.querySelectorAll("{sel} .kc-rc")[0], {{ yPercent: {-10 * i} }}, {{ yPercent: {-10 * (i + 1)}, '
            f'duration: 0.34, ease: "d.pop", immediateRender: false }}, {round(t, 3)});' for i, t in enumerate(times[:n])]


def _logo(it):
    """SVG du vrai logo si le nom est connu (Simple Icons), sinon ""."""
    import panel
    name = it.get("logo", it.get("label", "")) if isinstance(it, dict) else str(it)
    if name is False or not str(name).strip():
        return ""
    key = str(name).strip().lower()
    return panel.logo(ALIAS.get(key, key))


def _initials(label):
    ws = [w for w in str(label).replace("-", " ").split() if w]
    if not ws:
        return "?"
    return (ws[0][0] + (ws[1][0] if len(ws) > 1 else (ws[0][1] if len(ws[0]) > 1 else ""))).upper()


def _card_in(S, T, sel=".kc2-card"):
    """Établir : la carte se pose inclinée, sans opacité (verre), révélée par un masque arrondi."""
    return [tw(f"{S} {sel}", "rotationX: 16, y: 70, scale: 0.94, transformPerspective: 1600, transformOrigin: '50% 100%', "
               "clipPath: 'inset(6% 5% 94% 5% round 30px)'",
               "rotationX: 6, y: 0, scale: 1, clipPath: 'inset(0% 0% 0% 0% round 30px)', duration: 0.62, ease: 'd.out'", T(0.0), imm=True)]


def _stars(rng, w, h, n, u):
    out = []
    for _ in range(n):
        r = rng.choice((0.6, 0.8, 0.8, 1.0, 1.3, 1.7)) * u
        out.append(f'<circle cx="{rng.uniform(0, w):.0f}" cy="{rng.uniform(0, h):.0f}" r="{r:.1f}" opacity="{rng.uniform(0.15, 0.7):.2f}"/>')
    return "".join(out)


# ---------------------------------------------------------------- projection
def _xyz(lon, lat):
    lo, la = lon * D2R, lat * D2R
    return (math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la))


def _ll(v):
    x, y, z = v
    n = math.sqrt(x * x + y * y + z * z) or 1.0
    return math.atan2(y, x) / D2R, math.asin(max(-1.0, min(1.0, z / n))) / D2R


def _proj(lon0, lat0, R):
    """Projection orthographique centrée sur (lon0, lat0) : (lon, lat, alt) -> (x, y, profondeur) ; y vers le bas."""
    l0, p0 = lon0 * D2R, lat0 * D2R
    sp, cp = math.sin(p0), math.cos(p0)

    def P(lon, lat, alt=1.0):
        lo, la = lon * D2R - l0, lat * D2R
        cl = math.cos(la)
        x = cl * math.sin(lo)
        y = cp * math.sin(la) - sp * cl * math.cos(lo)
        z = sp * math.sin(la) + cp * cl * math.cos(lo)
        return x * R * alt, -y * R * alt, z
    return P


def _clamp(x, y, z, R):
    """Point de la face cachée : ramené sur le limbe (la forme épouse le bord, recouvert par le liseré)."""
    if z >= 0:
        return x, y
    n = math.hypot(x, y) or 1e-9
    return x / n * R, y / n * R


def _thin(ring, tol):
    """Allège un anneau (distance minimale en degrés) en gardant au moins 4 points ; [] si l'îlot est trop petit."""
    los, las = [p[0] for p in ring], [p[1] for p in ring]
    if (max(los) - min(los)) * math.cos(sum(las) / len(las) * D2R) + (max(las) - min(las)) < tol * 1.6:
        return []
    out = [ring[0]]
    for lo, la in ring[1:]:
        plo, pla = out[-1]
        if math.hypot((lo - plo) * math.cos(la * D2R), la - pla) >= tol:
            out.append((lo, la))
    return out if len(out) >= 4 else ring


def _graticule(step=30, res=6):
    lines = []
    for lo in range(-180, 180, step):
        lines.append([(lo, la) for la in range(-78, 79, res)])
    for la in range(-60, 61, step):
        lines.append([(lo, la) for lo in range(-180, 181, res)])
    return lines


def _center_of(rings):
    """Centre (lon, lat) du plus grand anneau d'un pays (moyenne des vecteurs unitaires)."""
    big = max(rings, key=len)
    sx = sy = sz = 0.0
    for lo, la in big:
        x, y, z = _xyz(lo, la)
        sx, sy, sz = sx + x, sy + y, sz + z
    return _ll((sx, sy, sz))


def _slerp(a, b, t):
    dot = max(-1.0, min(1.0, sum(p * q for p, q in zip(a, b))))
    om = math.acos(dot)
    if om < 1e-6:
        return a, 0.0
    s = math.sin(om)
    k0, k1 = math.sin((1 - t) * om) / s, math.sin(t * om) / s
    return tuple(k0 * p + k1 * q for p, q in zip(a, b)), om


# ---------------------------------------------------------------- MAP : globe
def map_(b, sid, s0, d, W, ph, u, esc):
    """Globe niveau création (voir la docstring du module)."""
    import objets
    shapes = {k: v for k, v in objets.world_shapes().items() if k != "Antarctica" and v}
    names_in = [str(c) for c in b.get("countries", [])]
    want, disp = [], {}
    for c in names_in:
        en = objets.FR.get(c.lower(), c)
        if en in shapes and en not in want:
            want.append(en)
            disp[en] = c
    src = objets.FR.get(str(b.get("from", "")).lower(), b.get("from"))
    if src not in shapes:
        src = None
    elif src not in want:
        want.insert(0, src)
        disp[src] = str(b.get("from"))
    centers = {n: _center_of(shapes[n]) for n in want}

    f = max(0.3, min(1.0, (d - 0.9) / 3.0))  # resserrée si le temps fort est court (payoff lisible ~0,8 s)
    T = _T(s0, f)
    m = round(48 * u)
    CW = W - 2 * m
    top = round(ph * 0.035)
    CH = round(ph * 0.86) - top
    hh = round(96 * u)
    notes = [n_ for n_ in b.get("notes", []) if isinstance(n_, dict) and n_.get("text")][:3]
    bot = (round(118 * u) if b.get("label") else 0) + (round(96 * u) if notes else 0)
    R = min(CW * 0.43, (CH - hh) * 0.47)
    gcx, gcy = CW / 2, hh + (CH - hh) * 0.5 + (R * 0.04)

    # cible de la rotation : milieu des pays visés
    if want:
        vs = [_xyz(*centers[n]) for n in want]
        lon_c, lat_c = _ll(tuple(sum(v[i] for v in vs) for i in range(3)))
    else:
        lon_c, lat_c = 10.0, 30.0
    lat_c = max(-55.0, min(60.0, lat_c))
    sw = max(0.45, min(1.0, d / 3.0))  # temps fort court : le globe part plus près de la zone
    lon_s, lat_s = lon_c + 80.0 * sw, max(-35.0, lat_c - 22.0 * sw)
    K = 6

    # 1. couche grossière animée (rotation) : images clés, points cachés ramenés au limbe
    coarse, keys = [], []
    for k in range(K):
        t = k / (K - 1)
        keys.append(_proj(lon_s + (lon_c - lon_s) * t, lat_s + (lat_c - lat_s) * t, R))
    feats = [(n, [t_ for t_ in (_thin(r, 1.2) for r in rings if len(r) > 3) if t_], True) for n, rings in shapes.items()]
    feats = [ft for ft in feats if ft[1]]
    feats += [("_g", [ln], False) for ln in _graticule()]
    data = []
    for name, rings, closed in feats:
        seen = False
        per_k = []
        for P in keys:
            flat = []
            for r in rings:
                for lo, la in r:
                    x, y, z = P(lo, la)
                    seen = seen or z > 0.02
                    x, y = _clamp(x, y, z, R)
                    flat += [round(x * 2), round(y * 2)]
            per_k.append(flat)
        if not seen:
            continue
        data.append({"l": [len(r) for r in rings], "c": 1 if closed else 0, "k": per_k})
        coarse.append(f'<path class="{"kc2-cl" if closed else "kc2-cg"}"/>')

    # 2. couche fine (pleine définition) à la position finale
    Pf = keys[-1]
    fine, lit, glow, bboxes, pins = [], [], [], {}, {}
    for name, rings in shapes.items():
        dd, vis, near = [], False, []
        c0 = _xyz(*centers[name]) if name in centers else None
        if c0:  # rayon du territoire principal : les anneaux proches s'allument avec lui, pas l'outre-mer lointain
            rad = max(_slerp(c0, _xyz(lo, la), 0.5)[1] for lo, la in max(rings, key=len)) * 1.15 + 5 * D2R
        for r in rings:
            pts = []
            for lo, la in r:
                x, y, z = Pf(lo, la)
                vis = vis or z > 0
                pts.append(_clamp(x, y, z, R))
            if len(pts) > 2:
                dd.append("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z")
                if c0 and _slerp(c0, _xyz(*_center_of([r])), 0.5)[1] < rad:
                    near.append(dd[-1])
        if not vis or not dd:
            continue
        path = "".join(dd)
        fine.append(f'<path d="{path}"/>')
        if name in want:
            j = want.index(name)
            lp = "".join(near) or path
            lit.append(f'<path class="kc2-lit l{j}" d="{lp}"/>')
            glow.append(f'<path class="kc2-glw l{j}" d="{lp}"/>')
            big = max(rings, key=len)
            xy = [Pf(lo, la) for lo, la in big]
            xy = [(x, y) for x, y, z in xy if z > 0] or [(0, 0)]
            bboxes[name] = (min(p[0] for p in xy), min(p[1] for p in xy), max(p[0] for p in xy), max(p[1] for p in xy))
            cx_, cy_, cz_ = Pf(*centers[name])
            pins[name] = (cx_, cy_) if cz_ > 0 else ((bboxes[name][0] + bboxes[name][2]) / 2, (bboxes[name][1] + bboxes[name][3]) / 2)
    gr_f = []
    for ln in _graticule(30, 3):
        pts = [Pf(lo, la) for lo, la in ln]
        seg, segs = [], []
        for x, y, z in pts:
            if z > 0:
                seg.append((x, y))
            elif seg:
                segs.append(seg)
                seg = []
        if seg:
            segs.append(seg)
        gr_f += ["M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in s_) for s_ in segs if len(s_) > 1]

    # ordre de la vague : origine d'abord, puis par distance à l'origine (les comètes arrivent dans cet ordre)
    lit_names = [n for n in want if n in pins]
    if src in pins:
        a0 = _xyz(*centers[src])
        order = [src] + sorted((n for n in lit_names if n != src), key=lambda n: _slerp(a0, _xyz(*centers[n]), 0.5)[1])
    else:
        order = sorted(lit_names, key=lambda n: centers[n][0])

    # arcs en grand cercle, avec altitude
    arcs = []
    if src in pins:
        a = _xyz(*centers[src])
        for n in order[1:]:
            bvec = _xyz(*centers[n])
            _, om = _slerp(a, bvec, 0.5)
            h = min(0.32, 0.06 + 0.42 * om / math.pi)
            pts = []
            for i in range(33):
                t = i / 32
                v, _ = _slerp(a, bvec, t)
                lo, la = _ll(v)
                x, y, z = Pf(lo, la, 1 + h * math.sin(math.pi * t))
                pts.append((x, y))
            pts[0], pts[-1] = pins[src], pins[n]
            arcs.append((n, "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)))

    # zoom en 2 temps : temps 1 pendant la rotation, temps 2 sur la zone visée
    fy0, fy1 = hh, CH - bot
    focus = (CW / 2, (fy0 + fy1) / 2)
    Z, Tx, Ty = 1.0, 0.0, 0.0
    if bboxes:
        x0 = min(v[0] for v in bboxes.values())
        y0 = min(v[1] for v in bboxes.values())
        x1 = max(v[2] for v in bboxes.values())
        y1 = max(v[3] for v in bboxes.values())
        if b.get("zoom", True):
            Z = max(1.0, min(2.8, min(CW * 0.62 / max(1.0, x1 - x0), (fy1 - fy0) * 0.62 / max(1.0, y1 - y0))))
        else:
            Z = 1.06
        fx, fyy = (x0 + x1) / 2, (y0 + y1) / 2
        Tx, Ty = focus[0] - gcx - Z * fx, focus[1] - gcy - Z * fyy
        if Z < 1.15:  # peu de zoom : rester centré sur le globe
            Tx, Ty = Tx * 0.35, Ty * 0.35

    def scr(p):
        return gcx + Tx + Z * p[0], gcy + Ty + Z * p[1]

    # étiquettes ancrées (positions finales), trait de rappel
    labs, leads = [], []
    pts_s = {n: scr(pins[n]) for n in order}
    if pts_s:
        gx = sum(p[0] for p in pts_s.values()) / len(pts_s)
        gy = sum(p[1] for p in pts_s.values()) / len(pts_s)
    boxes = []
    lab_h = round(54 * u)
    for j, n in enumerate(order[:6]):
        px, py = pts_s[n]
        name = disp.get(n, n)
        lw = round((len(name) * 19 + 64) * u)
        dx = 1 if (px >= gx if len(pts_s) > 1 else px < CW * 0.6) else -1
        lx = px + dx * round(70 * u) - (0 if dx > 0 else lw)
        ly = py - round(86 * u)
        lx = max(round(24 * u), min(CW - lw - round(24 * u), lx))
        ly = max(hh + round(8 * u), min(CH - bot - lab_h - round(8 * u), ly))
        for _ in range(8):  # pas de chevauchement
            hit = [bb for bb in boxes if lx < bb[2] and lx + lw > bb[0] and ly < bb[3] + 8 * u and ly + lab_h + 8 * u > bb[1]]
            if not hit:
                break
            ly = max(bb[3] for bb in hit) + round(10 * u)
        boxes.append((lx, ly, lx + lw, ly + lab_h))
        ex = lx if dx > 0 else lx + lw
        ey = ly + lab_h / 2
        L = math.hypot(ex - px, ey - py) or 1
        sx_, sy_ = px + (ex - px) / L * 12 * u, py + (ey - py) / L * 12 * u
        leads.append(f'<path class="kc2-ld d{j}" d="M{sx_:.1f} {sy_:.1f}L{ex:.1f} {ey:.1f}" pathLength="100"/>'
                     f'<circle class="kc2-le d{j}" cx="{ex:.1f}" cy="{ey:.1f}" r="{max(2.5, 4 * u):.1f}"/>')
        home = " home" if n == src else ""
        labs.append(f'<div class="kc2-lab b{j}{home}" style="left:{lx:.0f}px;top:{ly:.0f}px;height:{lab_h}px"><i></i><span>{esc(name)}</span></div>')

    rng = random.Random(f"{sid}-globe")
    pr = max(4.0, 6.5 * u)
    pin_html = ""
    for j, n in enumerate(order):
        x, y = pins[n]
        home = n == src
        pin_html += (f'<g transform="translate({x:.1f} {y:.1f})"><g class="kc2-pin p{j}">'
                     f'<circle class="kc2-rg q{j}" r="{pr * 2.2:.1f}"/><circle class="kc2-rg q{j}b" r="{pr * 2.2:.1f}"/>'
                     f'<g class="kc2-pc c{j}"><circle class="kc2-ph" r="{pr * (2.3 if home else 1.9):.1f}"/>'
                     f'<circle class="kc2-pk{" home" if home else ""}" r="{pr * (1.15 if home else 1):.1f}"/><circle class="kc2-pd" r="{pr * 0.42:.1f}"/></g></g></g>')
    arc_html = "".join(f'<path class="kc2-arc a{j}" d="{dd}" pathLength="1000"/><path class="kc2-cgw a{j}" d="{dd}" pathLength="1000"/>'
                       f'<path class="kc2-cm a{j}" d="{dd}" pathLength="1000"/>' for j, (_, dd) in enumerate(arcs))
    gid = f"{sid}-kc2"
    defs = (f'<defs><radialGradient id="{gid}-oc" cx="38%" cy="32%" r="75%"><stop offset="0" stop-color="#1c3156"/><stop offset=".6" stop-color="#0c1730"/>'
            f'<stop offset="1" stop-color="#060b17"/></radialGradient>'
            f'<radialGradient id="{gid}-at" r="50%"><stop offset="{1 / 1.28:.3f}" stop-color="#7cc4ff" stop-opacity=".5"/>'
            f'<stop offset="{1.06 / 1.28:.3f}" stop-color="#5aa8ff" stop-opacity=".16"/><stop offset="1" stop-color="#5aa8ff" stop-opacity="0"/></radialGradient>'
            f'<radialGradient id="{gid}-fr" r="50%"><stop offset=".78" stop-color="#7cc4ff" stop-opacity="0"/><stop offset="1" stop-color="#9dd3ff" stop-opacity=".32"/></radialGradient>'
            f'<radialGradient id="{gid}-sh" cx="34%" cy="30%" r="80%"><stop offset=".45" stop-color="#000" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="#000" stop-opacity=".62"/></radialGradient>'
            f'<radialGradient id="{gid}-hl" cx="32%" cy="26%" r="40%"><stop offset="0" stop-color="#fff" stop-opacity=".16"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
            f'<radialGradient id="{gid}-ds" r="50%"><stop offset="0" stop-color="#000" stop-opacity=".55"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>'
            f'<linearGradient id="{gid}-rim" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#bfe3ff" stop-opacity=".85"/>'
            f'<stop offset=".55" stop-color="#7cc4ff" stop-opacity=".25"/><stop offset="1" stop-color="#7cc4ff" stop-opacity=".05"/></linearGradient>'
            f'<filter id="{gid}-bl" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="{max(3, round(7 * u))}"/></filter>'
            f'<clipPath id="{gid}-cp"><circle r="{R + 0.5:.1f}"/></clipPath></defs>')
    globe = (f'<ellipse class="kc2-ds" cx="0" cy="{R * 1.06:.0f}" rx="{R * 0.9:.0f}" ry="{R * 0.16:.0f}" fill="url(#{gid}-ds)"/>'
             f'<circle class="kc2-atm" r="{R * 1.28:.1f}" fill="url(#{gid}-at)"/>'
             f'<circle r="{R:.1f}" fill="url(#{gid}-oc)"/>'
             f'<g clip-path="url(#{gid}-cp)"><g class="kc2-coarse">{"".join(coarse)}</g>'
             f'<g class="kc2-fine"><g class="kc2-grf"><path d="{"".join(gr_f)}"/></g><g class="kc2-land">{"".join(fine)}</g>'
             f'<g class="kc2-glws" filter="url(#{gid}-bl)">{"".join(glow)}</g><g class="kc2-lits">{"".join(lit)}</g></g>'
             f'<circle r="{R:.1f}" fill="url(#{gid}-fr)"/><circle r="{R:.1f}" fill="url(#{gid}-sh)"/><circle r="{R:.1f}" fill="url(#{gid}-hl)"/></g>'
             f'<circle class="kc2-rim" r="{R:.1f}" stroke="url(#{gid}-rim)"/>{arc_html}{pin_html}')
    stars = _stars(rng, CW, CH, 90, u)
    title = f'<div class="kc2-ttl">{_words(b["title"], esc, "kc2-w")}</div>' if b.get("title") else "<div></div>"
    N = len(order)
    show_n = N >= 2 or "unit" in b  # « 1 pays » ne dit rien : compteur seulement à partir de 2 (ou unité demandée)
    chip = (f'<div class="kc2-chip">{roll_html(N, "kc-roll kc2-roll")}<span>{esc(b.get("unit", "pays"))}</span></div>' if N and show_n else "")
    cap = f'<div class="kc2-cap" style="bottom:{(round(96 * u) if notes else 0) + round(30 * u)}px">{_words(b["label"], esc, "kc2-w")}</div>' if b.get("label") else ""
    nts = ("<div class=\"kc2-notes\">" + "".join(f'<div class="kc2-note n{j}"><b>{esc(n_["text"])}</b>' + (f'<small>{esc(n_["sub"])}</small>' if n_.get("sub") else "")
                                             + '</div>' for j, n_ in enumerate(notes)) + "</div>") if notes else ""
    html = (f'<div class="kc2-stage" style="top:{top}px;left:{m}px;width:{CW}px;height:{CH}px">'
            f'<div class="kc2-card kc2-dark" style="width:{CW}px;height:{CH}px">'
            f'<div class="kc2-cam" style="transform-origin:{focus[0]:.0f}px {focus[1]:.0f}px">'
            f'<svg class="kc2-svg" width="{CW}" height="{CH}" viewBox="0 0 {CW} {CH}">{defs}<g class="kc2-stars">{stars}</g>'
            f'<g transform="translate({gcx:.1f} {gcy:.1f})"><g class="kc2-zg">{globe}</g></g></svg>'
            f'</div><div class="kc2-scrim" style="height:{bot + round(140 * u)}px"></div>'
            f'<div class="kc2-cam kc2-ov" style="transform-origin:{focus[0]:.0f}px {focus[1]:.0f}px">'
            f'<svg class="kc2-leads" width="{CW}" height="{CH}" viewBox="0 0 {CW} {CH}">{"".join(leads)}</svg>{"".join(labs)}</div>'
            f'<div class="kc2-head">{title}{chip}</div>{cap}{nts}<div class="kc2-sheen"></div></div></div>')

    S = f"#{sid}"
    js = []
    # 1. établir : la carte se pose ; le globe tourne vers la zone pendant que la caméra s'approche (zoom, temps 1)
    js += _card_in(S, T)
    js.append(tw(f"{S} .kc2-head > *", "opacity: 0, y: 14", "opacity: 1, y: 0, duration: 0.4, stagger: 0.08, ease: 'd.out'", T(0.15)))
    if b.get("title"):
        js.append(_words_js(f"{S} .kc2-ttl .kc2-w > span", T(0.12)))
    js.append(tw(f"{S} .kc2-stars", "opacity: 0, x: 0", f"opacity: 1, x: {-round(46 * u)}, duration: 1.5, ease: 'd.inOut'", T(0.0)))
    js.append(tw(f"{S} .kc2-zg", "scale: 0.74, svgOrigin: '0 0'", "scale: 1, svgOrigin: '0 0', duration: 1.35, ease: 'd.inOut'", T(0.0)))
    js.append(tw(f"{S} .kc2-atm", "opacity: 0, scale: 0.9, svgOrigin: '0 0'", "opacity: 1, scale: 1, svgOrigin: '0 0', duration: 0.9, ease: 'd.out'", T(0.1)))
    pj = json.dumps({"K": K, "p": data}, separators=(",", ":"))
    js.append(f'  (function () {{ var D = {pj}, els = document.querySelectorAll("{S} .kc2-coarse path"), o = {{ v: 0 }};'
              f' function draw(v) {{ var f = v * (D.K - 1), i = Math.min(D.K - 2, Math.floor(f)), t = f - i;'
              f' for (var n = 0; n < els.length; n++) {{ var P = D.p[n], a = P.k[i], b = P.k[i + 1], s = "", q = 0;'
              f' for (var r = 0; r < P.l.length; r++) {{ for (var j = 0; j < P.l[r]; j++, q += 2) {{'
              f' s += (j ? "L" : "M") + ((a[q] + (b[q] - a[q]) * t) / 2).toFixed(1) + " " + ((a[q + 1] + (b[q + 1] - a[q + 1]) * t) / 2).toFixed(1); }}'
              f' if (P.c) s += "Z"; }} els[n].setAttribute("d", s); }} }}'
              f' draw(0); tl.fromTo(o, {{ v: 0 }}, {{ v: 1, duration: {round(1.35 * f, 3)}, ease: "d.inOut", immediateRender: false,'
              f' onUpdate: function () {{ draw(o.v); }} }}, {T(0.05)}); }})();')
    # relais couche grossière -> couche fine (même position, pleine définition)
    js.append(tw(f"{S} .kc2-fine", "opacity: 0", "opacity: 1, duration: 0.22, ease: 'none'", T(1.32)))
    js.append(tw(f"{S} .kc2-coarse", "opacity: 1", "opacity: 0, duration: 0.22, ease: 'none'", T(1.36)))
    # 2. peupler : l'origine s'allume, les comètes partent et allument chaque pays à l'arrivée (vague)
    arrive = []
    for j, n in enumerate(order):
        if j == 0 or not arcs:
            ta = T(1.38 + (0.13 * j if not arcs else 0))
        else:
            tl0 = T(1.5 + 0.13 * (j - 1))
            dur = round(max(0.3, 0.62 * f), 3)
            js.append(tw(f"{S} .kc2-arc.a{j - 1}", "strokeDashoffset: 1000", f"strokeDashoffset: 0, duration: {dur}, ease: 'd.inOut'", tl0))
            for cls in ("kc2-cm", "kc2-cgw"):
                js.append(tw(f"{S} .{cls}.a{j - 1}", "strokeDashoffset: 120", f"strokeDashoffset: -1000, duration: {dur}, ease: 'd.inOut'", tl0))
            ta = round(tl0 + dur * 0.92, 3)
        arrive.append(ta)
        js.append(tw(f"{S} .kc2-lit.l{want.index(n)}", "opacity: 0", "opacity: 1, duration: 0.3, ease: 'd.out'", ta))
        js.append(tw(f"{S} .kc2-glw.l{want.index(n)}", "opacity: 0", "opacity: 0.9, duration: 0.18, ease: 'd.out'", ta))
        js.append(to_(f"{S} .kc2-glw.l{want.index(n)}", "opacity: 0.45, duration: 0.5, ease: 'd.inOut'", round(ta + 0.2, 3)))
        js.append(tw(f"{S} .kc2-pc.c{j}", "scale: 0, svgOrigin: '0 0'", "scale: 1, svgOrigin: '0 0', duration: 0.45, ease: 'd.pop'", ta, imm=True))
    # pulsations : anneaux qui s'ouvrent en boucle jusqu'à la fin (répétitions déterministes)
    end = s0 + d
    for j, ta in enumerate(arrive):
        for k_, off in enumerate((0.0, 0.6)):
            t0 = round(ta + 0.05 + off, 3)
            reps = max(0, int((end - t0) / 1.2) - 1)
            js.append(f'  tl.fromTo("{S} .kc2-rg.q{j}{"b" if k_ else ""}", {{ scale: 0.4, opacity: 0.85, svgOrigin: "0 0" }}, {{ scale: 2.4, opacity: 0, svgOrigin: "0 0", '
                      f'duration: 1.2, ease: "d.out", repeat: {reps}, immediateRender: false }}, {t0});')
    if N and show_n:
        js += _step_count(f"{S} .kc2-chip", arrive, N)
        js.append(tw(f"{S} .kc2-chip", "scale: 1", "scale: 1.08, duration: 0.14, yoyo: true, repeat: 1, ease: 'd.inOut'", arrive[-1]))
    # 3. agir : zoom, temps 2 (traits et points gardent leur épaisseur à l'écran)
    tz = round((arrive[-1] if arrive else T(1.4)) + (0.12 if d >= 4 else -0.3), 3)  # court : le zoom part pendant la dernière comète
    zd = round(max(0.36, 0.85 * f), 3)
    js.append(tw(f"{S} .kc2-zg", "x: 0, y: 0, scale: 1, svgOrigin: '0 0'", f"x: {Tx:.1f}, y: {Ty:.1f}, scale: {Z:.3f}, svgOrigin: '0 0', duration: {zd}, ease: 'd.inOut'", tz))
    if Z > 1.01:
        iz = round(1 / Z, 4)
        js.append(tw(f"{S} .kc2-pin", "scale: 1, svgOrigin: '0 0'", f"scale: {iz}, svgOrigin: '0 0', duration: {zd}, ease: 'd.inOut'", tz))
        for cls, w0 in (("kc2-arc", 2.6), ("kc2-cm", 4.5), ("kc2-cgw", 14), ("kc2-land path", 0.7), ("kc2-lit", 1.6), ("kc2-grf path", 0.8), ("kc2-rim", 1.6)):
            js.append(tw(f"{S} .{cls}", f"strokeWidth: {round(w0 * u, 2)}", f"strokeWidth: {round(w0 * u / Z, 3)}, duration: {zd}, ease: 'd.inOut'", tz))
    js.append(to_(f"{S} .kc2-card", f"rotationX: 0, duration: {round(zd + 0.3, 2)}, ease: 'd.inOut'", tz))
    # 4. payoff : étiquettes ancrées (trait de rappel), légende, notes, reflet
    tp = round(tz + zd - 0.12, 3)
    for j in range(len(labs)):
        tj = round(tp + 0.09 * j, 3)
        js.append(tw(f"{S} .kc2-ld.d{j}", "strokeDashoffset: 100", "strokeDashoffset: 0, duration: 0.3, ease: 'd.out'", tj))
        js.append(tw(f"{S} .kc2-le.d{j}", "opacity: 0", "opacity: 1, duration: 0.15", round(tj + 0.22, 3)))
        js.append(tw(f"{S} .kc2-lab.b{j}", "opacity: 0, x: 0, clipPath: 'inset(0% 100% 0% 0% round 99px)'",
                     "opacity: 1, clipPath: 'inset(0% 0% 0% 0% round 99px)', duration: 0.42, ease: 'd.out'", round(tj + 0.18, 3)))
    if cap:
        js.append(_words_js(f"{S} .kc2-cap .kc2-w > span", round(tp + 0.1, 3)))
    if b.get("label") or notes:
        js.append(tw(f"{S} .kc2-scrim", "opacity: 0", "opacity: 1, duration: 0.5, ease: 'd.out'", round(tp - 0.1, 3)))
    if notes:
        js.append(tw(f"{S} .kc2-note", "opacity: 0, y: 26", "opacity: 1, y: 0, duration: 0.42, stagger: 0.1, ease: 'd.pop'", round(tp + 0.35, 3)))
    js.append(tw(f"{S} .kc2-sheen", "xPercent: -140", "xPercent: 140, duration: 0.9, ease: 'd.inOut'", round(tp + 0.2, 3)))
    # 5. respirer : lente poussée de caméra, comètes qui repartent de l'origine
    tr = round(tp + 0.5, 3)
    if end - tr > 0.4:
        js.append(tw(f"{S} .kc2-cam", "scale: 1", f"scale: 1.045, duration: {round(end - tr, 3)}, ease: 'none'", tr))
        for j in range(len(arcs)):
            t0 = round(tr + 0.25 * j, 3)
            reps = max(0, int((end - t0) / 1.6) - 1)
            for cls in ("kc2-cm", "kc2-cgw"):
                js.append(f'  tl.fromTo("{S} .{cls}.a{j}", {{ strokeDashoffset: 120 }}, {{ strokeDashoffset: -1000, duration: 0.9, '
                          f'ease: "power1.inOut", repeat: {reps}, repeatDelay: 0.7, immediateRender: false }}, {t0});')
    return html, js


# ---------------------------------------------------------------- BEAM : schéma d'intégrations
def beam(b, sid, s0, d, W, ph, u, esc):
    """Schéma d'intégrations niveau création (voir la docstring du module)."""
    items = [it if isinstance(it, dict) else {"label": str(it)} for it in b.get("items", []) if it][:8]
    center = b.get("center") or {}
    if not isinstance(center, dict):
        center = {"label": str(center)}
    n = len(items)
    f = max(0.3, min(1.0, (d - 0.7) / 3.0))
    T = _T(s0, f)
    m = round(48 * u)
    CW = W - 2 * m
    top = round(ph * 0.035)
    CH = round(ph * 0.86) - top
    hh = round(96 * u)
    sc = max(0.72, min(1.0, (CH - hh) / 700))  # carte basse (look cartes) : nœuds plus petits
    tile, cn, labh = round(128 * u * sc), round(204 * u * sc), round(46 * u)
    arc = b.get("layout") == "arc"
    cx = CW / 2
    if arc:
        cy = CH - round(40 * u) - labh - cn / 2
        rx = CW / 2 - round(40 * u) - tile / 2
        ry = cy - hh - round(30 * u) - tile / 2
        angs = [180 + 12 + (156 * j / max(1, n - 1) if n > 1 else 78) for j in range(n)]
    else:
        cy = hh + (CH - hh) / 2 - round(10 * u)
        rx = CW / 2 - round(36 * u) - tile / 2
        ry = (CH - hh) / 2 - round(24 * u) - tile / 2 - labh / 2
        # pas assez de hauteur pour un outil pile au-dessus / au-dessous du centre : orbite décalée d'un demi-pas
        off = 180 / max(1, n) if ry < cn / 2 + tile / 2 + labh + 12 * u and n % 2 == 0 else 0
        angs = [-90 + off + 360 * j / max(1, n) for j in range(n)]
    pos = [(cx + rx * math.cos(a * D2R), cy + ry * math.sin(a * D2R)) for a in angs]

    # faisceaux : courbes qui s'enroulent dans le même sens, dégradé qui circule le long de la corde
    gid = f"{sid}-kb"
    defs, wires, beams = [], [], []
    gpos = []
    for j, (x, y) in enumerate(pos):
        vx, vy = cx - x, cy - y
        L = math.hypot(vx, vy) or 1
        ux, uy = vx / L, vy / L
        px_, py_ = -uy, ux
        k = 0.17 * L * (1 if not arc else (1 if x < cx else -1))
        c1 = (x + vx * 0.3 + px_ * k, y + vy * 0.3 + py_ * k)
        c2 = (x + vx * 0.7 + px_ * k * 0.55, y + vy * 0.7 + py_ * k * 0.55)
        dd = f"M{x:.1f} {y:.1f}C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {cx:.1f} {cy:.1f}"
        lg = 0.42 * L
        g0 = (x - ux * lg, y - uy * lg, x, y)
        g1 = (cx, cy, cx + ux * lg, cy + uy * lg)
        gpos.append((g0, g1))
        defs.append(f'<linearGradient id="{gid}{j}" class="kc2-bg g{j}" gradientUnits="userSpaceOnUse" x1="{g0[0]:.1f}" y1="{g0[1]:.1f}" '
                    f'x2="{g0[2]:.1f}" y2="{g0[3]:.1f}"><stop class="kc2-s0" offset="0"/><stop class="kc2-s1" offset=".62"/>'
                    f'<stop class="kc2-s2" offset=".9"/><stop class="kc2-s3" offset="1"/></linearGradient>')
        wires.append(f'<path class="kc2-wr w{j}" d="{dd}" pathLength="1000"/><path class="kc2-wo w{j}" d="{dd}"/>')
        beams.append(f'<path class="kc2-bmg w{j}" d="{dd}" stroke="url(#{gid}{j})"/><path class="kc2-bm w{j}" d="{dd}" stroke="url(#{gid}{j})"/>')
    rings = "".join(f'<ellipse class="kc2-orb o{k}" cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx * s:.1f}" ry="{ry * s:.1f}" pathLength="1000"/>'
                    for k, s in enumerate((0.52, 1.0, 1.32)))
    tiles = ""
    for j, (it, (x, y)) in enumerate(zip(items, pos)):
        lg_ = _logo(it)
        ico = f'<span class="kc2-ico">{lg_}</span>' if lg_ else f'<span class="kc2-ini">{esc(_initials(it.get("label", "")))}</span>'
        tiles += (f'<div class="kc2-node t{j}" style="left:{x - tile / 2:.0f}px;top:{y - tile / 2:.0f}px;width:{tile}px;height:{tile}px">'
                  f'<div class="kc2-tile">{ico}<i class="kc2-on"></i><b class="kc2-dot"></b></div>'
                  f'<div class="kc2-tl">{esc(it.get("label", ""))}</div></div>')
    clogo = _logo(center) if center.get("logo") else ""
    clab = str(center.get("label", ""))
    if clogo:
        cinner = f'<span class="kc2-ico kc2-cico">{clogo}</span>'
        csub = f'<div class="kc2-cl2">{esc(clab)}</div>' if clab else ""
    elif len(clab) <= 11 and clab:
        cinner = f'<span class="kc2-cw">{esc(clab)}</span>'
        csub = ""
    else:
        cinner = f'<span class="kc2-ini kc2-cini">{esc(_initials(clab))}</span>'
        csub = f'<div class="kc2-cl2">{esc(clab)}</div>' if clab else ""
    hub = (f'<div class="kc2-hub" style="left:{cx - cn / 2:.0f}px;top:{cy - cn / 2:.0f}px;width:{cn}px;height:{cn}px">'
           f'<div class="kc2-halo"></div><div class="kc2-wave v0"></div><div class="kc2-wave v1"></div>'
           f'<div class="kc2-core">{cinner}<div class="kc2-csh"></div></div>{csub}</div>')
    rng = random.Random(f"{sid}-beam")
    stars = _stars(rng, CW, CH, 60, u)
    title = f'<div class="kc2-ttl">{_words(b["title"], esc, "kc2-w")}</div>' if b.get("title") else "<div></div>"
    chip = (f'<div class="kc2-chip">{roll_html(n, "kc-roll kc2-roll")}<span>{esc(b.get("unit", "outils connectés"))}</span></div>' if n else "")
    html = (f'<div class="kc2-stage" style="top:{top}px;left:{m}px;width:{CW}px;height:{CH}px">'
            f'<div class="kc2-card kc2-dark kc2-bcard" style="width:{CW}px;height:{CH}px"><div class="kc2-grid"></div>'
            f'<div class="kc2-cam" style="transform-origin:{cx:.0f}px {cy:.0f}px">'
            f'<svg class="kc2-svg" width="{CW}" height="{CH}" viewBox="0 0 {CW} {CH}"><defs>{"".join(defs)}</defs><g class="kc2-stars">{stars}</g>'
            f'{rings}{"".join(wires)}{"".join(beams)}</svg>{tiles}{hub}</div>'
            f'<div class="kc2-head">{title}{chip}</div><div class="kc2-sheen"></div></div></div>')

    S = f"#{sid}"
    js = _card_in(S, T)
    end = s0 + d
    js.append(tw(f"{S} .kc2-head > *", "opacity: 0, y: 14", "opacity: 1, y: 0, duration: 0.4, stagger: 0.08, ease: 'd.out'", T(0.15)))
    if b.get("title"):
        js.append(_words_js(f"{S} .kc2-ttl .kc2-w > span", T(0.12)))
    js.append(tw(f"{S} .kc2-cam", "scale: 0.94", "scale: 1.035, duration: 1.6, ease: 'd.inOut'", T(0.0)))
    js.append(tw(f"{S} .kc2-stars, {S} .kc2-grid", "opacity: 0", "opacity: 1, duration: 0.8, ease: 'd.out'", T(0.05)))
    js.append(tw(f"{S} .kc2-orb", "opacity: 0, scale: 0.82, svgOrigin: '%.1f %.1f'" % (cx, cy),
                 "opacity: 1, scale: 1, svgOrigin: '%.1f %.1f', duration: 1.0, stagger: 0.1, ease: 'd.out'" % (cx, cy), T(0.1)))
    js.append(f'  tl.fromTo("{S} .kc2-orb", {{ strokeDashoffset: 0 }}, {{ strokeDashoffset: -160, duration: {round(max(0.5, end - T(0.1)), 3)}, ease: "none", '
              f'immediateRender: false }}, {T(0.1)});')
    # établir : le centre se pose en ressort
    js.append(tw(f"{S} .kc2-core", "scale: 0.5, opacity: 0", "scale: 1, opacity: 1, duration: 0.55, ease: 'd.pop'", T(0.22)))
    js.append(tw(f"{S} .kc2-halo", "opacity: 0, scale: 0.6", "opacity: 0.55, scale: 1, duration: 0.8, ease: 'd.out'", T(0.3)))
    if csub:
        js.append(tw(f"{S} .kc2-cl2", "opacity: 0, y: 10", "opacity: 1, y: 0, duration: 0.35, ease: 'd.out'", T(0.42)))
    # peupler : les outils sortent du centre vers leur place, en cascade
    for j, (x, y) in enumerate(pos):
        tj = T(0.42 + 0.075 * j)
        js.append(tw(f"{S} .kc2-node.t{j}", f"x: {(cx - x) * 0.42:.0f}, y: {(cy - y) * 0.42:.0f}, scale: 0.4, opacity: 0",
                     "x: 0, y: 0, scale: 1, opacity: 1, duration: 0.55, ease: 'd.pop'", tj))
    # agir : chaque outil se connecte au centre, l'un après l'autre (fil qui se trace, impulsion de lumière, accusé)
    span = 0.26 if n <= 6 else 0.2
    arrive = []
    pdur = round(max(0.3, 0.58 * f), 3)
    for j, (g0, g1) in enumerate(gpos):
        cj = T(0.95 + span * j)
        js.append(tw(f"{S} .kc2-wr.w{j}", "strokeDashoffset: 1000", f"strokeDashoffset: 0, duration: {pdur}, ease: 'd.inOut'", cj))
        js.append(f'  tl.fromTo("{S} .kc2-bg.g{j}", {{ attr: {{ x1: {g0[0]:.1f}, y1: {g0[1]:.1f}, x2: {g0[2]:.1f}, y2: {g0[3]:.1f} }} }}, '
                  f'{{ attr: {{ x1: {g1[0]:.1f}, y1: {g1[1]:.1f}, x2: {g1[2]:.1f}, y2: {g1[3]:.1f} }}, duration: {pdur}, ease: "d.inOut", immediateRender: false }}, {cj});')
        aj = round(cj + pdur * 0.9, 3)
        arrive.append(aj)
        js.append(tw(f"{S} .kc2-wo.w{j}", "opacity: 0", "opacity: 1, duration: 0.3, ease: 'd.out'", aj))
        js.append(tw(f"{S} .t{j} .kc2-on", "opacity: 0", "opacity: 1, duration: 0.3, ease: 'd.out'", round(cj - 0.04, 3)))
        js.append(tw(f"{S} .t{j} .kc2-dot", "scale: 0", "scale: 1, duration: 0.4, ease: 'd.pop'", aj))
        js.append(tw(f"{S} .t{j} .kc2-tile", "scale: 1", "scale: 0.93, duration: 0.09, yoyo: true, repeat: 1, ease: 'd.inOut'", round(cj - 0.06, 3)))
        js.append(tw(f"{S} .kc2-core", "scale: 1", "scale: 1.045, duration: 0.1, yoyo: true, repeat: 1, ease: 'd.inOut'", aj))
    if n:
        js += _step_count(f"{S} .kc2-chip", arrive, n)
    # payoff : le centre pulse (ressort + deux ondes), tous les faisceaux tirent ensemble, le compteur s'avance, reflet
    tp = round((arrive[-1] if arrive else T(1.2)) + 0.14, 3)
    js.append(tw(f"{S} .kc2-core", "scale: 1", "scale: 1.13, duration: 0.2, ease: 'd.out'", tp))
    js.append(to_(f"{S} .kc2-core", "scale: 1, duration: 0.55, ease: 'd.pop'", round(tp + 0.2, 3)))
    js.append(tw(f"{S} .kc2-halo", "opacity: 0.55, scale: 1", "opacity: 1, scale: 1.35, duration: 0.3, ease: 'd.out'", tp))
    js.append(to_(f"{S} .kc2-halo", "opacity: 0.7, scale: 1.12, duration: 0.8, ease: 'd.inOut'", round(tp + 0.3, 3)))
    js.append(tw(f"{S} .kc2-wave.v0", "scale: 0.95, opacity: 0.9", "scale: 2.0, opacity: 0, duration: 0.8, ease: 'd.out'", tp))
    js.append(tw(f"{S} .kc2-wave.v1", "scale: 0.95, opacity: 0.6", "scale: 2.6, opacity: 0, duration: 1.1, ease: 'd.out'", round(tp + 0.14, 3)))
    js.append(tw(f"{S} .kc2-csh", "xPercent: -160", "xPercent: 160, duration: 0.7, ease: 'd.inOut'", round(tp + 0.05, 3)))
    if n:
        js.append(tw(f"{S} .kc2-chip", "scale: 1", "scale: 1.1, duration: 0.16, yoyo: true, repeat: 1, ease: 'd.inOut'", tp))
    js.append(tw(f"{S} .kc2-sheen", "xPercent: -140", "xPercent: 140, duration: 0.9, ease: 'd.inOut'", round(tp + 0.1, 3)))
    # flux : tir groupé au payoff, puis impulsions décalées en boucle jusqu'à la fin
    for j, (g0, g1) in enumerate(gpos):
        fr = f"{{ attr: {{ x1: {g0[0]:.1f}, y1: {g0[1]:.1f}, x2: {g0[2]:.1f}, y2: {g0[3]:.1f} }} }}"
        to = f"attr: {{ x1: {g1[0]:.1f}, y1: {g1[1]:.1f}, x2: {g1[2]:.1f}, y2: {g1[3]:.1f} }}"
        t0 = round(tp - 0.5, 3)
        if t0 > arrive[j] + 0.05:
            js.append(f'  tl.fromTo("{S} .kc2-bg.g{j}", {fr}, {{ {to}, duration: 0.5, ease: "power2.in", immediateRender: false }}, {t0});')
        t1 = round(tp + 0.75 + 0.19 * j, 3)
        if end - t1 > 0.6:
            reps = max(0, int((end - t1) / 1.45) - 1)
            js.append(f'  tl.fromTo("{S} .kc2-bg.g{j}", {fr}, {{ {to}, duration: 0.85, ease: "power1.inOut", repeat: {reps}, repeatDelay: 0.6, '
                      f'immediateRender: false }}, {t1});')
    # respirer : recul, la carte se remet à plat, le halo respire
    tr = round(tp + 0.5, 3)
    js.append(tw(f"{S} .kc2-cam", "scale: 1.035", f"scale: 1.0, duration: {round(max(0.8, end - tr), 3)}, ease: 'sine.out'", tr))
    js.append(to_(f"{S} .kc2-card", "rotationX: 0, duration: 0.9, ease: 'd.pop'", tr))
    if end - tr > 1.2:
        reps = max(0, int((end - tr - 0.8) / 1.6))
        js.append(f'  tl.fromTo("{S} .kc2-halo", {{ opacity: 0.7, scale: 1.12 }}, {{ opacity: 0.45, scale: 1.0, duration: 0.8, ease: "sine.inOut", yoyo: true, '
                  f'repeat: {reps * 2 + 1}, immediateRender: false }}, {round(tr + 0.6, 3)});')
    return html, js


# ---------------------------------------------------------------- styles
def css(W, ph, acc, on_acc):
    u = W / 1080
    e3 = (f"0 0 0 1px rgba(255,255,255,.07), 0 {round(2*u)}px {round(4*u)}px rgba(0,0,0,.25), 0 {round(18*u)}px {round(40*u)}px rgba(0,0,0,.35), "
          f"0 {round(50*u)}px {round(90*u)}px rgba(0,0,0,.3)")
    return f"""
  .kc2-stage {{ position: absolute; perspective: {round(1600*u)}px; }}
  .kc2-card {{ position: absolute; left: 0; top: 0; border-radius: {round(30*u)}px; overflow: hidden; color: #fff; box-shadow: {e3};
              background: radial-gradient(120% 80% at 50% 0%, #131c2e 0%, #0a0f1a 55%, #070a12 100%); }}
  .kc2-card::after {{ content: ""; position: absolute; inset: 0; border-radius: inherit; pointer-events: none;
                     box-shadow: inset 0 1px 0 rgba(255,255,255,.14), inset 0 0 0 1px rgba(255,255,255,.06); }}
  #panel.glass .kc2-card {{ background: rgba(8,12,20,.58); -webkit-backdrop-filter: blur(22px) saturate(1.3); backdrop-filter: blur(22px) saturate(1.3); }}
  .kc2-cam {{ position: absolute; inset: 0; }}
  .kc2-ov {{ z-index: 4; pointer-events: none; }}
  .kc2-svg, .kc2-leads {{ position: absolute; left: 0; top: 0; overflow: visible; }}
  .kc2-stars {{ fill: #cfe3ff; }}
  .kc2-head {{ position: absolute; left: {round(34*u)}px; right: {round(26*u)}px; top: {round(24*u)}px; height: {round(56*u)}px; display: flex;
              align-items: center; justify-content: space-between; gap: {round(16*u)}px; z-index: 4; }}
  .kc2-ttl {{ font-size: {round(44*u)}px; font-weight: 800; letter-spacing: -.025em; line-height: 1.05; white-space: nowrap;
             text-shadow: 0 2px {round(14*u)}px rgba(0,0,0,.4); }}
  .kc2-w {{ display: inline-block; overflow: hidden; vertical-align: top; padding-bottom: .08em; margin-bottom: -.08em; }}
  .kc2-w > span {{ display: inline-block; }}
  .kc2-chip {{ display: flex; align-items: center; gap: {round(12*u)}px; padding: {round(8*u)}px {round(18*u)}px {round(8*u)}px {round(14*u)}px; border-radius: 99px;
              background: rgba(255,255,255,.07); box-shadow: inset 0 0 0 1px rgba(255,255,255,.12), 0 {round(10*u)}px {round(24*u)}px rgba(0,0,0,.3); white-space: nowrap; }}
  .kc2-chip > span:last-child {{ font-size: {round(28*u)}px; font-weight: 600; color: rgba(255,255,255,.72); }}
  .kc-roll.kc2-roll {{ font-size: {round(44*u)}px; color: {acc}; }}
  .kc2-sheen {{ position: absolute; top: -10%; bottom: -10%; left: 0; width: 40%; pointer-events: none; transform: translateX(-140%) skewX(-18deg); z-index: 6;
               background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,.10) 50%, rgba(255,255,255,0) 100%); }}
  /* globe */
  .kc2-cl {{ fill: #22324d; stroke: #3a5079; stroke-width: {round(0.7*u, 2)}; stroke-linejoin: round; }}
  .kc2-cg, .kc2-grf path {{ fill: none; stroke: rgba(150,195,255,.13); stroke-width: {round(0.8*u, 2)}; }}
  .kc2-fine {{ opacity: 0; }}
  .kc2-land path {{ fill: #22324d; stroke: #3a5079; stroke-width: {round(0.7*u, 2)}; stroke-linejoin: round; }}
  .kc2-lit {{ fill: {acc}; stroke: #0a0f1a; stroke-width: {round(1.6*u, 2)}; stroke-linejoin: round; opacity: 0; }}
  .kc2-lit.l1, .kc2-lit.l3, .kc2-lit.l5, .kc2-lit.l7 {{ fill-opacity: .8; }}
  .kc2-glw {{ fill: {acc}; opacity: 0; }}
  .kc2-rim {{ fill: none; stroke-width: {round(1.6*u, 2)}; }}
  .kc2-arc {{ fill: none; stroke: {acc}; stroke-opacity: .55; stroke-width: {round(2.6*u, 2)}; stroke-linecap: round; stroke-dasharray: 1000; stroke-dashoffset: 1000; }}
  .kc2-cm {{ fill: none; stroke: #fff; stroke-width: {round(4.5*u, 2)}; stroke-linecap: round; stroke-dasharray: 120 2000; stroke-dashoffset: 120; }}
  .kc2-cgw {{ fill: none; stroke: {acc}; stroke-opacity: .45; stroke-width: {round(14*u, 2)}; stroke-linecap: round; stroke-dasharray: 120 2000; stroke-dashoffset: 120; }}
  .kc2-ph {{ fill: {acc}; opacity: .22; }}
  .kc2-pk {{ fill: {acc}; stroke: #fff; stroke-width: {round(2*u, 2)}; }}
  .kc2-pk.home {{ fill: #fff; stroke: {acc}; stroke-width: {round(3*u, 2)}; }}
  .kc2-pd {{ fill: #fff; }}
  .kc2-pk.home + .kc2-pd {{ fill: {acc}; }}
  .kc2-rg {{ fill: none; stroke: {acc}; stroke-width: {round(2*u, 2)}; opacity: 0; }}
  .kc2-ld {{ fill: none; stroke: rgba(255,255,255,.75); stroke-width: {max(1.5, round(2*u, 2))}; stroke-dasharray: 100; stroke-dashoffset: 100; }}
  .kc2-le {{ fill: #fff; opacity: 0; }}
  .kc2-lab {{ position: absolute; display: flex; align-items: center; gap: {round(10*u)}px; padding: 0 {round(20*u)}px 0 {round(14*u)}px; border-radius: 99px;
             background: rgba(12,17,28,.82); box-shadow: inset 0 0 0 1px rgba(255,255,255,.16), 0 {round(10*u)}px {round(26*u)}px rgba(0,0,0,.45);
             font-size: {round(30*u)}px; font-weight: 700; letter-spacing: -.01em; white-space: nowrap; opacity: 0; box-sizing: border-box; }}
  #panel.glass .kc2-lab {{ -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px); background: rgba(12,17,28,.6); }}
  .kc2-lab i {{ width: {round(12*u)}px; height: {round(12*u)}px; border-radius: 50%; background: {acc}; box-shadow: 0 0 {round(10*u)}px {acc}; }}
  .kc2-lab.home i {{ background: #fff; box-shadow: 0 0 0 {round(3*u)}px {acc}; }}
  .kc2-scrim {{ position: absolute; left: 0; right: 0; bottom: 0; pointer-events: none; opacity: 0; z-index: 3;
               background: linear-gradient(180deg, rgba(7,10,18,0) 0%, rgba(7,10,18,.72) 55%, rgba(7,10,18,.9) 100%); }}
  .kc2-cap {{ position: absolute; left: {round(34*u)}px; right: {round(34*u)}px; font-size: {round(58*u)}px; font-weight: 800; letter-spacing: -.03em;
             line-height: 1.02; z-index: 4; text-shadow: 0 2px {round(16*u)}px rgba(0,0,0,.5); }}
  .kc2-notes {{ position: absolute; left: {round(34*u)}px; right: {round(34*u)}px; bottom: {round(26*u)}px; display: flex; gap: {round(12*u)}px; z-index: 4; }}
  .kc2-note {{ flex: 1; min-width: 0; padding: {round(12*u)}px {round(16*u)}px; border-radius: {round(16*u)}px; background: rgba(255,255,255,.07);
              box-shadow: inset 0 0 0 1px rgba(255,255,255,.12); opacity: 0; }}
  .kc2-note b {{ display: block; font-size: {round(30*u)}px; font-weight: 750; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .kc2-note small {{ display: block; font-size: {round(28*u)}px; color: rgba(255,255,255,.62); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  /* faisceaux */
  .kc2-grid {{ position: absolute; inset: 0; opacity: 0; background-image: radial-gradient(rgba(255,255,255,.09) {max(1, round(1.2*u))}px, transparent {max(1, round(1.6*u))}px);
              background-size: {round(30*u)}px {round(30*u)}px; -webkit-mask-image: radial-gradient(70% 60% at 50% 55%, #000 0%, transparent 100%);
              mask-image: radial-gradient(70% 60% at 50% 55%, #000 0%, transparent 100%); }}
  .kc2-orb {{ fill: none; stroke: rgba(160,200,255,.14); stroke-width: {max(1, round(1.4*u, 2))}; stroke-dasharray: 6 14; opacity: 0; }}
  .kc2-orb.o1 {{ stroke-dasharray: 2 10; stroke: rgba(160,200,255,.22); }}
  .kc2-wr {{ fill: none; stroke: rgba(255,255,255,.14); stroke-width: {max(1.5, round(2*u, 2))}; stroke-dasharray: 1000; stroke-dashoffset: 1000; stroke-linecap: round; }}
  .kc2-wo {{ fill: none; stroke: {acc}; stroke-opacity: .32; stroke-width: {max(1.5, round(2.4*u, 2))}; opacity: 0; }}
  .kc2-bm {{ fill: none; stroke-width: {round(4*u, 2)}; stroke-linecap: round; }}
  .kc2-bmg {{ fill: none; stroke-width: {round(16*u, 2)}; stroke-linecap: round; opacity: .35; }}
  .kc2-s0 {{ stop-color: {acc}; stop-opacity: 0; }}
  .kc2-s1 {{ stop-color: {acc}; stop-opacity: .9; }}
  .kc2-s2 {{ stop-color: #fff; stop-opacity: 1; }}
  .kc2-s3 {{ stop-color: #fff; stop-opacity: 0; }}
  .kc2-node {{ position: absolute; opacity: 0; z-index: 2; }}
  .kc2-tile {{ position: absolute; inset: 0; border-radius: {round(32*u)}px; display: flex; align-items: center; justify-content: center;
              background: linear-gradient(160deg, #222c3f 0%, #121825 100%); box-shadow: inset 0 1px 0 rgba(255,255,255,.16), inset 0 0 0 1px rgba(255,255,255,.08),
              0 {round(14*u)}px {round(30*u)}px rgba(0,0,0,.45); }}
  .kc2-ico {{ width: 46%; height: 46%; color: #fff; display: block; }}
  .kc2-ico svg {{ display: block; }}
  .kc2-ini {{ font-size: {round(40*u)}px; font-weight: 800; letter-spacing: -.03em; color: #fff; }}
  .kc2-on {{ position: absolute; inset: -1px; border-radius: inherit; opacity: 0; pointer-events: none;
            box-shadow: inset 0 0 0 {max(2, round(2*u))}px {acc}, 0 0 {round(28*u)}px {acc}55; }}
  .kc2-dot {{ position: absolute; right: {round(-5*u)}px; top: {round(-5*u)}px; width: {round(22*u)}px; height: {round(22*u)}px; border-radius: 50%;
             background: {acc}; box-shadow: 0 0 0 {round(4*u)}px #0b101a; transform: scale(0); }}
  .kc2-tl {{ position: absolute; left: 50%; top: 100%; margin-top: {round(10*u)}px; transform: translateX(-50%); white-space: nowrap; font-size: {round(28*u)}px;
            font-weight: 650; color: rgba(255,255,255,.82); }}
  .kc2-hub {{ position: absolute; z-index: 3; }}
  .kc2-halo {{ position: absolute; inset: -60%; border-radius: 50%; opacity: 0; background: radial-gradient(closest-side, {acc}66 0%, {acc}22 45%, transparent 100%); }}
  .kc2-wave {{ position: absolute; inset: 4%; border-radius: 50%; border: {max(2, round(3*u))}px solid {acc}; opacity: 0; }}
  .kc2-core {{ position: absolute; inset: 0; border-radius: {round(56*u)}px; overflow: hidden; display: flex; align-items: center; justify-content: center;
              background: linear-gradient(160deg, #2a3550 0%, #121a2a 100%); opacity: 0;
              box-shadow: inset 0 1px 0 rgba(255,255,255,.22), inset 0 0 0 {max(2, round(2*u))}px {acc}aa, 0 0 {round(50*u)}px {acc}40, 0 {round(24*u)}px {round(50*u)}px rgba(0,0,0,.5); }}
  .kc2-cico {{ width: 44%; height: 44%; }}
  .kc2-cw {{ font-size: {round(38*u)}px; font-weight: 850; letter-spacing: -.03em; padding: 0 {round(12*u)}px; text-align: center; line-height: 1; }}
  .kc2-cini {{ font-size: {round(64*u)}px; color: {acc}; }}
  .kc2-csh {{ position: absolute; top: -20%; bottom: -20%; left: 0; width: 50%; transform: translateX(-160%) skewX(-18deg);
             background: linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.16), rgba(255,255,255,0)); }}
  .kc2-cl2 {{ position: absolute; left: 50%; top: 100%; margin-top: {round(14*u)}px; transform: translateX(-50%); white-space: nowrap; font-size: {round(30*u)}px;
             font-weight: 800; letter-spacing: -.02em; }}"""


TYPES = {"map": map_, "beam": beam}
