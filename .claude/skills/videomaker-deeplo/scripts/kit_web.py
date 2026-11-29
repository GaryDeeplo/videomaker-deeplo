"""KIT WEB « niveau création » : interfaces pilotées au curseur dans une fenêtre de navigateur crédible (onglets, barre
d'adresse, ombre en 3 couches). Même contrat que kit.py : toute la géométrie est calculée ici en Python (le curseur vise
des positions connues), la page ne joue que des tweens GSAP et un « pilote » unique par temps fort qui recalcule depuis le
temps la position du curseur (courbe de Bézier), le texte tapé (cadence irrégulière à graine fixe) et le caret. Rien
d'aléatoire dans la page, aucune animation CSS libre.

Pile : scène (perspective) > caméra (x, y, scale) > inclinaison (rotationX) > [fenêtre, curseur, ondes de clic] : le
curseur est dans le même repère que la fenêtre, il tombe juste même inclinée ou zoomée.

Types (JSON du temps fort, compatibles avec les anciens composants de panel.py) :
  {"type": "form", "word": "…", "url": "site.be/contact", "title": "Demande de devis",
   "fields": [{"label": "Prénom", "value": "Camille"}, …] (4 au plus), "button": "Envoyer", "done": "Envoyé"}
     flèche en arc -> survol, appui, anneau de focus -> frappe irrégulière -> coche par champ -> bouton : chargement puis
     succès -> la carte de confirmation naît du bouton (morphing) avec le récapitulatif des champs.
  {"type": "search", "word": "…", "query": "fleuriste lyon", "results": ["Fleurs & Co · 4,9 ★", "…"], "highlight": 0,
   "url": "google.com" (option), "suggestions": ["…"] (option, sinon les résultats)}
     clic dans la barre -> frappe ; les suggestions se filtrent à chaque lettre (FLIP) -> la bonne se surligne -> clic ->
     page de résultats, caméra qui se rapproche du résultat surligné.
  {"type": "todo", "word": "…", "title": "Aujourd'hui", "items": ["…", "…"] (8 au plus), "done": [0, 2, 3] (ordre des
   coches ; défaut : toutes), "url": "app.exemple.be" (option)}
     cases qui se cochent une à une en ressort, trait qui barre le texte, la tâche cochée glisse en bas (FLIP calculé),
     anneau de progression et compteur « 3/5 » qui roulent.
Contenu : uniquement les textes du JSON ; le reste de la page est une densité neutre (barres grises, pastilles).
"recherche" = alias de "search" : panel.nodes traite encore "search" dans sa propre branche avant kit.lookup ; tant que
cette branche ne cède pas la main au kit, "type": "recherche" donne la version niveau création.
Temps fort de moins de 2,4 s (cartes sur vidéo floutée) : version condensée (formulaire déjà rempli -> bouton, recherche
validée au clavier, une coche).
"""
import json
import random
import re
import unicodedata

from kit import ARROW, to_, tw

GREEN = "#1f9d57"
INK = "#17171a"

ICONS = {
    "back": '<path d="M15 5l-7 7 7 7"/>',
    "fwd": '<path d="M9 5l7 7-7 7"/>',
    "reload": '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3"/><path d="M19.5 4.5v4.6h-4.6"/>',
    "lock": '<rect x="5.5" y="10.5" width="13" height="10" rx="2.2"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/>',
    "search": '<circle cx="10.8" cy="10.8" r="6.6"/><path d="M20 20l-4.4-4.4"/>',
    "upleft": '<path d="M17 17L7.5 7.5M7 15V7h8"/>',
    "tick": '<path d="M5.5 12.6l4.3 4.2L18.8 7.6" pathLength="1"/>',
    "more": '<circle cx="12" cy="5.5" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="12" cy="18.5" r="1.3"/>',
    "clock": '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3 2"/>',
}


def ico(name, cls="kw-ic"):
    return f'<svg class="{cls}" viewBox="0 0 24 24">{ICONS[name]}</svg>'


def _hex(c):
    c = str(c).strip().lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (124, 227, 161)


def _rgba(c, a):
    r, g, b = _hex(c)
    return f"rgba({r},{g},{b},{a})"


def _mix(a, b, t):
    x, y = _hex(a), _hex(b)
    return "#" + "".join(f"{round(x[i] + (y[i] - x[i]) * t):02x}" for i in range(3))


def _lum(c):
    r, g, b = _hex(c)
    return 0.299 * r + 0.587 * g + 0.114 * b


def _norm(s):
    return "".join(ch for ch in unicodedata.normalize("NFD", str(s)) if unicodedata.category(ch) != "Mn").lower()


def _txt(it):
    return str(it.get("text", it.get("label", ""))) if isinstance(it, dict) else str(it)


def _js(v):
    return json.dumps(v, ensure_ascii=False).replace("</", "<\\/")


def _g(W, ph):
    """Échelle des mesures : celle de la largeur, réduite si le panneau est bas (cartes, paysage)."""
    return min(W / 1080, (ph * 0.86 - round(ph * 0.04)) / 787)


def _frame(W, ph):
    """Fenêtre de navigateur : jamais au-delà de ph * 0.86 (couture des sous-titres)."""
    g = _g(W, ph)
    top = round(ph * 0.04)
    CH = round(ph * 0.86 - top)
    CW = min(W - 2 * round(44 * W / 1080), round(CH * 1.5))
    return g, top, round((W - CW) / 2), CW, CH, round(112 * g)


def _split_url(url):
    url = re.sub(r"^https?://", "", str(url or "")).strip()
    if not url:
        return "", ""
    host, _, path = url.partition("/")
    return host, ("/" + path if path else "")


def _chrome(g, CW, title, url, esc, fav_letter="", url2=None):
    """Barre d'onglets (feux, onglet actif + un onglet neutre) et barre d'outils (navigation, adresse, profil)."""
    host, path = _split_url(url)
    if host:
        u0 = f'<span class="kw-u0">{ico("lock", "kw-lk")}<b>{esc(host)}</b><span>{esc(path)}</span></span>'
    else:
        u0 = f'<span class="kw-u0">{ico("search", "kw-lk")}<i class="kw-ub" style="width:{round(230 * g)}px"></i></span>'
    u1 = ""
    if url2 is not None:
        h2, p2 = url2
        u1 = f'<span class="kw-u1">{ico("lock" if h2 else "search", "kw-lk")}<b>{esc(h2)}</b><span>{esc(p2)}</span></span>'
    fl = esc((fav_letter or host[:1] or title[:1] or "·").upper())
    tw_ = round(min(330 * g, CW * 0.34))
    return (f'<div class="kw-tabs" data-layout-ignore><span class="kw-dots"><i></i><i></i><i></i></span>'
            f'<span class="kw-tab on" style="width:{tw_}px"><b class="kw-fav">{fl}</b><span class="kw-tt">{esc(title)}</span><i class="kw-x">×</i></span>'
            f'<span class="kw-tab" style="width:{round(tw_ * 0.62)}px"><b class="kw-fav n"></b><i class="kw-ub" style="width:{round(tw_ * 0.28)}px"></i></span>'
            f'<span class="kw-plus">+</span></div>'
            f'<div class="kw-tool" data-layout-ignore>{ico("back")}{ico("fwd")}{ico("reload")}<span class="kw-url">{u0}{u1}</span>'
            f'<span class="kw-ava"></span>{ico("more")}</div><div class="kw-load"></div>')


class Cur:
    """Curseur scénarisé : segments de Bézier quadratiques (arc naturel) entre des points connus de la fenêtre."""

    def __init__(self, start):
        self.pos, self.segs, self.clicks = start, [], []

    def move(self, p, t, dur, bend=0.16):
        (x0, y0), (x1, y1) = self.pos, p
        mx, my, dx, dy = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        # arc d'un droitier : le point de contrôle passe sous la droite (bombé vers le bas)
        cx, cy = mx - dy * bend, my + dx * bend
        self.segs.append([t, t + dur, x0, y0, cx, cy, x1, y1])
        self.pos = p
        return t + dur

    def click(self, t):
        self.clicks.append((t, self.pos))


def keytimes(text, t0, rate, rng):
    """Instants de chaque caractère : cadence irrégulière (graine fixe), espaces et ponctuation un peu plus lents."""
    out, t = [], t0
    for i, ch in enumerate(text):
        t += rate * rng.uniform(0.55, 1.5) * (1.45 if ch == " " else 1.0)
        if i and text[i - 1] in ",.@-" and rng.random() < 0.7:
            t += rate * 1.3
        out.append(round(t, 4))
    return out


class Shot:
    """Écriture des tweens sur l'horloge nominale x (secondes) compressée par k (temps fort court)."""

    def __init__(self, sid, s0, k, g):
        self.S, self.s0, self.k, self.g, self.js = f"#{sid}", s0, k, g, []
        self.kd = max(0.72, k)

    def T(self, x):
        return round(self.s0 + x * self.k, 3)

    def D(self, x):
        return round(x * self.kd, 3)

    def sc(self, sel):
        return ", ".join(f"{self.S} {p.strip()}" for p in sel.split(","))

    def tw(self, sel, frm, to, x, dur, ease="d.out", extra=""):
        self.js.append(tw(self.sc(sel), frm, f"{to}, duration: {self.D(dur)}, ease: '{ease}'{extra}", self.T(x)))

    def to(self, sel, to, x, dur, ease="d.out"):
        self.js.append(to_(self.sc(sel), f"{to}, duration: {self.D(dur)}, ease: '{ease}'", self.T(x)))

    def set(self, sel, props, x):
        self.js.append(f'  tl.set("{self.sc(sel)}", {{ {props} }}, {self.T(x)});')


def _cam(p, s, CW, CH, pull=0.4):
    """Caméra (origine 0 0) qui se rapproche du point p : il glisse vers le centre ; la fenêtre ne descend jamais sous
    son bas d'origine (rien sous ph * 0.86) et ne découvre jamais ses côtés."""
    px, py = p
    qx, qy = px + (CW / 2 - px) * pull, py + (CH * 0.45 - py) * pull
    x, y = qx - s * px, qy - s * py
    x = min(0.0, max(CW - s * CW, x))
    y = min(0.0, max(CH - s * CH, y))
    return f"x: {x:.1f}, y: {y:.1f}, scale: {s}"


def _driver(sh, sid, D, cur, hot, typing=(), carets=(), extra_init="", extra=""):
    """Pilote unique : curseur (Bézier + courbe d.inOut), textes tapés et carets, recalculés depuis le temps."""
    k = sh.k
    segs = [[round(a * k, 4), round(b_ * k, 4), round(x0 - hot[0], 1), round(y0 - hot[1], 1), round(cx - hot[0], 1), round(cy - hot[1], 1),
             round(x1 - hot[0], 1), round(y1 - hot[1], 1)] for a, b_, x0, y0, cx, cy, x1, y1 in cur.segs]
    ty = [[sel, txt, [round(t * k, 4) for t in times]] for sel, txt, times in typing]
    ca = [[sel, round(a * k, 4), round(b_ * k, 4), ti] for sel, a, b_, ti in carets]
    return (f'  (function () {{ var R = document.querySelector("#{sid}"), C = R.querySelector(".kw-cur"), '
            f'E = gsap.parseEase("d.inOut") || function (x) {{ return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; }}, '
            f'M = {_js(segs)}, K = {_js(ty)}, A = {_js(ca)}, o = {{ t: 0 }};'
            f' K.forEach(function (q) {{ q[3] = R.querySelector(q[0]); }}); A.forEach(function (q) {{ q[4] = R.querySelector(q[0]); }});'
            f' function N(s) {{ return s.normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase(); }} {extra_init}'
            f' function render(t) {{ var x = M.length ? M[0][2] : 0, y = M.length ? M[0][3] : 0;'
            f' for (var i = 0; i < M.length; i++) {{ var m = M[i]; if (t >= m[1]) {{ x = m[6]; y = m[7]; continue; }}'
            f' if (t >= m[0]) {{ var e = E((t - m[0]) / (m[1] - m[0])), a = 1 - e; x = a * a * m[2] + 2 * a * e * m[4] + e * e * m[6];'
            f' y = a * a * m[3] + 2 * a * e * m[5] + e * e * m[7]; }} break; }}'
            f' C.style.transform = "translate(" + x.toFixed(1) + "px," + y.toFixed(1) + "px)"; var n = [];'
            f' K.forEach(function (q, j) {{ var c = 0; while (c < q[2].length && q[2][c] <= t) c++; n[j] = c; if (q[3]) q[3].textContent = q[1].slice(0, c); }});'
            f' A.forEach(function (q) {{ var last = q[1]; for (var j = 0; j < q[3].length; j++) if (q[3][j] <= t) last = q[3][j];'
            f' var on = t >= q[1] && t < q[2] && (t - last < 0.42 || Math.floor((t - last) * 2.4) % 2 === 0); if (q[4]) q[4].style.opacity = on ? 1 : 0; }});'
            f' {extra} }}'
            f' tl.fromTo(o, {{ t: 0 }}, {{ t: {round(D, 3)}, duration: {round(D, 3)}, ease: "none", immediateRender: false,'
            f' onUpdate: function () {{ render(o.t); }} }}, {sh.s0}); }})();')


def _stage_html(sid, top, left, CW, CH, inner_win, cursor_extra=""):
    return (f'<div class="kw-stage" style="top:{top}px;left:{left}px;width:{CW}px;height:{CH}px"><div class="kw-cam">'
            f'<div class="kw-tilt" style="width:{CW}px;height:{CH}px"><div class="kw-win" style="width:{CW}px;height:{CH}px">{inner_win}'
            f'<div class="kw-sheen"></div></div>{cursor_extra}<div class="kw-cur"><div class="kw-arr">{ARROW}</div></div></div></div></div>')


def _ripples(cur):
    return "".join(f'<i class="kw-rip kw-rp{j}" style="left:{p[0]:.0f}px;top:{p[1]:.0f}px"></i>' for j, (_, p) in enumerate(cur.clicks))


def _common_in(sh, CW):
    """Acte 1 (établir) : la fenêtre se pose, inclinée, pendant que la caméra glisse déjà ; chrome en cascade."""
    sh.tw(".kw-tilt", "opacity: 0, rotationX: 16, y: 70, z: -220, scale: 0.93, transformPerspective: 1700, transformOrigin: '50% 100%'",
          "opacity: 1, rotationX: 5, y: 0, z: 0, scale: 1", 0.0, 0.6)
    sh.tw(".kw-cam", f"x: {round(CW * 0.018)}, y: 0, scale: 0.985", "x: 0, y: 0, scale: 1", 0.0, 1.1, "d.inOut")
    sh.tw(".kw-tabs > *, .kw-tool > *", "opacity: 0, y: 8", "opacity: 1, y: 0", 0.0, 0.32, extra=", stagger: 0.025")


def _press(sh, cur, j, x):
    """Appui : la flèche s'écrase un instant, une onde part du point visé."""
    sh.tw(".kw-arr", "scale: 1", "scale: 0.84", x, 0.07, "d.inOut", ", yoyo: true, repeat: 1")
    sh.tw(f".kw-rp{j}", "scale: 0.2, opacity: 0.6", "scale: 2.4, opacity: 0", x + 0.02, 0.5)


def _cursor_in(sh, x):
    sh.tw(".kw-cur", "opacity: 0", "opacity: 1", x, 0.14, "none")


def _breathe(sh, N, d, CW, CH, focus, s=1.03):
    """Acte 5 (respirer) : léger recul, l'inclinaison retombe à plat en ressort, dérive lente jusqu'à la fin."""
    sh.to(".kw-cam", _cam(focus, s, CW, CH, 0.3), N, 0.8, "d.inOut")
    sh.to(".kw-tilt", "rotationX: 0", N, 0.8, "d.pop")
    rest = round(d - (N * sh.k + 0.8), 2)
    if rest > 0.3:
        sh.js.append(tw(f"{sh.S} .kw-stage", "y: 0", f"y: {-round(10 * sh.g)}, duration: {rest}, ease: 'none'", sh.T(N) + 0.8))


SHORT = 2.4  # en dessous (cartes sur vidéo floutée : 1,5 s), version condensée de chaque chorégraphie


def _fit(build, d):
    """Chorégraphie resserrée si le temps fort est court (k >= 0.55, 0.5 en version condensée), jamais étirée."""
    N = build(1.0)[2]
    k = max(0.5 if d < SHORT else 0.55, min(1.0, (d - 0.55) / max(0.1, N)))
    return build(k)


# --------------------------------------------------------------------------------------------------------------- form
def form(b, sid, s0, d, W, ph, u, esc):
    fields = [f for f in b.get("fields", []) if isinstance(f, dict)][:4]
    title, button, done = str(b.get("title", "")), str(b.get("button", "Envoyer")), str(b.get("done", "Envoyé"))
    g, top, left, CW, CH, CHR = _frame(W, ph)
    VH, NAV = CH - CHR, round(70 * g)
    nf = len(fields)
    short = d < SHORT

    def met(s):
        m = {"pad": 40 * g * s, "th": (56 * g * s if title else 0), "sub": (34 * g * s if title else 0), "lab": 36 * g * s,
             "ih": 70 * g * s, "gap": 18 * g * s, "bt": 10 * g * s, "bh": 74 * g * s}
        m["fh"] = m["lab"] + m["ih"] + m["gap"]
        m["H"] = 2 * m["pad"] + m["th"] + m["sub"] + nf * m["fh"] + m["bt"] + m["bh"]
        return m
    avail = VH - NAV - 34 * g
    M = met(min(1.0, avail / met(1.0)["H"]))
    FW = round(min(CW - 110 * g, 720 * g))
    fx, fy = round((CW - FW) / 2), round(NAV + max(16 * g, (avail - M["H"]) * 0.45 + 12 * g))
    FH = round(M["H"])
    pad = M["pad"]
    iw = FW - 2 * pad
    yy = pad + M["th"] + M["sub"]
    inp = [(pad, yy + j * M["fh"] + M["lab"]) for j in range(nf)]  # coins des champs dans la carte
    bx, by, bw, bh = pad, yy + nf * M["fh"] + M["bt"], iw, M["bh"]
    W_ = lambda x, y: (fx + x, CHR + fy + y)  # noqa: E731  carte -> fenêtre
    # carte de confirmation (taille finale), centrée dans la carte du formulaire
    rh = round(48 * g)
    cw_, chh = round(FW - 2 * pad * 0.7), round(40 * g + 96 * g + 22 * g + 56 * g + 22 * g + nf * rh + 34 * g)
    chh = min(chh, FH - round(16 * g))
    cx_, cy_ = 0, 0  # la confirmation remplit la carte du formulaire (pas de carte dans la carte)
    hot = (44 * g * 4 / 24, 44 * g * 2.5 / 24)

    def build(k):
        rng = random.Random(f"{sid}-form")
        sh = Shot(sid, s0, k, g)
        _common_in(sh, CW)
        sh.tw(".kw-pnav > *", "opacity: 0, y: 10", "opacity: 1, y: 0", 0.16, 0.35, extra=", stagger: 0.03")
        sh.tw(".kw-fcard", "opacity: 0, y: 26, scale: 0.97", "opacity: 1, y: 0, scale: 1", 0.18, 0.55)
        sh.tw(".kw-fin > *", "opacity: 0, y: 14", "opacity: 1, y: 0", 0.28, 0.4, extra=", stagger: 0.035")
        cur = Cur((CW + 90 * g, CH + 70 * g))
        _cursor_in(sh, 0.4 if short else 0.55)
        t, typing, carets = (0.4 if short else 0.55), [], []
        for j, f in enumerate([] if short else fields):  # condensé : champs déjà remplis, on va droit au bouton
            ix, iy = W_(*inp[j])
            p = (ix + iw * rng.uniform(0.34, 0.62), iy + M["ih"] * 0.56)
            ta = cur.move(p, t, 0.52 if j == 0 else 0.36, 0.16 if j == 0 else 0.22)
            sh.to(".kw-cam", _cam((ix + iw / 2, iy + M["ih"] / 2), 1.05, CW, CH), ta - 0.32, 0.8, "d.inOut")
            sh.to(f".kw-i{j}", "borderColor: '#bdbdc2', backgroundColor: '#fbfbfa'", ta - 0.14, 0.14)  # survol
            cur.click(ta + 0.02)
            _press(sh, cur, len(cur.clicks) - 1, ta + 0.02)
            sh.to(f".kw-i{j}", "backgroundColor: '#ffffff'", ta + 0.08, 0.2)
            sh.tw(f".kw-i{j} .kw-fr", "opacity: 0, scale: 1.04", "opacity: 1, scale: 1", ta + 0.08, 0.28)
            val = str(f.get("value", ""))
            rate = min(0.062, 0.85 / max(1, len(val)))
            ks = keytimes(val, ta + 0.18, rate, rng)
            te = ks[-1] if ks else ta + 0.25
            typing.append((f".kw-i{j} .kw-q", val, ks))
            carets.append((f".kw-i{j} .kw-k", ta + 0.1, te + 0.14, ks))
            sh.tw(f".kw-i{j} .kw-ok", "scale: 0, rotation: -40", "scale: 1, rotation: 0", te + 0.1, 0.42, "d.pop")
            sh.to(f".kw-i{j}", "borderColor: '#cfe6d8'", te + 0.14, 0.25)
            sh.to(f".kw-i{j} .kw-fr", "opacity: 0", te + 0.14, 0.25)
            t = te + 0.16
        # bouton : survol, appui, chargement, succès
        p = (W_(bx, by)[0] + bw * rng.uniform(0.48, 0.6), W_(bx, by)[1] + bh * 0.56)
        ta = cur.move(p, t, 0.5 if short else 0.4, 0.2)
        sh.to(".kw-cam", _cam((W_(bx, by)[0] + bw / 2, W_(bx, by)[1] + bh / 2), 1.05, CW, CH), ta - 0.3, 0.8, "d.inOut")
        sh.to(".kw-btn", f"y: {-round(2 * g)}, backgroundColor: '#2a2a30', boxShadow: '0 {round(12 * g)}px {round(26 * g)}px rgba(0,0,0,.22)'", ta - 0.14, 0.16)
        cur.click(ta + 0.02)
        _press(sh, cur, len(cur.clicks) - 1, ta + 0.02)
        sh.tw(".kw-btn", "scale: 1", "scale: 0.97", ta + 0.02, 0.08, "d.inOut", ", yoyo: true, repeat: 1")
        sh.to(".kw-bl", "opacity: 0, y: -10", ta + 0.12, 0.18, "d.in")
        sh.tw(".kw-spin", "opacity: 0, scale: 0.6", "opacity: 1, scale: 1", ta + 0.16, 0.22)
        sh.tw(".kw-spin", "rotation: 0", "rotation: 540", ta + 0.16, 0.75, "none")
        ts = ta + 0.74
        sh.to(".kw-btn", f"y: 0, backgroundColor: '{GREEN}', boxShadow: '0 {round(10 * g)}px {round(24 * g)}px {_rgba(GREEN, .35)}'", ts, 0.28)
        sh.to(".kw-spin", "opacity: 0, scale: 0.5", ts, 0.14, "d.in")
        sh.tw(".kw-bd", "opacity: 0, y: 14, scale: 0.9", "opacity: 1, y: 0, scale: 1", ts + 0.04, 0.4, "d.pop")
        cur.move((p[0] + 170 * g, p[1] + 150 * g), ta + 0.34, 0.6, 0.1)
        sh.to(".kw-cur", "opacity: 0", ta + 0.62, 0.3, "d.in")
        # 4. payoff : la carte de confirmation naît du bouton (morphing), récapitulatif réel des champs
        tm = ts + 0.38
        sh.to(".kw-fin", "opacity: 0, y: -8, scale: 0.985", tm - 0.04, 0.18, "d.in")
        sh.set(".kw-fin", "visibility: 'hidden'", tm + 0.16)
        sh.tw(".kw-conf", f"left: {bx:.0f}, top: {by:.0f}, width: {bw:.0f}, height: {bh:.0f}, borderRadius: {round(bh / 2)}, "
                          f"backgroundColor: '{GREEN}', opacity: 1",
              f"left: 0, top: 0, width: {FW}, height: {FH}, borderRadius: {round(26 * g)}, opacity: 1",
              tm, 0.6, "d.inOut")
        sh.tw(".kw-conf", f"backgroundColor: '{GREEN}'", "backgroundColor: '#ffffff'", tm + 0.08, 0.3, "d.out")
        sh.tw(".kw-fcard", "scale: 1", "scale: 1.018", tm + 0.5, 0.16, "d.inOut", ", yoyo: true, repeat: 1")
        sh.tw(".kw-cbig", "scale: 0.3, opacity: 0", "scale: 1, opacity: 1", tm + 0.3, 0.5, "d.pop")
        sh.tw(".kw-cbig path", "strokeDashoffset: 1", "strokeDashoffset: 0", tm + 0.4, 0.36, "d.inOut")
        sh.tw(".kw-cbig", "boxShadow: '0 0 0 0px rgba(31,157,87,.35)'", f"boxShadow: '0 0 0 {round(22 * g)}px rgba(31,157,87,0)'", tm + 0.5, 0.7)
        sh.tw(".kw-cin > :not(.kw-cbig)", "opacity: 0, y: 16", "opacity: 1, y: 0", tm + 0.42, 0.42, extra=", stagger: 0.06")
        sh.to(".kw-cam", _cam(W_(FW / 2, FH / 2), 1.07, CW, CH), tm + 0.1, 0.95, "d.inOut")
        sh.tw(".kw-sheen", "xPercent: -160", "xPercent: 160", tm + 0.85, 0.9, "d.inOut")
        N = tm + 1.45
        _breathe(sh, N, d, CW, CH, W_(FW / 2, FH / 2))
        sh.js.insert(0, _driver(sh, sid, d, cur, hot, typing, carets))
        return sh.js, cur, N

    js, cur, _ = _fit(build, d)
    rows = ""
    for j, f in enumerate(fields):
        lx, ly = inp[j][0], inp[j][1] - M["lab"]
        rows += (f'<label class="kw-lab" style="left:{lx:.0f}px;top:{ly:.0f}px">{esc(f.get("label", ""))}</label>'
                 f'<div class="kw-inp kw-i{j}{" kw-ok1" if short else ""}" style="left:{inp[j][0]:.0f}px;top:{inp[j][1]:.0f}px;width:{iw:.0f}px;height:{M["ih"]:.0f}px">'
                 f'<span class="kw-q">{esc(f.get("value", "")) if short else ""}</span><i class="kw-k"></i><span class="kw-ok">{ico("tick")}</span><i class="kw-fr"></i></div>')
    head = ""
    if title:
        head = (f'<div class="kw-ftitle" style="left:{pad:.0f}px;top:{pad - 6 * g:.0f}px">{esc(title)}</div>'
                f'<div class="kw-fsub" style="left:{pad:.0f}px;top:{pad + M["th"]:.0f}px"><i style="width:{round(iw * 0.62)}px"></i>'
                f'<i style="width:{round(iw * 0.36)}px"></i></div>')
    recap = "".join(f'<div class="kw-crow"><span>{esc(f.get("label", ""))}</span><b>{esc(f.get("value", ""))}</b></div>' for f in fields)
    conf = (f'<div class="kw-conf" style="left:{bx:.0f}px;top:{by:.0f}px;width:{bw:.0f}px;height:{bh:.0f}px">'
            f'<div class="kw-cin" style="width:{cw_}px;height:{chh}px"><span class="kw-cbig">{ico("tick")}</span>'
            f'<div class="kw-cdone">{esc(done)}</div>' + (f'<div class="kw-ctitle">{esc(title)}</div>' if title else "")
            + f'<div class="kw-crec">{recap}</div></div></div>')
    page = (f'<div class="kw-vp kw-pg" style="top:{CHR}px;height:{VH}px">'
            f'<div class="kw-pnav" style="height:{NAV}px"><i class="kw-logo"></i><i class="kw-nb" style="width:{round(120 * g)}px"></i>'
            f'<span class="kw-sp"></span><i class="kw-nb" style="width:{round(64 * g)}px"></i><i class="kw-nb" style="width:{round(80 * g)}px"></i>'
            f'<i class="kw-nb" style="width:{round(58 * g)}px"></i><i class="kw-npill"></i></div>'
            f'<div class="kw-fcard" style="left:{fx}px;top:{fy}px;width:{FW}px;height:{FH}px"><div class="kw-fin" data-layout-allow-occlusion>{head}{rows}'
            f'<div class="kw-btn" style="left:{bx:.0f}px;top:{by:.0f}px;width:{bw:.0f}px;height:{bh:.0f}px;border-radius:{round(bh / 2)}px">'
            f'<span class="kw-bl">{esc(button)}</span><svg class="kw-spin" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/></svg>'
            f'<span class="kw-bd">{ico("tick")}{esc(done)}</span></div></div>{conf}</div></div>')
    win = _chrome(g, CW, title or _split_url(b.get("url"))[0], b.get("url", ""), esc) + page
    return _stage_html(sid, top, left, CW, CH, win, _ripples(cur)), js


# ------------------------------------------------------------------------------------------------------------- search
def search(b, sid, s0, d, W, ph, u, esc):
    q = str(b.get("query", "")).strip() or "recherche"
    res = [_txt(r) for r in b.get("results", []) if _txt(r).strip()][:4]
    hi = int(b.get("highlight", 0)) if res else -1
    hi = hi if 0 <= hi < len(res) else 0
    cand = [q]
    for x in [_txt(s) for s in b.get("suggestions", [])] + res:
        if x.strip() and _norm(x) not in [_norm(c) for c in cand]:
            cand.append(x)
    cand = cand[:5]
    g, top, left, CW, CH, CHR = _frame(W, ph)
    VH = CH - CHR
    short = d < SHORT
    host, path = _split_url(b.get("url", ""))
    url2 = (host, "/search?q=" + q.replace(" ", "+")) if host else ("", q)
    # géométrie de l'accueil
    BW, BH = round(min(CW * 0.8, 820 * g)), round(84 * g)
    bx, by = round((CW - BW) / 2), round(VH * 0.25)
    RH, DP = round(64 * g), round(10 * g)
    dy0 = by + BH + round(10 * g)
    # page de résultats
    RT, RRH = round(150 * g), round(min(122 * g, (VH - 160 * g) / max(3, len(res) or 3)))
    hot = (44 * g * 4 / 24, 44 * g * 2.5 / 24)

    def vis_at(n):
        tq = _norm(q[:n])
        return [j for j, c in enumerate(cand) if j == 0 or tq in _norm(c)]

    def build(k):
        rng = random.Random(f"{sid}-search")
        sh = Shot(sid, s0, k, g)
        _common_in(sh, CW)
        sh.tw(".kw-glyph", "opacity: 0, scale: 0.5, rotation: -20", "opacity: 1, scale: 1, rotation: 0", 0.2, 0.55, "d.pop")
        sh.tw(".kw-sbox", "opacity: 0, scaleX: 0.86", "opacity: 1, scaleX: 1", 0.24, 0.55)
        sh.tw(".kw-chips > *, .kw-tile", "opacity: 0, y: 12", "opacity: 1, y: 0", 0.34, 0.35, extra=", stagger: 0.04")
        cur = Cur((CW + 80 * g, CH + 60 * g))
        t0 = 0.32 if short else 0.5
        _cursor_in(sh, t0)
        p = (bx + BW * rng.uniform(0.3, 0.42), CHR + by + BH * 0.55)
        ta = cur.move(p, t0, 0.36 if short else 0.52, 0.18)
        sh.to(".kw-cam", _cam((bx + BW / 2, CHR + by + BH * 2.2), 1.05, CW, CH), ta - 0.3, 0.9, "d.inOut")
        sh.to(".kw-sbox", f"boxShadow: '0 {round(10 * g)}px {round(30 * g)}px rgba(0,0,0,.14)', borderColor: '#d0d0d4'", ta - 0.16, 0.16)
        cur.click(ta + 0.02)
        _press(sh, cur, 0, ta + 0.02)
        sh.tw(".kw-sbox .kw-fr", "opacity: 0, scale: 1.03", "opacity: 1, scale: 1", ta + 0.08, 0.28)
        ks = keytimes(q, ta + 0.2, min(0.04 if short else 0.068, (0.55 if short else 1.05) / max(1, len(q))), rng)
        te = ks[-1]
        # menu : s'ouvre à la première lettre, puis se filtre à chaque lettre (positions recalculées, FLIP)
        prev = None
        for n in range(1, len(q) + 1):
            v, tk = vis_at(n), ks[n - 1]
            if prev is None:
                sh.tw(".kw-dd", "opacity: 0", "opacity: 1", tk, 0.1, "none")
                sh.tw(".kw-dd", "height: 0", f"height: {len(v) * RH + 2 * DP}", tk, 0.34)
                for slot, j in enumerate(v):
                    sh.set(f".kw-s{j}", f"y: {slot * RH}", tk)
                    sh.tw(f".kw-s{j}", "opacity: 0, x: -10", "opacity: 1, x: 0", tk + 0.03 * slot, 0.26)
            elif v != prev:
                for j in prev:
                    if j not in v:
                        sh.to(f".kw-s{j}", "opacity: 0, scale: 0.97", tk, 0.16, "d.in")
                for slot, j in enumerate(v):
                    if prev.index(j) != slot:
                        sh.to(f".kw-s{j}", f"y: {slot * RH}", tk + 0.04, 0.3, "d.out")
                sh.to(".kw-dd", f"height: {len(v) * RH + 2 * DP}", tk + 0.02, 0.32, "d.out")
            prev = v
        # la bonne suggestion se surligne, la flèche descend dessus, clic
        sh.tw(".kw-hl", "opacity: 0, scaleX: 0.96", "opacity: 1, scaleX: 1", te + 0.12, 0.22)
        if short:  # condensé : validation au clavier (Entrée), la flèche ne redescend pas
            ta2 = te + 0.08
        else:
            p2 = (bx + BW * rng.uniform(0.36, 0.5), CHR + dy0 + DP + RH * 0.55)
            ta2 = cur.move(p2, te + 0.06, 0.36, 0.12)
            cur.click(ta2 + 0.03)
            _press(sh, cur, 1, ta2 + 0.03)
        sh.tw(".kw-hl", "scale: 1", "scale: 0.985", ta2 + 0.03, 0.08, "d.inOut", ", yoyo: true, repeat: 1")
        # transition : la page de résultats s'ouvre, la barre de chargement file, l'adresse change
        tt = ta2 + 0.16
        sh.tw(".kw-load", "scaleX: 0, opacity: 1", "scaleX: 1, opacity: 1", tt, 0.55, "d.inOut")
        sh.to(".kw-load", "opacity: 0", tt + 0.55, 0.2)
        sh.to(".kw-dd", "opacity: 0, y: -8", tt, 0.18, "d.in")
        sh.to(".kw-home", "opacity: 0, scale: 0.97, y: -20", tt + 0.04, 0.3, "d.in")
        sh.to(".kw-u0", "opacity: 0", tt + 0.1, 0.12)
        sh.tw(".kw-u1", "opacity: 0, x: -6", "opacity: 1, x: 0", tt + 0.2, 0.25)
        tr = tt + 0.3
        sh.tw(".kw-results", "opacity: 0, y: 36", "opacity: 1, y: 0", tr, 0.5)
        sh.tw(".kw-rhead > *", "opacity: 0, y: 10", "opacity: 1, y: 0", tr + 0.02, 0.35, extra=", stagger: 0.04")
        sh.tw(".kw-rrow", "opacity: 0, y: 30", "opacity: 1, y: 0", tr + 0.12, 0.45, extra=", stagger: 0.08")
        # 4. payoff : la caméra se rapproche du résultat surligné, qui se soulève ; la flèche le survole
        ry = CHR + RT + max(0, hi) * RRH
        th = tr + 0.5
        sh.to(".kw-cam", _cam((CW * 0.42, ry + RRH * 0.45), 1.12, CW, CH, 0.55), th - 0.1, 1.0, "d.inOut")
        sh.tw(".kw-rrow.hi", "scale: 1, boxShadow: '0 0px 0px rgba(0,0,0,0)'",
              f"scale: 1.025, boxShadow: '0 {round(22 * g)}px {round(46 * g)}px rgba(0,0,0,.16)'", th + 0.12, 0.5, "d.pop")
        sh.tw(".kw-rrow.hi .kw-fr", "opacity: 0, scale: 1.03", "opacity: 1, scale: 1", th + 0.12, 0.4)
        sh.tw(".kw-rrow.hi .kw-rbar", "scaleY: 0", "scaleY: 1", th + 0.2, 0.4, "d.pop")
        sh.to(".kw-rrow:not(.hi)", "opacity: 0.45", th + 0.3, 0.4)
        p3 = (round(28 * g) + 190 * g + rng.uniform(0, 60) * g, ry + RRH * 0.42)
        cur.move(p3, tt + 0.1, 0.7, -0.14)
        sh.to(".kw-cur", "opacity: 0", th + 0.9, 0.3, "d.in")
        sh.tw(".kw-sheen", "xPercent: -160", "xPercent: 160", th + 0.45, 0.9, "d.inOut")
        N = th + 1.25
        _breathe(sh, N, d, CW, CH, (CW * 0.42, ry + RRH * 0.45), 1.08)
        typing = [(".kw-sbox .kw-q", q, ks)]
        carets = [(".kw-sbox .kw-k", ta + 0.1, tt, ks)]
        init = (f' var SQ = {_js(q)}, SR = []; R.querySelectorAll(".kw-sg").forEach(function (r) {{'
                f' SR.push([r.querySelector(".a"), r.querySelector(".b"), r.querySelector(".c"), r.dataset.t, r.classList.contains("kq")]); }});')
        extra = (' var c = n[0] || 0, ty = SQ.slice(0, c), nt = N(ty); SR.forEach(function (r) { if (!r[0]) return;'
                 ' if (r[4]) { r[0].textContent = ty; r[1].textContent = SQ.slice(c); r[2].textContent = ""; return; }'
                 ' var i = c ? N(r[3]).indexOf(nt) : -1; if (i < 0) { r[0].textContent = r[3]; r[1].textContent = ""; r[2].textContent = ""; }'
                 ' else { r[0].textContent = r[3].slice(0, i); r[1].textContent = r[3].slice(i, i + ty.length); r[2].textContent = r[3].slice(i + ty.length); } });')
        sh.js.insert(0, _driver(sh, sid, d, cur, hot, typing, carets, init, extra))
        return sh.js, cur, N

    js, cur, _ = _fit(build, d)
    sug = "".join(f'<div class="kw-sg kw-s{j}{" kq" if j == 0 else ""}" data-layout-allow-occlusion data-t="{esc(c)}" style="top:{DP}px;height:{RH}px">'
                  f'{ico("search" if j == 0 else "clock")}<span class="kw-st"><span class="a">{esc(c if j else "")}</span><b class="b">{esc(c if j == 0 else "")}</b>'
                  f'<span class="c"></span></span>{ico("upleft", "kw-ic kw-ul")}</div>' for j, c in enumerate(cand))
    chips = "".join(f'<i style="width:{round(w * g)}px"></i>' for w in (150, 118, 176, 132))
    TS = round(min(118 * g, (BW - 3 * 26 * g) / 4))
    tiles = "".join(f'<span class="kw-tile" style="width:{TS}px"><i class="t{j}" style="width:{round(TS * 0.5)}px;height:{round(TS * 0.5)}px"></i>'
                    f'<b style="width:{round(TS * (0.5 + 0.1 * (j % 2)))}px"></b></span>' for j in range(4))
    home = (f'<div class="kw-home"><div class="kw-glyph" style="left:{round(CW / 2 - 46 * g)}px;top:{round(by - 128 * g)}px">{ico("search")}</div>'
            f'<div class="kw-sbox" style="left:{bx}px;top:{by}px;width:{BW}px;height:{BH}px">{ico("search")}<span class="kw-q"></span><i class="kw-k"></i><i class="kw-fr"></i></div>'
            f'<div class="kw-chips" style="top:{by + BH + round(34 * g)}px">{chips}</div>'
            f'<div class="kw-tiles" data-layout-ignore style="top:{by + BH + round(130 * g)}px">{tiles}</div>'
            f'<div class="kw-dd" style="left:{bx}px;top:{dy0}px;width:{BW}px;height:0">'
            f'<div class="kw-hl" style="top:{DP}px;height:{RH}px"></div>{sug}</div></div>')
    rr = ""
    for j in range(max(3, len(res)) if res else 3):
        t_ = res[j] if j < len(res) else ""
        body = (f'<div class="kw-rt">{esc(t_)}</div>' if t_ else f'<i class="kw-rd" style="width:58%;height:{round(22 * g)}px"></i>')
        rr += (f'<div class="kw-rrow{" hi" if j == hi else ""}" style="top:{RT + j * RRH}px;height:{RRH - round(14 * g)}px">'
               f'<i class="kw-rbar"></i>{'<i class="kw-fr"></i>' if j == hi else ''}<span class="kw-rurl"><i></i><b style="width:{round((150 + 40 * (j % 3)) * g)}px"></b></span>{body}'
               f'<i class="kw-rd" style="width:{88 - 9 * (j % 3)}%"></i><i class="kw-rd" style="width:{61 + 7 * (j % 2)}%"></i></div>')
    results = (f'<div class="kw-results"><div class="kw-rhead"><div class="kw-rbox">{ico("search")}<span>{esc(q)}</span></div>'
               f'<div class="kw-rtabs"><i class="on" style="width:{round(70 * g)}px"></i><i style="width:{round(84 * g)}px"></i>'
               f'<i style="width:{round(62 * g)}px"></i><i style="width:{round(76 * g)}px"></i></div></div>{rr}</div>')
    page = f'<div class="kw-vp" style="top:{CHR}px;height:{VH}px">{home}{results}</div>'
    win = _chrome(g, CW, q, b.get("url", ""), esc, url2=url2) + page
    return _stage_html(sid, top, left, CW, CH, win, _ripples(cur)), js


# --------------------------------------------------------------------------------------------------------------- todo
def todo(b, sid, s0, d, W, ph, u, esc):
    items = [_txt(x) for x in b.get("items", []) if _txt(x).strip()][:8]
    n = len(items)
    dn = b.get("done")
    if isinstance(dn, int):
        order = list(range(min(n, dn)))
    elif isinstance(dn, list):
        order = []
        for x in dn:
            if isinstance(x, int) and 0 <= x < n and x not in order:
                order.append(x)
    else:
        order = list(range(n))
    title = str(b.get("title", ""))
    g, top, left, CW, CH, CHR = _frame(W, ph)
    VH = CH - CHR
    SW = round(min(236 * g, CW * 0.24))
    MW = CW - SW
    HH = round(118 * g)
    RH = round(max(58 * g, min(92 * g, (VH - HH - 24 * g) / max(1, n))))
    CH = min(CH, round(CHR + HH + n * RH + 34 * g))  # fenêtre à la hauteur du contenu
    VH = CH - CHR
    mx = round(34 * g)
    BX = 30 * g  # taille de la case
    SK = max(2, round(2.6 * g))  # épaisseur du trait qui barre
    hot = (44 * g * 4 / 24, 44 * g * 2.5 / 24)
    ring_r = round(30 * g)
    total = n

    # nombre de coches qui tiennent dans le temps fort (cycle de 0,87 s nominal, compressible à 0,55)
    max_ck = max(1, int(((d - 0.55) / 0.55 - 2.2) / 0.87))
    order = order[:max_ck]

    def slot_y(slot):
        return HH + slot * RH

    def build(k):
        rng = random.Random(f"{sid}-todo")
        sh = Shot(sid, s0, k, g)
        _common_in(sh, CW)
        sh.tw(".kw-side > *", "opacity: 0, x: -12", "opacity: 1, x: 0", 0.16, 0.35, extra=", stagger: 0.03")
        sh.tw(".kw-th", "opacity: 0, y: 14", "opacity: 1, y: 0", 0.18, 0.45)
        sh.tw(".kw-prog", "opacity: 0, scale: 0.7", "opacity: 1, scale: 1", 0.28, 0.5, "d.pop")
        sh.js.append(f'  document.querySelectorAll("{sh.S} .kw-row").forEach(function (r, i) {{ tl.fromTo(r, {{ opacity: 0, x: 18 }}, '
                     f'{{ opacity: 1, x: 0, duration: {sh.D(0.36)}, ease: "d.out", immediateRender: false }}, {sh.T(0.3)} + i * {round(0.05 * k, 4)}); }});')
        cur = Cur((CW + 80 * g, CH + 60 * g))
        _cursor_in(sh, 0.58)
        slots = list(range(n))  # slots[row] = position actuelle
        line = list(range(n))   # ordre affiché
        t = 0.58
        for c, i in enumerate(order):
            bxp = SW + mx + BX / 2
            byp = CHR + slot_y(slots[i]) + RH / 2
            p = (bxp + rng.uniform(-3, 4) * g, byp + rng.uniform(-2, 3) * g)
            ta = cur.move(p, t, 0.5 if c == 0 else 0.42, 0.18 if c == 0 else (0.22 if c % 2 else -0.18))
            if c == 0:
                sh.to(".kw-cam", _cam((SW + MW * 0.45, CHR + HH + RH * min(n, 5) / 2), 1.04, CW, CH), ta - 0.4, 0.9, "d.inOut")
            sh.to(f".kw-t{i}", "backgroundColor: '#f7f7f5'", ta - 0.14, 0.14)
            sh.to(f".kw-t{i} .kw-box", f"borderColor: '#8c8c94', scale: 1.08", ta - 0.12, 0.14)
            cur.click(ta + 0.03)
            _press(sh, cur, c, ta + 0.03)
            # coche en ressort, trait qui barre, texte qui passe en gris
            sh.to(f".kw-t{i} .kw-box", "scale: 1, borderColor: 'rgba(0,0,0,0)'", ta + 0.08, 0.42, "d.pop")
            sh.tw(f".kw-t{i} .kw-fill", "scale: 0", "scale: 1", ta + 0.07, 0.5, "d.pop")
            sh.tw(f".kw-t{i} .kw-box path", "strokeDashoffset: 1", "strokeDashoffset: 0", ta + 0.14, 0.26, "d.inOut")
            sh.tw(f".kw-t{i} .kw-tx span", f"backgroundSize: '0% {SK}px'", f"backgroundSize: '100% {SK}px'", ta + 0.16, 0.34, "d.inOut")
            sh.to(f".kw-t{i} .kw-tx", "color: '#a2a2a9'", ta + 0.2, 0.3)
            # anneau et compteur
            done_n = c + 1
            sh.to(".kw-ring .kw-arc", f"strokeDashoffset: {round(100 - 100 * done_n / max(1, total), 2)}", ta + 0.12, 0.55, "d.out")
            sh.to(".kw-cnt .kw-rc", f"yPercent: {-10 * done_n}", ta + 0.12, 0.55, "d.pop")
            sh.tw(".kw-prog", "scale: 1", "scale: 1.06", ta + 0.12, 0.12, "d.inOut", ", yoyo: true, repeat: 1")
            # la tâche cochée glisse en bas (FLIP calculé ici)
            line.remove(i)
            line.insert(len(line) - c, i)  # en tête des tâches faites, sous celles qui restent
            tf = ta + 0.42
            sh.set(f".kw-t{i}", "zIndex: 3", tf)
            for slot, r_ in enumerate(line):
                if slots[r_] != slot:
                    dy = (slot - r_) * RH
                    if r_ == i:  # la tâche se soulève (opaque, ombre) et passe par-dessus les autres
                        sh.to(f".kw-t{r_}", f"y: {dy:.0f}", tf, 0.5, "d.inOut")
                        sh.to(f".kw-t{r_}", "backgroundColor: 'rgba(255,255,255,1)'", tf, 0.12, "none")
                        sh.to(f".kw-t{r_}", "backgroundColor: 'rgba(255,255,255,0)'", tf + 0.5, 0.2)
                        sh.tw(f".kw-t{r_}", "scale: 1, boxShadow: '0 0 0 rgba(0,0,0,0)'",
                              f"scale: 1.025, boxShadow: '0 {round(14 * g)}px {round(30 * g)}px rgba(0,0,0,.14)'", tf, 0.25, "d.out",
                              ", yoyo: true, repeat: 1")
                    else:
                        sh.to(f".kw-t{r_}", f"y: {dy:.0f}", tf + 0.04 + 0.02 * slot, 0.42, "d.out")
                    slots[r_] = slot
            sh.set(f".kw-t{i}", "zIndex: 1", tf + 0.52)
            t = ta + 0.45
        tl_ = t + 0.42  # fin de la dernière coche
        allok = len(order) == total and total > 0
        # 4. payoff : anneau complet (ou pas), pulsation, reflet, la caméra va chercher l'anneau
        px_, py_ = SW + MW - mx - ring_r - round(70 * g), CHR + HH / 2
        sh.to(".kw-cur", "opacity: 0", tl_ - 0.1, 0.3, "d.in")
        cur.move((cur.pos[0] + 140 * g, cur.pos[1] + 90 * g), tl_ - 0.25, 0.6, 0.1)
        sh.to(".kw-cam", _cam((px_ - 120 * g, py_ + 80 * g), 1.08, CW, CH, 0.5), tl_ - 0.1, 0.9, "d.inOut")
        if allok:
            sh.to(".kw-ring .kw-arc", f"stroke: '{GREEN}'", tl_, 0.3)
            sh.tw(".kw-rok", "scale: 0, rotation: -30", "scale: 1, rotation: 0", tl_ + 0.05, 0.5, "d.pop")
            sh.tw(".kw-ring", "boxShadow: '0 0 0 0px rgba(31,157,87,.35)'", f"boxShadow: '0 0 0 {round(20 * g)}px rgba(31,157,87,0)'", tl_ + 0.05, 0.7)
        sh.tw(".kw-prog", "scale: 1", "scale: 1.12", tl_, 0.18, "d.inOut", ", yoyo: true, repeat: 1")
        sh.tw(".kw-sheen", "xPercent: -160", "xPercent: 160", tl_ + 0.15, 0.9, "d.inOut")
        N = tl_ + 1.1
        _breathe(sh, N, d, CW, CH, (SW + MW / 2, CHR + VH / 2), 1.03)
        sh.js.insert(0, _driver(sh, sid, d, cur, hot))
        return sh.js, cur, N

    js, cur, _ = _fit(build, d)
    rows = ""
    for j, it in enumerate(items):
        rows += (f'<div class="kw-row kw-t{j}" data-layout-allow-overlap data-layout-allow-occlusion style="top:{slot_y(j)}px;height:{RH}px">'
                 f'<span class="kw-box"><i class="kw-fill"></i>{ico("tick")}</span><span class="kw-tx"><span>{esc(it)}</span></span>'
                 f'<span class="kw-meta"><i style="width:{round((44 + 22 * ((j * 7) % 3)) * g)}px"></i><b class="c{j % 4}"></b></span></div>')
    side = (f'<div class="kw-side" style="width:{SW}px"><div class="kw-me"><i></i><b style="width:{round(SW * 0.42)}px"></b></div>'
            + "".join(f'<div class="kw-nv{" on" if j == 1 else ""}"><i></i><b style="width:{round(SW * w)}px"></b></div>'
                      for j, w in enumerate((0.38, 0.46, 0.32, 0.42, 0.28)))
            + f'<div class="kw-sep"></div>' + "".join(f'<div class="kw-nv"><i class="d{j}"></i><b style="width:{round(SW * w)}px"></b></div>'
                                                     for j, w in enumerate((0.34, 0.4, 0.3))) + '</div>')
    circ = '<svg class="kw-ring" viewBox="0 0 64 64"><circle class="kw-trk" cx="32" cy="32" r="27"/><circle class="kw-arc" cx="32" cy="32" r="27" pathLength="100"/></svg>'
    w_ = len(str(total))
    cnt = f'<span class="kw-cnt" data-layout-allow-occlusion><span class="kw-rl"><span class="kw-rc">{"".join(f"<i>{x}</i>" for x in range(10))}</span></span>/{total}</span>'
    if w_ > 1:  # 10 tâches et plus : non prévu (8 au plus), garde-fou
        cnt = f'<span class="kw-cnt">{len(order)}/{total}</span>'
    prog = (f'<div class="kw-prog" style="right:{mx}px;top:{round(HH / 2 - ring_r)}px;height:{2 * ring_r}px">{cnt}'
            f'<span class="kw-rw" style="width:{2 * ring_r}px;height:{2 * ring_r}px">{circ}<span class="kw-rok">{ico("tick")}</span></span></div>')
    main = (f'<div class="kw-main" style="left:{SW}px;width:{MW}px"><div class="kw-th" style="left:{mx}px">{esc(title)}</div>{prog}'
            f'<div class="kw-hr" style="left:{mx}px;right:{mx}px;top:{HH - 1}px"></div>{rows}</div>')
    page = f'<div class="kw-vp kw-td" style="top:{CHR}px;height:{VH}px">{side}{main}</div>'
    win = _chrome(g, CW, title or "Tâches", b.get("url", ""), esc) + page
    return _stage_html(sid, top, left, CW, CH, win, _ripples(cur)), js


TYPES = {"form": form, "search": search, "recherche": search, "todo": todo}  # "recherche" : alias (voir docstring)


def css(W, ph, acc, on_acc):
    """Styles de la famille web (préfixe kw-) : chrome de navigateur clair, ombres en 3 couches, états d'interface."""
    g = _g(W, ph)
    R = lambda x: round(x * g)  # noqa: E731
    line = acc if _lum(acc) < 170 else _mix(acc, "#000000", 0.16)  # accent lisible en trait sur fond blanc
    ring = _rgba(acc, .34)
    e3 = (f"0 0 0 1px rgba(0,0,0,.07), 0 {R(2)}px {R(4)}px rgba(0,0,0,.08), 0 {R(20)}px {R(44)}px rgba(0,0,0,.24), "
          f"0 {R(56)}px {R(100)}px rgba(0,0,0,.2)")
    soft = f"0 {R(1)}px {R(2)}px rgba(0,0,0,.06), 0 {R(10)}px {R(28)}px rgba(0,0,0,.08)"
    return f"""
  .kw-stage {{ position: absolute; perspective: {R(1700)}px; }}
  .kw-cam {{ position: absolute; inset: 0; transform-origin: 0 0; }}
  .kw-tilt {{ position: absolute; left: 0; top: 0; }}
  .kw-win {{ position: absolute; left: 0; top: 0; border-radius: {R(22)}px; background: #fff; box-shadow: {e3}; overflow: hidden; color: {INK};
            font-family: inherit; }}
  .kw-win::after {{ content: ""; position: absolute; inset: 0; border-radius: inherit; box-shadow: inset 0 1px 0 rgba(255,255,255,.9); pointer-events: none; }}
  .kw-win i, .kw-win b {{ font-style: normal; }}
  .kw-ic {{ width: {R(26)}px; height: {R(26)}px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; flex: none; }}
  .kw-tabs {{ position: absolute; left: 0; right: 0; top: 0; height: {R(50)}px; background: #dfe1e5; display: flex; align-items: flex-end; gap: {R(4)}px;
             padding-left: {R(20)}px; }}
  .kw-dots {{ display: flex; gap: {R(9)}px; align-self: center; margin-right: {R(18)}px; }}
  .kw-dots i {{ width: {R(14)}px; height: {R(14)}px; border-radius: 50%; background: #ff5f57; box-shadow: inset 0 0 0 1px rgba(0,0,0,.08); }}
  .kw-dots i:nth-child(2) {{ background: #febc2e; }} .kw-dots i:nth-child(3) {{ background: #28c840; }}
  .kw-tab {{ position: relative; height: {R(40)}px; display: flex; align-items: center; gap: {R(10)}px; padding: 0 {R(14)}px; box-sizing: border-box;
            border-radius: {R(12)}px {R(12)}px 0 0; color: #45454c; font-size: {R(18)}px; font-weight: 600; white-space: nowrap; overflow: hidden; }}
  .kw-tab.on {{ background: #fff; color: {INK}; }}
  .kw-tab:not(.on)::after {{ content: ""; position: absolute; right: 0; top: {R(10)}px; bottom: {R(10)}px; width: 1px; background: #b9bcc2; }}
  .kw-fav {{ flex: none; width: {R(20)}px; height: {R(20)}px; border-radius: {R(6)}px; background: {acc}; color: {on_acc}; font-size: {R(12)}px;
            font-weight: 800; display: flex; align-items: center; justify-content: center; }}
  .kw-fav.n {{ background: #b9bcc2; }}
  .kw-tt {{ flex: 1; overflow: hidden; text-overflow: ellipsis; }}
  .kw-x {{ color: #7a7a82; font-size: {R(20)}px; }}
  .kw-plus {{ align-self: center; color: #5f6368; font-size: {R(26)}px; margin-left: {R(6)}px; }}
  .kw-ub {{ display: inline-block; height: {R(10)}px; border-radius: 99px; background: #c9ccd1; }}
  .kw-tool {{ position: absolute; left: 0; right: 0; top: {R(50)}px; height: {R(62)}px; background: #fff; border-bottom: 1px solid #e7e7ea;
             display: flex; align-items: center; gap: {R(16)}px; padding: 0 {R(20)}px; color: #5f6368; box-sizing: border-box; }}
  .kw-url {{ position: relative; flex: 1; height: {R(42)}px; border-radius: 99px; background: #f1f3f4; margin: 0 {R(6)}px; }}
  .kw-u0, .kw-u1 {{ position: absolute; inset: 0; display: flex; align-items: center; gap: {R(10)}px; padding: 0 {R(18)}px; font-size: {R(19)}px; color: #5f6368;
                   white-space: nowrap; overflow: hidden; }}
  .kw-u0 b, .kw-u1 b {{ color: {INK}; font-weight: 600; }}
  .kw-u1 {{ opacity: 0; }}
  .kw-lk {{ width: {R(18)}px; height: {R(18)}px; fill: none; stroke: #5f6368; stroke-width: 2.2; stroke-linecap: round; flex: none; }}
  .kw-ava {{ width: {R(32)}px; height: {R(32)}px; border-radius: 50%; background: linear-gradient(135deg, #c9ccd1, #9ea2a8); flex: none; }}
  .kw-tool .kw-ic:last-child {{ fill: currentColor; stroke: none; }}
  .kw-load {{ position: absolute; left: 0; right: 0; top: {R(111)}px; height: {R(3)}px; background: {acc}; transform: scaleX(0); transform-origin: 0 50%; opacity: 0; }}
  .kw-vp {{ position: absolute; left: 0; right: 0; overflow: hidden; background: #fff; }}
  .kw-sheen {{ position: absolute; top: -10%; bottom: -10%; left: 0; width: 42%; pointer-events: none; transform: translateX(-160%) skewX(-18deg); z-index: 8;
              background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,.5) 50%, rgba(255,255,255,0) 100%); mix-blend-mode: soft-light; }}
  .kw-cur {{ position: absolute; left: 0; top: 0; width: {R(44)}px; height: {R(44)}px; opacity: 0; z-index: 12; pointer-events: none; }}
  .kw-arr {{ width: 100%; height: 100%; transform-origin: 17% 10%; filter: drop-shadow(0 {R(4)}px {R(5)}px rgba(0,0,0,.32)); }}
  .kw-arr svg {{ width: 100%; height: 100%; display: block; }}
  .kw-rip {{ position: absolute; width: {R(64)}px; height: {R(64)}px; margin: {-R(32)}px 0 0 {-R(32)}px; border-radius: 50%;
            border: {max(2, R(3))}px solid {line}; opacity: 0; z-index: 11; pointer-events: none; }}
  /* formulaire */
  .kw-pg {{ background: #f4f4f1; }}
  .kw-pnav > *, .kw-fcard, .kw-side > * {{ opacity: 0; }}
  .kw-fr {{ position: absolute; inset: {-max(1, R(2))}px; border-radius: inherit; border: {max(2, R(2))}px solid {line}; box-shadow: 0 0 0 {R(5)}px {ring};
           opacity: 0; pointer-events: none; }}
  .kw-pnav {{ position: absolute; left: 0; right: 0; top: 0; display: flex; align-items: center; gap: {R(22)}px; padding: 0 {R(34)}px; box-sizing: border-box;
             background: #fff; border-bottom: 1px solid #ececea; }}
  .kw-logo {{ width: {R(30)}px; height: {R(30)}px; border-radius: {R(9)}px; background: {acc}; }}
  .kw-nb {{ height: {R(11)}px; border-radius: 99px; background: #dcdcd8; }}
  .kw-sp {{ flex: 1; }}
  .kw-npill {{ width: {R(108)}px; height: {R(38)}px; border-radius: 99px; background: {INK}; }}
  .kw-fcard {{ position: absolute; background: #fff; border-radius: {R(26)}px; box-shadow: 0 0 0 1px rgba(0,0,0,.06), {soft}; }}
  .kw-fin {{ position: absolute; inset: 0; }}
  .kw-fin > * {{ opacity: 0; }}
  .kw-ftitle {{ position: absolute; font-size: {R(40)}px; font-weight: 780; letter-spacing: -.025em; line-height: 1.25; white-space: nowrap; }}
  .kw-fsub {{ position: absolute; display: flex; flex-direction: column; gap: {R(8)}px; }}
  .kw-fsub i {{ display: block; height: {R(9)}px; border-radius: 99px; background: #e4e4e0; }}
  .kw-lab {{ position: absolute; font-size: {R(22)}px; font-weight: 650; color: #55555c; letter-spacing: .005em; }}
  .kw-inp {{ position: absolute; box-sizing: border-box; border: {max(1, R(2))}px solid #e2e2df; border-radius: {R(16)}px; background: #fff; display: flex;
            align-items: center; padding: 0 {R(22)}px; font-size: {R(30)}px; font-weight: 600; color: {INK}; white-space: nowrap; }}
  .kw-k {{ display: inline-block; width: {max(2, R(2.5))}px; height: {R(30)}px; margin-left: {R(2)}px; background: {line}; opacity: 0; border-radius: 1px; }}
  .kw-ok {{ position: absolute; right: {R(18)}px; top: 50%; width: {R(30)}px; height: {R(30)}px; margin-top: {-R(15)}px; border-radius: 50%; background: {GREEN};
           color: #fff; display: flex; align-items: center; justify-content: center; transform: scale(0); }}
  .kw-ok svg, .kw-bd svg, .kw-cbig svg, .kw-box svg, .kw-rok svg {{ width: 66%; height: 66%; fill: none; stroke: currentColor; stroke-width: 3;
           stroke-linecap: round; stroke-linejoin: round; }}
  .kw-inp.kw-ok1 {{ border-color: #cfe6d8; }} .kw-inp.kw-ok1 .kw-ok {{ transform: none; }}
  .kw-btn {{ position: absolute; background: {INK}; color: #fff; display: flex; align-items: center; justify-content: center; font-size: {R(25)}px;
            font-weight: 700; overflow: hidden; }}
  .kw-bl {{ position: absolute; }}
  .kw-spin {{ position: absolute; width: {R(32)}px; height: {R(32)}px; opacity: 0; }}
  .kw-spin circle {{ fill: none; stroke: #fff; stroke-width: 2.8; stroke-dasharray: 38 100; stroke-linecap: round; }}
  .kw-bd {{ position: absolute; display: flex; align-items: center; gap: {R(10)}px; opacity: 0; }}
  .kw-bd svg {{ width: {R(28)}px; height: {R(28)}px; }}
  .kw-bd svg path, .kw-ok svg path {{ stroke-dasharray: none; }}
  .kw-conf {{ position: absolute; opacity: 0; overflow: hidden; background: {GREEN}; z-index: 3; }}
  .kw-cin {{ position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); display: flex; flex-direction: column; align-items: center;
            padding-top: {R(40)}px; box-sizing: border-box; }}
  .kw-cbig {{ width: {R(96)}px; height: {R(96)}px; border-radius: 50%; background: {GREEN}; color: #fff; display: flex; align-items: center; justify-content: center;
             opacity: 0; flex: none; }}
  .kw-cbig svg path, .kw-box svg path {{ stroke-dasharray: 1; stroke-dashoffset: 1; }}
  .kw-cdone {{ margin-top: {R(22)}px; font-size: {R(46)}px; font-weight: 800; letter-spacing: -.03em; line-height: 1.1; opacity: 0; }}
  .kw-ctitle {{ margin-top: {R(6)}px; font-size: {R(20)}px; font-weight: 600; color: #8a8a92; opacity: 0; }}
  .kw-crec {{ margin-top: {R(20)}px; width: 84%; border-top: 1px solid #ececea; opacity: 0; }}
  .kw-crow {{ display: flex; justify-content: space-between; align-items: center; height: {R(48)}px; border-bottom: 1px solid #f0f0ee; font-size: {R(25)}px; }}
  .kw-crow span {{ color: #8a8a92; font-weight: 600; }} .kw-crow b {{ font-weight: 700; }}
  /* recherche */
  .kw-home {{ position: absolute; inset: 0; }}
  .kw-glyph {{ position: absolute; width: {R(92)}px; height: {R(92)}px; border-radius: {R(26)}px; background: {acc}; color: {on_acc}; display: flex;
              align-items: center; justify-content: center; box-shadow: 0 {R(14)}px {R(30)}px {_rgba(acc, .35)}; opacity: 0; }}
  .kw-glyph .kw-ic {{ width: {R(46)}px; height: {R(46)}px; stroke-width: 2.4; }}
  .kw-sbox {{ position: absolute; box-sizing: border-box; border-radius: 99px; border: {max(1, R(2))}px solid #e3e3e6; background: #fff; display: flex;
             align-items: center; gap: {R(16)}px; padding: 0 {R(30)}px; font-size: {R(30)}px; font-weight: 550; color: {INK}; white-space: nowrap; opacity: 0;
             box-shadow: 0 {R(4)}px {R(14)}px rgba(0,0,0,.06); }}
  .kw-sbox .kw-ic {{ color: #8a8a92; width: {R(30)}px; height: {R(30)}px; margin-right: {R(2)}px; }}
  .kw-sbox .kw-k {{ height: {R(34)}px; margin-left: {-R(14)}px; }}
  .kw-chips {{ position: absolute; left: 0; right: 0; display: flex; justify-content: center; gap: {R(14)}px; }}
  .kw-chips i {{ height: {R(44)}px; border-radius: 99px; background: #f1f1f3; border: 1px solid #e6e6e9; opacity: 0; }}
  .kw-tiles {{ position: absolute; left: 0; right: 0; display: flex; justify-content: center; gap: {R(26)}px; }}
  .kw-tile {{ display: flex; flex-direction: column; align-items: center; gap: {R(14)}px; opacity: 0; }}
  .kw-tile i {{ border-radius: {R(18)}px; background: #f1f1f3; box-shadow: inset 0 0 0 1px #e6e6e9; }}
  .kw-tile i.t1 {{ background: #eef3fb; }} .kw-tile i.t2 {{ background: #f6f0ea; }} .kw-tile i.t3 {{ background: #eef6ee; }}
  .kw-tile b {{ height: {R(9)}px; border-radius: 99px; background: #e3e3e6; }}
  .kw-dd {{ position: absolute; z-index: 6; border-radius: {R(24)}px; background: #fff; box-shadow: 0 0 0 1px rgba(0,0,0,.06), 0 {R(18)}px {R(44)}px rgba(0,0,0,.14);
           overflow: hidden; opacity: 0; z-index: 4; }}
  .kw-sg {{ position: absolute; left: 0; right: 0; display: flex; align-items: center; gap: {R(18)}px; padding: 0 {R(30)}px; box-sizing: border-box; opacity: 0;
           font-size: {R(29)}px; color: {INK}; white-space: nowrap; }}
  .kw-sg .kw-ic {{ color: #9a9aa2; width: {R(24)}px; height: {R(24)}px; }}
  .kw-st {{ flex: 1; overflow: hidden; text-overflow: ellipsis; }}
  .kw-st .b {{ font-weight: 750; }}
  .kw-sg.kq .kw-st .a {{ font-weight: 450; }}
  .kw-ul {{ opacity: .6; }}
  .kw-hl {{ position: absolute; left: {R(8)}px; right: {R(8)}px; border-radius: {R(14)}px; background: {_rgba(acc, .2)}; opacity: 0; }}
  .kw-hl::before {{ content: ""; position: absolute; left: 0; top: {R(14)}px; bottom: {R(14)}px; width: {R(4)}px; border-radius: 99px; background: {line}; }}
  .kw-results {{ position: absolute; inset: 0; opacity: 0; background: #fff; }}
  .kw-rhead {{ position: absolute; left: 0; right: 0; top: 0; height: {R(126)}px; border-bottom: 1px solid #ececef; }}
  .kw-rbox {{ position: absolute; left: {R(28)}px; top: {R(20)}px; width: 62%; height: {R(54)}px; border-radius: 99px; background: #fff; display: flex; align-items: center;
             gap: {R(14)}px; padding: 0 {R(22)}px; box-sizing: border-box; font-size: {R(26)}px; font-weight: 600; box-shadow: 0 0 0 1px #e3e3e6, 0 {R(3)}px {R(10)}px rgba(0,0,0,.06); }}
  .kw-rbox .kw-ic {{ width: {R(22)}px; height: {R(22)}px; color: #8a8a92; }}
  .kw-rtabs {{ position: absolute; left: {R(46)}px; bottom: 0; display: flex; gap: {R(28)}px; }}
  .kw-rtabs i {{ position: relative; height: {R(10)}px; border-radius: 99px; background: #d6d6da; margin-bottom: {R(16)}px; }}
  .kw-rtabs i.on {{ background: {INK}; }}
  .kw-rtabs i.on::after {{ content: ""; position: absolute; left: 0; right: 0; bottom: {-R(16)}px; height: {R(4)}px; border-radius: 99px 99px 0 0; background: {line}; }}
  .kw-rrow {{ position: absolute; left: {R(28)}px; right: {R(28)}px; padding: {R(14)}px {R(22)}px 0 {R(26)}px; box-sizing: border-box; border-radius: {R(18)}px;
             background: #fff; opacity: 0; transform-origin: 30% 50%; }}
  .kw-rbar {{ position: absolute; left: {R(8)}px; top: {R(16)}px; bottom: {R(16)}px; width: {R(5)}px; border-radius: 99px; background: {line}; transform: scaleY(0); }}
  .kw-rurl {{ display: flex; align-items: center; gap: {R(10)}px; height: {R(24)}px; }}
  .kw-rurl i {{ width: {R(20)}px; height: {R(20)}px; border-radius: 50%; background: #e2e2e6; }}
  .kw-rurl b {{ height: {R(9)}px; border-radius: 99px; background: #d9d9dd; }}
  .kw-rt {{ margin: {R(6)}px 0 {R(10)}px; font-size: {R(30)}px; font-weight: 700; color: #1d4fd8; letter-spacing: -.01em; white-space: nowrap; overflow: hidden;
           text-overflow: ellipsis; }}
  .kw-rrow.hi .kw-rt {{ color: {INK}; }}
  .kw-rd {{ display: block; height: {R(9)}px; border-radius: 99px; background: #ececef; margin-bottom: {R(9)}px; }}
  /* to-do */
  .kw-td {{ background: #fff; }}
  .kw-side {{ position: absolute; left: 0; top: 0; bottom: 0; background: #f6f6f4; border-right: 1px solid #ececea; padding: {R(24)}px {R(16)}px; box-sizing: border-box; }}
  .kw-me, .kw-nv {{ display: flex; align-items: center; gap: {R(12)}px; height: {R(46)}px; padding: 0 {R(12)}px; border-radius: {R(12)}px; }}
  .kw-me {{ margin-bottom: {R(16)}px; }}
  .kw-me i {{ width: {R(30)}px; height: {R(30)}px; border-radius: 50%; background: linear-gradient(135deg, #c9ccd1, #9ea2a8); }}
  .kw-me b {{ height: {R(12)}px; border-radius: 99px; background: #cfcfcb; }}
  .kw-nv i {{ width: {R(20)}px; height: {R(20)}px; border-radius: {R(6)}px; background: #d6d6d2; }}
  .kw-nv b {{ height: {R(10)}px; border-radius: 99px; background: #dcdcd8; }}
  .kw-nv.on {{ background: #fff; box-shadow: 0 0 0 1px rgba(0,0,0,.05), 0 {R(2)}px {R(6)}px rgba(0,0,0,.05); }}
  .kw-nv.on i {{ background: {acc}; }} .kw-nv.on b {{ background: #b9b9b5; }}
  .kw-nv i.d0 {{ border-radius: 50%; background: #f2a28a; }} .kw-nv i.d1 {{ border-radius: 50%; background: #8ab6f2; }} .kw-nv i.d2 {{ border-radius: 50%; background: #a8d8a0; }}
  .kw-sep {{ height: 1px; background: #e4e4e0; margin: {R(16)}px {R(8)}px; }}
  .kw-main {{ position: absolute; top: 0; bottom: 0; }}
  .kw-th {{ position: absolute; top: 0; height: {R(118)}px; display: flex; align-items: center; font-size: {R(44)}px; font-weight: 800; letter-spacing: -.03em;
           white-space: nowrap; opacity: 0; }}
  .kw-hr {{ position: absolute; height: 1px; background: #ececea; }}
  .kw-prog {{ position: absolute; display: flex; align-items: center; gap: {R(16)}px; opacity: 0; }}
  .kw-rw {{ position: relative; display: block; }}
  .kw-ring {{ width: 100%; height: 100%; display: block; transform: rotate(-90deg); border-radius: 50%; }}
  .kw-trk {{ fill: none; stroke: #ececea; stroke-width: 6; }}
  .kw-arc {{ fill: none; stroke: {line}; stroke-width: 6; stroke-linecap: round; stroke-dasharray: 100; stroke-dashoffset: 100; }}
  .kw-rok {{ position: absolute; inset: {R(16)}px; border-radius: 50%; background: {GREEN}; color: #fff; display: flex; align-items: center; justify-content: center;
            transform: scale(0); }}
  .kw-rok svg path {{ stroke-dasharray: none; }}
  .kw-cnt {{ display: inline-flex; align-items: center; font-size: {R(34)}px; font-weight: 800; letter-spacing: -.02em; font-variant-numeric: tabular-nums; color: {INK}; }}
  .kw-rl {{ display: inline-block; height: 1.1em; line-height: 1.1em; overflow: hidden;
                   -webkit-mask-image: linear-gradient(180deg, transparent 0%, #000 20%, #000 80%, transparent 100%);
                   mask-image: linear-gradient(180deg, transparent 0%, #000 20%, #000 80%, transparent 100%); }}
  .kw-rc {{ display: block; }}
  .kw-rc i {{ display: block; height: 1.1em; text-align: center; }}
  .kw-row {{ position: absolute; left: {R(18)}px; right: {R(18)}px; display: flex; align-items: center; gap: {R(18)}px; padding: 0 {R(16)}px; box-sizing: border-box;
            border-radius: {R(14)}px; background: rgba(247,247,245,0); z-index: 1; opacity: 0; }}
  .kw-row::after {{ content: ""; position: absolute; left: {R(16)}px; right: {R(16)}px; bottom: 0; height: 1px; background: #f0f0ee; }}
  .kw-box {{ position: relative; flex: none; width: {R(30)}px; height: {R(30)}px; border-radius: 50%; box-sizing: border-box; border: {max(2, R(2.5))}px solid #c6c6cc;
            color: {on_acc}; display: flex; align-items: center; justify-content: center; }}
  .kw-tx {{ flex: 1; font-size: {R(29)}px; font-weight: 600; color: {INK}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .kw-tx span {{ background-image: linear-gradient(currentColor, currentColor); background-repeat: no-repeat; background-position: 0 56%;
                background-size: 0% {max(2, round(2.6 * g))}px; }}
  .kw-fill {{ position: absolute; inset: {-max(2, R(2.5))}px; border-radius: 50%; background: {acc}; transform: scale(0); }}
  .kw-box svg {{ position: relative; }}
  .kw-meta {{ display: flex; align-items: center; gap: {R(12)}px; }}
  .kw-meta i {{ height: {R(24)}px; border-radius: 99px; background: #f1f1ef; }}
  .kw-meta b {{ width: {R(28)}px; height: {R(28)}px; border-radius: 50%; background: #d9d9dd; }}
  .kw-meta b.c1 {{ background: #e8c6b5; }} .kw-meta b.c2 {{ background: #b8cde6; }} .kw-meta b.c3 {{ background: #c8dfc0; }}"""
