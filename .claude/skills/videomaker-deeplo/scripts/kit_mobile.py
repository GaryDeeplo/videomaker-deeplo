"""KIT MOBILE « niveau création » : un iPhone crédible en CSS pur (châssis titane avec tranche en 3D, Dynamic Island,
barre d'état, coins, reflet, boutons) et trois scènes jouées dedans. Géométrie, trajets, hauteurs de bulles et temps
calculés ici en Python (aléa à graine fixe) : la page ne fait que jouer des tweens GSAP fromTo déterministes, avec les
courbes de la marque (d.out, d.inOut, d.in, d.pop). Le téléphone est incliné en 3D, la caméra vit (recul, rapprochement sur
le moment clé, recul final) ; rien ne dépasse ph*0.86 (fondu sur la couture des sous-titres).

Contenu réel uniquement : textes du JSON. La densité vient d'éléments neutres (heures, avatars à initiales, icônes
abstraites de l'écran d'accueil, bulles abstraites seulement si le fil est trop court), jamais d'un message inventé.

  {"type": "chat", "word": "…", "title": "Équipe Deeplo", "time": "9:41",
   "messages": [{"from": "them", "text": "…"}, {"from": "me", "text": "…"}], "reaction": "heart|like|!!|?", "key": 3}
     (6 messages au plus ; les 2 derniers arrivent en direct ; "key" : message qui reçoit la réaction, le dernier par défaut)
  {"type": "notifs", "word": "…", "items": [{"app": "Instagram", "titre": "…", "texte": "…", "heure": "maintenant",
   "icon": "logo:instagram"}], "plus": 3, "time": "9:41", "date": "samedi 29 novembre"}
     (dans l'ordre d'arrivée, 6 au plus, la dernière s'agrandit ; "plus" : notifications de plus au compteur)
  {"type": "island", "word": "…", "kind": "livraison|minuteur|paiement", "label": "Commande en route", "value": "8 min",
   "progress": 0.7, "sub": "…"}
     (minuteur : "value": "05:00" décompte en temps réel ; paiement : les chiffres de "value" roulent, coche qui se trace)
"""
import datetime
import json
import random
import re

from kit import to_, tw

UF = 1.34  # texte un peu plus grand que l'iOS réel : lisible une fois la vidéo vue sur un téléphone
ME = ("me", "client", "moi")
SPACES = "   "
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]

ICONS = {  # tracés Lucide (ISC)
    "bag": '<path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z"/><path d="M3 6h18"/><path d="M16 10a4 4 0 0 1-8 0"/>',
    "bike": '<circle cx="18.5" cy="17.5" r="3.5"/><circle cx="5.5" cy="17.5" r="3.5"/><circle cx="15" cy="5" r="1"/><path d="M12 17.5V14l-3-3 4-3 2 3h2"/>',
    "home": '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/>',
    "timer": '<line x1="10" x2="14" y1="2" y2="2"/><line x1="12" x2="15" y1="14" y2="11"/><circle cx="12" cy="14" r="8"/>',
    "check": '<path d="M20 6 9 17l-5-5" pathLength="1"/>',
    "card": '<rect width="20" height="14" x="2" y="5" rx="2"/><line x1="2" x2="22" y1="10" y2="10"/>',
    "heart": '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/>',
    "like": '<path d="M7 10v12"/><path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z"/>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    "lock": '<rect width="16" height="11" x="4" y="11" rx="2.5"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "flash": '<path d="M18 6c0 2-2 2-2 4v10a2 2 0 0 1-2 2h-4a2 2 0 0 1-2-2V10c0-2-2-2-2-4V2h12z"/><line x1="6" x2="18" y1="6" y2="6"/>',
    "camera": '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"/><circle cx="12" cy="13" r="3"/>',
    "video": '<path d="m16 13 5.2 3.5a.5.5 0 0 0 .8-.4V7.9a.5.5 0 0 0-.8-.4L16 10.5"/><rect x="2" y="6" width="14" height="12" rx="2"/>',
    "mic": '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/>',
    "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
    "back": '<path d="m15 18-6-6 6-6"/>',
    "up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
    "chev": '<path d="m9 18 6-6-6-6"/>',
}
SIGNAL = ('<svg class="kmb-sg" viewBox="0 0 18 12" fill="currentColor"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5.5" width="3" '
          'height="6.5" rx="1"/><rect x="10" y="3" width="3" height="9" rx="1"/><rect x="15" y="0" width="3" height="12" rx="1"/></svg>')
WIFI = ('<svg class="kmb-wf" viewBox="0 0 16 12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">'
        '<path d="M1.3 4.3a10 10 0 0 1 13.4 0"/><path d="M3.7 6.9a6.4 6.4 0 0 1 8.6 0"/><path d="M6.1 9.4a2.8 2.8 0 0 1 3.8 0"/></svg>')
BATT = ('<svg class="kmb-bt" viewBox="0 0 27 13"><rect x=".5" y=".5" width="23" height="12" rx="3.6" fill="none" stroke="currentColor" '
        'opacity=".4"/><rect x="2" y="2" width="17" height="9" rx="2.2" fill="currentColor"/><path d="M25 4.5v4c.8-.3 1.4-1.1 1.4-2s-.6-1.7-1.4-2Z" '
        'fill="currentColor" opacity=".45"/></svg>')
APPS = {  # fond, couleur du logo (icône d'appli des notifications)
    "instagram": ("linear-gradient(45deg,#feda75 0%,#fa7e1e 25%,#d62976 55%,#962fbf 78%,#4f5bd5 100%)", "#fff"),
    "whatsapp": ("#25d366", "#fff"), "messages": ("linear-gradient(#5bf675,#0cbd2a)", "#fff"), "gmail": ("#fff", "#ea4335"),
    "mail": ("linear-gradient(#1e9bff,#0b6cf0)", "#fff"), "stripe": ("#635bff", "#fff"), "shopify": ("#95bf47", "#fff"),
    "slack": ("#4a154b", "#fff"), "linkedin": ("#0a66c2", "#fff"), "youtube": ("#ff0000", "#fff"), "tiktok": ("#000", "#fff"),
    "facebook": ("#0866ff", "#fff"), "x": ("#000", "#fff"), "notion": ("#fff", "#000"), "github": ("#181717", "#fff"),
    "claude": ("#d97757", "#fff"), "pixabay": ("#2ec66d", "#fff"), "canva": ("linear-gradient(135deg,#00c4cc,#7d2ae8)", "#fff"),
    "google": ("#fff", "#4285f4"), "calendly": ("#006bff", "#fff"), "airbnb": ("#ff5a5f", "#fff"), "uber": ("#000", "#fff"),
    "paypal": ("#003087", "#fff"), "spotify": ("#1db954", "#000"), "telegram": ("#26a5e4", "#fff"),
}


# ---------------------------------------------------------------- outils
def _ico(name, cls=""):
    fill = name in ("heart",)
    return (f'<svg class="kmb-i {cls}" viewBox="0 0 24 24" fill="{"currentColor" if fill else "none"}" stroke="currentColor" '
            f'stroke-width="{0 if fill else 2.2}" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


def _rgb(c):
    c = str(c).strip().lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (245, 197, 24)


def _mix(a, b, t):
    ra, rb = _rgb(a), _rgb(b)
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ra, rb))


def _glue(t):
    """Espace insécable avant ? ! : ; » et après « : la ligne ne se coupe pas au mauvais endroit."""
    t = re.sub(r"\s+([?!:;»])", " \\1", str(t).strip())
    return re.sub(r"«\s+", "« ", t)


def _cw(ch):
    if ch in "  ":
        return 0.27
    if ch in "il.,;:'!|’ftrjI()[]":
        return 0.3
    if ch in "mwMW@%":
        return 0.84
    if ch.isupper():
        return 0.68
    if ch.isdigit():
        return 0.57
    return 0.55


def _textw(s, fs):
    return sum(_cw(c) for c in s) * fs


def _wrap(text, fs, maxw):
    """Retour à la ligne estimé (largeurs de caractères moyennes, un peu larges pour ne jamais sous-estimer)."""
    n, cur, widest = 1, 0.0, 0.0
    sp = 0.27 * fs
    for wd in re.split(r"[ ]+", text):
        ww = _textw(wd, fs)
        if cur and cur + sp + ww > maxw:
            widest, n, cur = max(widest, cur), n + 1, min(ww, maxw)
        else:
            cur = cur + (sp if cur else 0) + ww
    return n, min(maxw, max(widest, cur))


def _initials(name):
    ws = [w for w in re.split(r"[\s\-·]+", str(name)) if w and w[0].isalnum()]
    return ("".join(w[0] for w in ws[:2]) or "•").upper()


def _clock(s, minus=0):
    m = re.match(r"^(\d{1,2})[:h](\d{2})$", str(s).strip())
    if not m:
        return str(s)
    t = (int(m.group(1)) * 60 + int(m.group(2)) - minus) % 1440
    return f"{t // 60}:{t % 60:02d}"


def _r(x):
    return round(x, 2)


def _geo(W, ph, u):
    """Place du téléphone dans la scène (px) : posé au milieu, au-dessus de la couture (ph*0.86)."""
    Hs = round(ph * 0.86)
    m = round(22 * u)
    Hp = round(min(Hs - 2 * m, W * 0.62 / 0.49))
    Wp = round(Hp * 0.49)
    band = max(2, round(Wp * 0.011))
    bez = max(4, round(Wp * 0.028))
    o = band + bez
    Sw, Sh = Wp - 2 * o, Hp - 2 * o
    k = Sw / 393
    R = round(Wp * 0.165)
    oy = round(ph * 0.6)  # marge au-dessus de la scène : rien n'y est coupé
    return {"W": W, "Hs": Hs, "Hp": Hp, "Wp": Wp, "band": band, "bez": bez, "o": o, "Sw": Sw, "Sh": Sh, "k": k, "R": R, "oy": oy,
            "x0": round((W - Wp) / 2), "y0": oy + round((Hs - Hp) / 2), "u": u, "shp": Sh / k}


def _qy(g, frac):
    """Hauteur dans la partie visible de la scène (0 = haut du panneau, 1 = couture), en coordonnées de la scène."""
    return g["oy"] + g["Hs"] * frac


def _pt(g, x, y):
    """Point de l'écran (en points iPhone) -> coordonnées de la scène (px)."""
    return g["x0"] + g["o"] + x * g["k"], g["y0"] + g["o"] + y * g["k"]


def _status(clock, light):
    return (f'<div class="kmb-sb{" lt" if light else ""}"><span class="kmb-tm">{clock}</span>'
            f'<span class="kmb-si">{SIGNAL}{WIFI}{BATT}</span></div>')


def _island(inner=""):
    return f'<div class="kmb-iw"><div class="kmb-isl"><i class="kmb-lens"></i>{inner}</div></div>'


def _phone(g, screen, extra="", light_bar=False):
    """Châssis titane (tranche en 3D, boutons), lunette noire, écran à coins arrondis, reflet."""
    Wp, Hp, R, band, bez, k, u = g["Wp"], g["Hp"], g["R"], g["band"], g["bez"], g["k"], g["u"]
    th = max(4, round(Wp * 0.022))  # épaisseur visible de la tranche
    slabs = (f'<i class="kmb-slab sl" style="top:{R}px;bottom:{R}px;left:0;width:{th}px"></i>'
             f'<i class="kmb-slab sr" style="top:{R}px;bottom:{R}px;right:0;width:{th}px"></i>'
             f'<i class="kmb-slab st" style="left:{R}px;right:{R}px;top:0;height:{th}px"></i>'
             f'<i class="kmb-slab sb" style="left:{R}px;right:{R}px;bottom:0;height:{th}px"></i>')
    bw = max(3, round(Wp * 0.012))
    btns = (f'<i class="kmb-btn" style="left:{-bw}px;top:{round(Hp * .155)}px;width:{bw}px;height:{round(Hp * .045)}px"></i>'
            f'<i class="kmb-btn" style="left:{-bw}px;top:{round(Hp * .235)}px;width:{bw}px;height:{round(Hp * .085)}px"></i>'
            f'<i class="kmb-btn" style="left:{-bw}px;top:{round(Hp * .34)}px;width:{bw}px;height:{round(Hp * .085)}px"></i>'
            f'<i class="kmb-btn" style="right:{-bw}px;top:{round(Hp * .28)}px;width:{bw}px;height:{round(Hp * .13)}px"></i>')
    glow = (f'<div class="kmb-glow" style="left:{g["x0"] - round(Wp * .55)}px;top:{g["y0"] + round(Hp * .05)}px;'
            f'width:{round(Wp * 2.1)}px;height:{round(Hp * .9)}px"></div>')
    return (f'{glow}<div class="kmb-phone" style="--k:{k:.4f};left:{g["x0"]}px;top:{g["y0"]}px;width:{Wp}px;height:{Hp}px;border-radius:{R}px">'
            f'{slabs}{btns}<div class="kmb-bez" style="inset:{band}px;border-radius:{R - band}px">'
            f'<div class="kmb-scr" style="inset:{bez}px;border-radius:{R - band - bez}px">{screen}'
            f'<i class="kmb-hi{" lt" if light_bar else ""}"></i><div class="kmb-glare"></div></div></div>{extra}</div>')


def _stage(g, inner):
    H = g["oy"] + g["Hs"]
    m = round(100 * (g["oy"] + 0.91 * g["Hs"]) / H, 2)
    mk = f"linear-gradient(180deg, #000 0%, #000 {m}%, transparent 100%)"
    return (f'<div class="kmb-stage" style="top:{-g["oy"]}px;width:{g["W"]}px;height:{H}px;-webkit-mask-image:{mk};mask-image:{mk}">'
            f'<div class="kmb-cam" style="perspective:{round(1700 * g["u"])}px;perspective-origin:50% {round(_qy(g, 0.5))}px">{inner}</div></div>')


def _cam(g, s, px, py, qx, qy):
    """Caméra : échelle s, le point (px, py) de la scène amené en (qx, qy)."""
    return f"x: {_r(qx - s * px)}, y: {_r(qy - s * py)}, scale: {s}"


def _cam_center(g, s):
    cx, cy = g["W"] / 2, _qy(g, 0.5)
    return _cam(g, s, cx, cy, cx, cy)


def _ease_js():
    """Courbes de la marque si la page ne les a pas encore (motion.apply saute le prélude dès que « d.out » figure déjà
    dans la page, ce qui arrive avec tous les composants du kit) : enregistrées une fois, jamais par-dessus la charte."""
    import motion
    body = re.sub(r"^\s*<script>|</script>\s*$", "", motion.prelude("punchy").strip())
    return f'  if (!gsap.parseEase("d.pop")) {{ {body} }}'


def _open(S, T, g, ry, rx, cam0=0.92):
    """Acte 1 commun : le téléphone se pose (montée, rotation, recul de la caméra déjà en mouvement)."""
    u = g["u"]
    return [
        _ease_js(),
        tw(f"{S} .kmb-phone", "opacity: 0", "opacity: 1, duration: 0.22, ease: 'none'", T(0.0)),
        tw(f"{S} .kmb-phone", f"y: {round(150 * u)}, z: -320, rotationY: {_r(ry * 2.4)}, rotationX: {rx + 16}, rotationZ: {-3 if ry < 0 else 3}",
           f"y: 0, z: 0, rotationY: {ry}, rotationX: {rx}, rotationZ: 0, duration: 0.85, ease: 'd.out'", T(0.0)),
        tw(f"{S} .kmb-glow", "opacity: 0, scale: 0.6", "opacity: 1, scale: 1, duration: 1.0, ease: 'd.out'", T(0.05)),
        tw(f"{S} .kmb-cam", _cam_center(g, cam0), _cam_center(g, 1) + ", duration: 1.1, ease: 'd.inOut'", T(0.0)),
        tw(f"{S} .kmb-glare", "xPercent: -30, opacity: 0", "xPercent: 0, opacity: 1, duration: 0.9, ease: 'd.out'", T(0.1)),
    ]


def _drift(S, T, d, f, at, g, ry, rx):
    """Acte 5 : dérive lente jusqu'à la fin du temps fort (pas d'image figée)."""
    rest = round(d - at * f, 2)
    if rest <= 0.3:
        return []
    return [tw(f"{S} .kmb-phone", f"rotationY: {ry}, rotationX: {rx}", f"rotationY: {_r(ry * 0.7 - 2)}, rotationX: {_r(rx + 1.5)}, "
               f"duration: {rest}, ease: 'sine.inOut'", T(at)),
            tw(f"{S} .kmb-stage", "y: 0", f"y: {-round(10 * g['u'])}, duration: {rest}, ease: 'none'", T(at))]


def _type_js(sel, text, t0, t_type, t_total):
    """Texte qui se tape puis s'efface à l'envoi : un seul tween porte tout l'état (juste à n'importe quelle image)."""
    K = round(len(text) * t_total / max(0.05, t_type), 3)
    return (f'  (function () {{ var el = document.querySelector("{sel}"), q = {json.dumps(text, ensure_ascii=False)}, o = {{ p: 0 }};'
            f' tl.fromTo(o, {{ p: 0 }}, {{ p: 1, duration: {round(t_total, 3)}, ease: "none", immediateRender: false, onUpdate: function () {{'
            f' el.textContent = o.p >= 1 ? "" : q.slice(0, Math.min(q.length, Math.round(o.p * {K}))); }} }}, {round(t0, 3)}); }})();')


def _dots_js(sel, t0, dur):
    """Trois points qui sautillent l'un après l'autre (répétitions comptées, fin au repos)."""
    rep = max(1, int(dur / 0.16))
    rep += rep % 2 == 0
    return [tw(f"{sel} i:nth-child({j + 1})", "y: 0, opacity: 0.35", f"y: -3, opacity: 1, duration: 0.16, yoyo: true, repeat: {rep}, ease: 'sine.inOut'",
               t0 + 0.09 * j) for j in range(3)]


def _roll_html(s, cls):
    """Valeur mixte (« +1 250 € ») : une colonne 0-9 par chiffre, le reste fixe."""
    out = []
    for ch in str(s):
        if ch.isdigit():
            out.append(f'<span class="kmb-rd"><span class="kmb-rc">{"".join(f"<i>{n}</i>" for n in range(10))}</span></span>')
        else:
            out.append(f'<span class="kmb-rs">{"&nbsp;" if ch in SPACES else ch}</span>')
    return f'<span class="{cls}">{"".join(out)}</span>'


def _roll_js(sel, s, t, dur=0.75):
    digs = [int(c) for c in str(s) if c.isdigit()]
    n = len(digs)
    return [f'  tl.fromTo(document.querySelectorAll("{sel} .kmb-rc")[{j}], {{ yPercent: 0 }}, {{ yPercent: {-10 * dg}, '
            f'duration: {round(dur + 0.1 * (n - 1 - j), 3)}, ease: "d.pop", immediateRender: false }}, {round(t + 0.04 * j, 3)});'
            for j, dg in enumerate(digs)]


def _wall(rng, kind="lock"):
    """Fond d'écran calculé (taches de couleur à graine fixe) : densité sans image."""
    a = rng.randint(10, 40), rng.randint(12, 38)
    b2 = rng.randint(60, 92), rng.randint(48, 80)
    c = rng.randint(20, 70), rng.randint(78, 98)
    return (f"radial-gradient(ellipse 70% 45% at {a[0]}% {a[1]}%, var(--kmb-acc-a) 0%, transparent 70%),"
            f"radial-gradient(ellipse 60% 50% at {b2[0]}% {b2[1]}%, rgba(96,110,255,.55) 0%, transparent 70%),"
            f"radial-gradient(ellipse 80% 40% at {c[0]}% {c[1]}%, rgba(255,120,90,.35) 0%, transparent 70%),"
            f"linear-gradient(170deg, var(--kmb-w1) 0%, var(--kmb-w2) 100%)")


# ---------------------------------------------------------------- chat
def chat(b, sid, s0, d, W, ph, u, esc):
    """Fil de messagerie dense dans l'iPhone : historique en cascade, « en train d'écrire », messages qui arrivent en
    faisant défiler le fil, message tapé dans le champ puis envoyé, accusé « Lu », réaction qui pop, caméra qui
    s'approche du message clé."""
    g = _geo(W, ph, u)
    k, S = g["k"], f"#{sid}"
    f = max(0.45, min(1.0, d / 3.4))
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731
    msgs = [{"me": m.get("from") in ME, "text": _glue(m.get("text", ""))} for m in b.get("messages", []) if str(m.get("text", "")).strip()][:6]
    n = len(msgs)
    clock = esc(_clock(b.get("time", "9:41")))
    name = str(b.get("title") or "Messages")
    rng = random.Random(f"{sid}-{name}")
    L = 0 if n == 0 else (1 if n == 1 or d < 2.3 else 2)
    live0 = n - L
    key = int(b.get("key", n - 1)) if n else -1
    key = key if 0 <= key < n else n - 1
    last_me = max((i for i, m in enumerate(msgs) if m["me"]), default=-1)

    FS, PY, PX = 17 * UF, 8, 13
    LH = FS * 1.25
    TXW = 0.74 * 393 - 2 * PX
    SEP = 12 * UF * 1.3 + 14
    RC = 11.5 * UF * 1.3 + 3
    HD, CMP = 132, 90  # en-tête, zone de saisie (points)
    vp = g["shp"] - CMP

    rows, prev = [], None  # (html, hauteur en points, index en direct ou None)
    ini = esc(_initials(name))

    def bubble(i, m, tail, mt):
        nl, tw_ = _wrap(m["text"], FS, TXW)
        cls = ("me" if m["me"] else "them") + (" tail" if tail else "") + (f" kmb-live l{i - live0}" if i >= live0 else "") + (" kmb-key" if i == key else "")
        av = f'<span class="kmb-av">{ini}</span>' if (tail and not m["me"]) else ""
        tap = ""
        if i == key:
            rk = str(b.get("reaction", "heart"))
            sym = _ico(rk) if rk in ("heart", "like") else f"<b>{esc(rk[:2])}</b>"
            tap = f'<span class="kmb-tap {"tm" if m["me"] else "tt"}">{sym}<i class="kmb-rip"></i></span>'
            mt += 14
        h = mt + nl * LH + 2 * PY
        return (f'<div class="kmb-row {cls}" style="margin-top:{_r(mt * k)}px">{av}<div class="kmb-bb">{esc(m["text"])}{tap}</div></div>', h,
                nl, tw_ + 2 * PX)

    rows.append((f'<div class="kmb-sep" style="margin-top:{_r(6 * k)}px"><b>Aujourd’hui</b> {esc(_clock(b.get("time", "9:41"), 14))}</div>', SEP, None))
    # bulles abstraites : seulement pour remplir le haut de l'écran quand le fil réel est trop court (jamais de faux texte)
    real = sum(_wrap(m["text"], FS, TXW)[0] * LH + 2 * PY + 8 for m in msgs) + SEP + (RC if last_me >= 0 else 0) + 14
    live_h = sum(_wrap(m["text"], FS, TXW)[0] * LH + 2 * PY + 8 for m in msgs[live0:]) + (SEP if live0 else 0) + (RC if last_me >= live0 else 0)
    room = vp - 10 - HD - 8 - SEP - real + live_h
    j = 0
    while j < 8:
        nb = rng.choice((1, 2, 1))
        mt = 12 if prev is not None else 4
        hb = mt + nb * LH + 2 * PY
        if room < hb + 6:
            break
        room -= hb
        mine = j % 2 == 1
        bars = "".join(f'<i style="width:{rng.randint(70, 100) if q < nb - 1 else rng.randint(40, 75)}%"></i>' for q in range(nb))
        w = rng.randint(130, 230)
        rows.append((f'<div class="kmb-row {"me" if mine else "them"} tail ab" style="margin-top:{_r(mt * k)}px">'
                     + ("" if mine else f'<span class="kmb-av">{ini}</span>')
                     + f'<div class="kmb-bb" style="width:{_r(w * k)}px;height:{_r((nb * LH + 2 * PY) * k)}px">{bars}</div></div>', hb, None))
        prev = "me" if mine else "them"
        j += 1
    nh = j
    geo = {}
    for i, m in enumerate(msgs):
        who = "me" if m["me"] else "them"
        if i == live0 and (live0 > 0 or nh):  # heure avant les messages en direct
            rows.append((f'<div class="kmb-sep kmb-live l0" style="margin-top:{_r(10 * k)}px">{clock}</div>', SEP - 4, 0))
            prev = None
        tail = i == n - 1 or ("me" if msgs[i + 1]["me"] else "them") != who
        mt = 3 if prev == who else (12 if prev is not None else 6)
        if i == key and i - 1 == last_me:  # la réaction ne touche pas l'accusé « Lu » juste au-dessus
            mt += 10
        h_, hh, nl, bw = bubble(i, m, tail, mt)
        rows.append((h_, hh, i - live0 if i >= live0 else None))
        geo[i] = (hh, nl, bw)
        prev = who
        if i == last_me:
            lv = i - live0 if i >= live0 else None
            rows.append((f'<div class="kmb-rcpt{f" kmb-live l{lv}" if lv is not None else ""}"><span class="r1">Distribué</span>'
                         f'<span class="r2">Lu à {clock}</span></div>', RC, lv))
    chunk = [sum(h for _, h, lv in rows if lv == j) for j in range(L)]
    off = lambda j: sum(chunk[j:]) * k  # noqa: E731  (décalage du fil tant que les messages j.. ne sont pas arrivés)

    thread = "".join(r[0] for r in rows)
    header = (f'<div class="kmb-hd"><span class="kmb-bk">{_ico("back")}</span><span class="kmb-hav">{ini}</span>'
              f'<span class="kmb-hn">{esc(name)}{_ico("chev")}</span><span class="kmb-vd">{_ico("video")}</span></div>')
    composer = (f'<div class="kmb-cmp"><span class="kmb-pl">{_ico("plus")}</span><div class="kmb-fld"><span class="kmb-phd">iMessage</span>'
                f'<span class="kmb-qw"><span class="kmb-q"></span><i class="kmb-caret"></i></span><span class="kmb-mic">{_ico("mic")}</span>'
                f'<span class="kmb-snd">{_ico("up")}</span></div></div>')
    typing = '<div class="kmb-typ"><span class="kmb-bb"><i></i><i></i><i></i></span></div>'
    screen = (f'<div class="kmb-chat"><div class="kmb-vp" style="height:{_r(vp * k)}px"><div class="kmb-th" '
              f'style="transform:translateY({_r(off(0))}px)">{thread}</div>{typing}</div>{header}{composer}</div>'
              + _status(clock, False) + _island())
    html = _stage(g, _phone(g, screen))

    js = _open(S, T, g, -14, 6)
    # 2. peupler : en-tête puis historique en cascade (de haut en bas)
    js.append(tw(f"{S} .kmb-hd > *", "opacity: 0, y: -8", "opacity: 1, y: 0, duration: 0.35, stagger: 0.05, ease: 'd.out'", T(0.18)))
    js.append(tw(f"{S} .kmb-cmp > *", "opacity: 0, y: 10", "opacity: 1, y: 0, duration: 0.35, stagger: 0.05, ease: 'd.out'", T(0.25)))
    js.append(tw(f"{S} .kmb-row:not(.kmb-live), {S} .kmb-sep:not(.kmb-live), {S} .kmb-rcpt:not(.kmb-live)", "opacity: 0, y: 14",
                 "opacity: 1, y: 0, duration: 0.38, stagger: 0.05, ease: 'd.out'", T(0.22)))
    if last_me >= 0 and last_me < live0:
        js.append(tw(f"{S} .kmb-rcpt .r1", "opacity: 0", "opacity: 1, duration: 0.2", T(0.5)))
    # 3. agir : les messages en direct
    t = 0.78
    cur = off(0)
    arrivals = []
    for j in range(L):
        i = live0 + j
        m = msgs[i]
        tgt = off(j + 1)
        if m["me"]:
            tl_ = min(0.5, 0.022 * len(m["text"]) + 0.16)
            js.append(tw(f"{S} .kmb-phd", "opacity: 1", "opacity: 0, duration: 0.08", T(t)))
            js.append(tw(f"{S} .kmb-mic", "opacity: 1, scale: 1", "opacity: 0, scale: 0.5, duration: 0.12", T(t)))
            js.append(tw(f"{S} .kmb-snd", "opacity: 0, scale: 0.4", "opacity: 1, scale: 1, duration: 0.3, ease: 'd.pop'", T(t + 0.05)))
            js.append(tw(f"{S} .kmb-caret", "opacity: 0", "opacity: 1, duration: 0.05", T(t)))
            js.append(_type_js(f"{S} .kmb-q", m["text"], T(t), tl_ * f, (tl_ + 0.14) * f))
            ts = t + tl_ + 0.1
            js.append(tw(f"{S} .kmb-snd", "scale: 1", "scale: 0.78, duration: 0.07, yoyo: true, repeat: 1, ease: 'd.inOut'", T(ts - 0.06)))
            js.append(tw(f"{S} .kmb-caret", "opacity: 1", "opacity: 0, duration: 0.05", T(ts)))
            js.append(tw(f"{S} .kmb-snd", "opacity: 1, scale: 1", "opacity: 0, scale: 0.5, duration: 0.15", T(ts + 0.04)))
            js.append(tw(f"{S} .kmb-mic", "opacity: 0, scale: 0.5", "opacity: 1, scale: 1, duration: 0.25, ease: 'd.out'", T(ts + 0.1)))
            js.append(tw(f"{S} .kmb-phd", "opacity: 0", "opacity: 1, duration: 0.2", T(ts + 0.12)))
            js.append(tw(f"{S} .kmb-th", f"y: {_r(cur)}", f"y: {_r(tgt)}, duration: 0.42, ease: 'd.out'", T(ts)))
            js.append(tw(f"{S} .kmb-row.l{j}", f"opacity: 0, y: {round(46 * k)}, scale: 0.72, transformOrigin: '100% 100%'",
                         "opacity: 1, y: 0, scale: 1, duration: 0.5, ease: 'd.pop'", T(ts)))
            ta = ts
        else:
            tH = min(chunk[j], (LH + 2 * PY + 12)) * k
            js.append(tw(f"{S} .kmb-th", f"y: {_r(cur)}", f"y: {_r(cur - tH)}, duration: 0.3, ease: 'd.out'", T(t)))
            js.append(tw(f"{S} .kmb-typ", "opacity: 0, scale: 0.5, transformOrigin: '0% 100%'", "opacity: 1, scale: 1, duration: 0.32, ease: 'd.pop'", T(t)))
            js += _dots_js(f"{S} .kmb-typ", T(t + 0.1), 0.5 * f)
            ta = t + 0.62
            js.append(tw(f"{S} .kmb-typ", "opacity: 1, scale: 1", "opacity: 0, scale: 0.6, duration: 0.14, ease: 'd.in'", T(ta - 0.04)))
            js.append(tw(f"{S} .kmb-th", f"y: {_r(cur - tH)}", f"y: {_r(tgt)}, duration: 0.36, ease: 'd.out'", T(ta)))
            js.append(tw(f"{S} .kmb-row.l{j}", "opacity: 0, scale: 0.6, transformOrigin: '0% 100%'", "opacity: 1, scale: 1, duration: 0.5, ease: 'd.pop'", T(ta)))
            js.append(tw(f"{S} .kmb-row.l{j} .kmb-av", "scale: 0", "scale: 1, duration: 0.4, ease: 'd.pop'", T(ta + 0.06)))
        extra = [f"{S} .kmb-{c}.l{j}" for c in ("sep", "rcpt") if f'kmb-{c} kmb-live l{j}"' in thread]
        if extra:
            js.append(tw(", ".join(extra), "opacity: 0", "opacity: 1, duration: 0.25, ease: 'd.out'", T(ta + 0.05)))
        if i == last_me:
            js.append(tw(f"{S} .kmb-rcpt .r1", "opacity: 0, y: 6", "opacity: 1, y: 0, duration: 0.25, ease: 'd.out'", T(ta + 0.2)))
        arrivals.append(ta)
        cur = tgt
        t = ta + (0.36 if j + 1 < L and not msgs[i + 1]["me"] else 0.3)
    tp = (arrivals[-1] if arrivals else 0.9) + 0.28
    # 4. payoff : la caméra s'approche du message clé, il se soulève, la réaction pop, « Lu »
    if n:
        hh, nl, bw = geo[key]
        ki = next(r for r in range(len(rows)) if "kmb-key" in rows[r][0])
        below = sum(rows[r][1] for r in range(ki + 1, len(rows)))
        ky = vp - 10 - below - (nl * LH + 2 * PY) / 2
        kx = (393 - 12 - bw / 2) if msgs[key]["me"] else (44 + bw / 2)
        px, py = _pt(g, kx, ky)
        Sc = 1.6
        push = _cam(g, Sc, px, py, W * 0.5, _qy(g, 0.56))
        mx, my = _pt(g, 196.5, vp * 0.7)
        mid = _cam(g, 1.16, mx, my, W * 0.5, _qy(g, 0.52))
        js.append(tw(f"{S} .kmb-cam", _cam_center(g, 1), mid + f", duration: {round(max(0.4, tp - 1.3) * f, 3)}, ease: 'd.inOut'", T(1.1)))
        js.append(tw(f"{S} .kmb-cam", mid, push + ", duration: 0.9, ease: 'd.inOut'", T(tp - 0.2)))
        js.append(tw(f"{S} .kmb-phone", "rotationY: -14, rotationX: 6", "rotationY: -5, rotationX: 2, duration: 0.9, ease: 'd.inOut'", T(tp - 0.2)))
        js.append(tw(f"{S} .kmb-key .kmb-bb", "scale: 1, boxShadow: '0 0 0 rgba(0,0,0,0)'",
                     f"scale: 1.05, boxShadow: '0 {round(10 * k)}px {round(24 * k)}px rgba(0,0,0,.18)', duration: 0.4, ease: 'd.pop'", T(tp + 0.05)))
        js.append(tw(f"{S} .kmb-tap", "scale: 0, rotation: -25", "scale: 1, rotation: 0, duration: 0.55, ease: 'd.pop'", T(tp + 0.3)))
        js.append(tw(f"{S} .kmb-tap .kmb-rip", "scale: 0.6, opacity: 0.7", "scale: 2.4, opacity: 0, duration: 0.5, ease: 'd.out'", T(tp + 0.34)))
        js.append(tw(f"{S} .kmb-row:not(.kmb-key):not(.kmb-rcpt)", "opacity: 1", "opacity: 0.62, duration: 0.4, ease: 'd.out'", T(tp + 0.2)))
        if last_me >= 0:
            js.append(tw(f"{S} .kmb-rcpt .r1", "yPercent: 0, opacity: 1", "yPercent: -100, opacity: 0, duration: 0.25, ease: 'd.in'", T(tp + 0.15)))
            js.append(tw(f"{S} .kmb-rcpt .r2", "yPercent: 100, opacity: 0", "yPercent: 0, opacity: 1, duration: 0.3, ease: 'd.out'", T(tp + 0.22)))
        js.append(tw(f"{S} .kmb-glare", "xPercent: 0", "xPercent: 40, duration: 0.9, ease: 'd.inOut'", T(tp + 0.2)))
        # 5. respirer : léger recul
        back = _cam(g, Sc - 0.12, px, py, W * 0.5, _qy(g, 0.56))
        js.append(tw(f"{S} .kmb-cam", push, back + ", duration: 0.9, ease: 'd.inOut'", T(tp + 0.85)))
        js += _drift(S, T, d, f, tp + 0.85, g, -5, 2)
    return html, js


# ---------------------------------------------------------------- notifs
def notifs(b, sid, s0, d, W, ph, u, esc):
    """Écran verrouillé qui s'allume ; les notifications tombent du haut et s'empilent en ressort, les précédentes
    reculent ; les plus anciennes se rangent en pile sous un compteur « +N » qui roule ; la dernière sort de l'écran et
    s'agrandit vers la caméra au payoff."""
    g = _geo(W, ph, u)
    k, S = g["k"], f"#{sid}"
    f = max(0.45, min(1.0, d / 3.4))
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731
    its = [it if isinstance(it, dict) else {"texte": str(it)} for it in b.get("items", [])][:6]
    n = len(its)
    rng = random.Random(f"{sid}-notifs")
    today = datetime.date.today()
    date = str(b.get("date") or f"{JOURS[today.weekday()]} {today.day} {MOIS[today.month]}")
    date = esc(date[:1].upper() + date[1:])
    clock = esc(_clock(b.get("time", "9:41")))
    plus = int(b.get("plus", b.get("more", 0)) or 0)

    FS = 15.5 * UF
    LH = FS * 1.24
    X, NW, PAD = 10, 373, 14
    TXW = NW - 66 - PAD
    Y0, GAP, V = 232, 8, 3
    hs, cards = [], []
    try:
        import panel as _pn
    except Exception:  # noqa: BLE001
        _pn = None
    for i, it in enumerate(its):
        app = str(it.get("app", "")).strip()
        title = _glue(it.get("titre") or it.get("title") or app)
        text = _glue(it.get("texte") or it.get("text") or "")
        nl = min(2, _wrap(text, FS, TXW)[0]) if text else 0
        h = PAD * 2 + LH + nl * LH
        hs.append(h)
        slug = re.sub(r"[^a-z0-9]", "", app.lower())
        bg, fg = APPS.get(slug, ("var(--kmb-acc)", "var(--kmb-on)"))
        ic = str(it.get("icon") or (f"logo:{slug}" if slug else ""))
        svg = ""
        if ic and _pn is not None:
            try:
                svg = _pn.icon(ic)
            except Exception:  # noqa: BLE001
                svg = ""
        logo = f'<span class="kmb-lg">{svg}</span>' if svg else f'<b>{esc(_initials(app or title))}</b>'
        cards.append((f'<span class="kmb-ai" style="background:{bg};color:{fg}">{logo}</span><div class="kmb-nx"><div class="kmb-nh">'
                      f'<b>{esc(title)}</b><time>{esc(it.get("heure") or it.get("time") or "maintenant")}</time></div>'
                      + (f'<p style="-webkit-line-clamp:{nl}">{esc(text)}</p>' if text else "") + '</div>'))

    def state(i, j):
        """(y, échelle, opacité) de la carte i une fois la carte j arrivée (points)."""
        s = j - i
        if s < V:
            y = Y0 + sum(hs[m] + GAP for m in range(i + 1, j + 1))
            return y, 1 - 0.025 * s, 1 - 0.07 * s
        a = j - (V - 1)
        ya = Y0 + sum(hs[m] + GAP for m in range(a + 1, j + 1))
        dd = s - V + 1
        return ya + hs[a] - hs[i] + 9 * min(dd, 3), 1 - 0.025 * (V - 1) - 0.045 * dd, (0.75, 0.45)[dd - 1] if dd <= 2 else 0

    def hidden(j):
        return max(0, j + 1 - V)

    def pill_y(j):
        a = max(0, j - (V - 1))
        ya = Y0 + sum(hs[m] + GAP for m in range(a + 1, j + 1))
        return ya + hs[a] + 9 * min(2, hidden(j)) + 14

    nmax = max([hidden(n - 1) + plus, 1])
    ndig = len(str(nmax))
    cards_html = "".join(f'<div class="kmb-nt n{i}" style="left:{_r(X * k)}px;width:{_r(NW * k)}px;height:{_r(hs[i] * k)}px;z-index:{10 + i};'
                         f'transform:translateY({_r(-(hs[i] + 40) * k)}px)">{c}</div>' for i, c in enumerate(cards))
    hid = ' style="width:0"'
    roll = "".join(f'<span class="kmb-rd"{hid if q_ < ndig - 1 else ""}><span class="kmb-rc">'
                   f'{"".join(f"<i>{q}</i>" for q in range(10))}</span></span>' for q_ in range(ndig))
    pill = f'<div class="kmb-pill">{_ico("bell")}<span class="kmb-rs">+</span><span class="kmb-roll">{roll}</span></div>' if (hidden(n - 1) or plus) else ""
    screen = (f'<div class="kmb-wall" style="background:{_wall(rng)}"></div><div class="kmb-lock">{_ico("lock")}</div>'
              f'<div class="kmb-date">{date}</div><div class="kmb-clock">{clock}</div>{cards_html}{pill}'
              f'<div class="kmb-dim"></div><div class="kmb-qb l">{_ico("flash")}</div><div class="kmb-qb r">{_ico("camera")}</div>'
              + _status("", True) + _island() + '<div class="kmb-off"></div>')
    pop = ""
    if n:
        pop = (f'<div class="kmb-nt kmb-pop" style="left:{_r(g["o"] + X * k)}px;top:{_r(g["o"] + Y0 * k)}px;width:{_r(NW * k)}px;'
               f'height:{_r(hs[-1] * k)}px">{cards[-1]}<div class="kmb-sheen"></div></div>')
    html = _stage(g, _phone(g, screen, extra=pop, light_bar=True))

    js = _open(S, T, g, 14, 5)
    # 1-2. l'écran s'allume, l'heure se pose
    js.append(tw(f"{S} .kmb-off", "opacity: 1", "opacity: 0, duration: 0.35, ease: 'd.out'", T(0.22)))
    js.append(tw(f"{S} .kmb-wall", "scale: 1.12", "scale: 1, duration: 1.1, ease: 'd.out'", T(0.22)))
    js.append(tw(f"{S} .kmb-lock, {S} .kmb-date, {S} .kmb-clock, {S} .kmb-qb, {S} .kmb-sb", "opacity: 0, y: -10",
                 "opacity: 1, y: 0, duration: 0.45, stagger: 0.05, ease: 'd.out'", T(0.28)))
    # 3. agir : arrivées en ressort, les précédentes reculent, les anciennes se rangent sous le compteur
    sp = min(0.42, 1.35 / max(1, n))
    t0 = 0.6
    shown = 0
    for j in range(n):
        tj = t0 + j * sp
        y, sc, op = state(j, j)
        js.append(tw(f"{S} .n{j}", "autoAlpha: 0", "autoAlpha: 1, duration: 0.18, ease: 'none'", T(tj)))
        js.append(tw(f"{S} .n{j}", f"y: {_r(-(hs[j] + 40) * k)}, scale: 0.9, transformOrigin: '50% 100%'",
                     f"y: {_r(y * k)}, scale: 1, duration: 0.6, ease: 'd.pop'", T(tj)))
        for i in range(j):
            y1, s1, o1 = state(i, j - 1)
            y2, s2, o2 = state(i, j)
            js.append(tw(f"{S} .n{i}", f"y: {_r(y1 * k)}, scale: {_r(s1)}, opacity: {_r(o1)}",
                         f"y: {_r(y2 * k)}, scale: {_r(s2)}, opacity: {_r(o2)}, duration: 0.55, ease: 'd.pop'", T(tj + 0.03 * (j - i))))
            if j - i == V:  # rangée dans la pile : on n'en voit plus que le bord
                js.append(tw(f"{S} .n{i} > *", "autoAlpha: 1", "autoAlpha: 0, duration: 0.2, ease: 'd.out'", T(tj)))
        hj = hidden(j)
        if pill and hj > 0:
            if shown == 0:
                js.append(tw(f"{S} .kmb-pill", f"opacity: 0, scale: 0.6, y: {_r(pill_y(j) * k)}", f"opacity: 1, scale: 1, y: {_r(pill_y(j) * k)}, "
                             "duration: 0.45, ease: 'd.pop'", T(tj + 0.12)))
            else:
                js.append(tw(f"{S} .kmb-pill", f"y: {_r(pill_y(j - 1) * k)}", f"y: {_r(pill_y(j) * k)}, duration: 0.5, ease: 'd.pop'", T(tj + 0.05)))
            js += _count_js(S, shown, hj, ndig, T(tj + 0.14))
            shown = hj
    tp = t0 + max(0, n - 1) * sp + 0.5
    # caméra : approche lente pendant les arrivées
    ly = Y0 + 120
    cx, cy = _pt(g, 196.5, ly)
    mid = _cam(g, 1.1, cx, cy, W * 0.5, _qy(g, 0.5))
    js.append(tw(f"{S} .kmb-cam", _cam_center(g, 1), mid + ", duration: 1.3, ease: 'd.inOut'", T(0.95)))
    if n:
        # 4. payoff : la dernière quitte l'écran (copie posée au même pixel, hors de l'écran) et vient vers la caméra
        px, py = _pt(g, 196.5, Y0 + hs[-1] / 2)
        Sc = 1.42
        push = _cam(g, Sc, px, py, W * 0.5, _qy(g, 0.44))
        js.append(tw(f"{S} .kmb-cam", mid, push + ", duration: 0.85, ease: 'd.inOut'", T(tp - 0.15)))
        js.append(tw(f"{S} .kmb-phone", "rotationY: 14, rotationX: 5", "rotationY: 7, rotationX: 3, duration: 0.85, ease: 'd.inOut'", T(tp - 0.15)))
        js.append(tw(f"{S} .kmb-pop", "autoAlpha: 0", "autoAlpha: 1, duration: 0.01", T(tp)))
        js.append(tw(f"{S} .n{n - 1}", "autoAlpha: 1", "autoAlpha: 0, duration: 0.01", T(tp + 0.02)))
        js.append(tw(f"{S} .kmb-pop", "z: 1, scale: 1, y: 0, boxShadow: '0 0 0 rgba(0,0,0,0)'",
                     f"z: {round(70 * u)}, scale: 1.12, y: {-round(10 * k)}, boxShadow: '0 {round(30 * u)}px {round(60 * u)}px rgba(0,0,0,.45)', "
                     "duration: 0.65, ease: 'd.pop'", T(tp)))
        js.append(tw(f"{S} .kmb-dim", "opacity: 0", "opacity: 1, duration: 0.45, ease: 'd.out'", T(tp)))
        js.append(tw(f"{S} .kmb-pop .kmb-sheen", "xPercent: -160", "xPercent: 260, duration: 0.85, ease: 'd.inOut'", T(tp + 0.25)))
        if pill and plus:
            js += _count_js(S, shown, hidden(n - 1) + plus, ndig, T(tp + 0.2), dur=0.8)
        js.append(tw(f"{S} .kmb-pop", f"z: {round(70 * u)}", f"z: {round(55 * u)}, duration: 0.9, ease: 'd.inOut'", T(tp + 0.8)))
        back = _cam(g, Sc - 0.1, px, py, W * 0.5, _qy(g, 0.44))
        js.append(tw(f"{S} .kmb-cam", push, back + ", duration: 0.9, ease: 'd.inOut'", T(tp + 0.8)))
        js += _drift(S, T, d, f, tp + 0.8, g, 7, 3)
    return html, js


def _count_js(S, a, b_, ndig, t, dur=0.45):
    """Compteur « +N » : chaque colonne roule du chiffre d'avant au nouveau (zéros de tête cachés)."""
    sa, sb = str(a).rjust(ndig, "0"), str(b_).rjust(ndig, "0")
    out = []
    for j in range(ndig):
        if sa[j] != sb[j]:
            out.append(f'  tl.fromTo(document.querySelectorAll("{S} .kmb-pill .kmb-rc")[{j}], {{ yPercent: {-10 * int(sa[j])} }}, '
                       f'{{ yPercent: {-10 * int(sb[j])}, duration: {round(dur + 0.08 * (ndig - 1 - j), 3)}, ease: "d.pop", immediateRender: false }}, {t});')
        lead_a, lead_b = j < ndig - len(str(a)), j < ndig - len(str(b_))
        if lead_a != lead_b:
            w_a, w_b = ("0", "'0.6em'") if lead_a else ("'0.6em'", "0")
            out.append(f'  tl.fromTo(document.querySelectorAll("{S} .kmb-pill .kmb-rd")[{j}], {{ width: {w_a} }}, '
                       f'{{ width: {w_b}, duration: 0.3, ease: "d.out", immediateRender: false }}, {t});')
    return out


# ---------------------------------------------------------------- island
def island(b, sid, s0, d, W, ph, u, esc):
    """Dynamic Island en activité en direct : la caméra plonge vers le haut du téléphone, la pastille s'élargit
    (compacte), puis se déploie (contenu, barre de progression, valeur qui roule ou décompte), retour haptique au payoff,
    puis repli en pastille compacte."""
    g = _geo(W, ph, u)
    k, S = g["k"], f"#{sid}"
    f = max(0.45, min(1.0, d / 3.4))
    T = lambda x: round(s0 + x * f, 3)  # noqa: E731
    kind = str(b.get("kind", "livraison")).lower()
    kind = {"delivery": "livraison", "timer": "minuteur", "payment": "paiement"}.get(kind, kind)
    if kind not in ("livraison", "minuteur", "paiement"):
        kind = "livraison"
    label = _glue(b.get("label") or {"livraison": "Livraison", "minuteur": "Minuteur", "paiement": "Paiement reçu"}[kind])
    value = str(b.get("value", "")).strip()
    sub = _glue(b.get("sub", ""))
    prog = b.get("progress")
    if prog is not None:
        prog = float(prog)
        prog = max(0.0, min(1.0, prog / 100 if prog > 1 else prog))
    clock = esc(_clock(b.get("time", "9:41")))
    rng = random.Random(f"{sid}-home")

    # écran d'accueil : icônes abstraites (dégradés à graine fixe), libellés neutres, dock
    apps = []
    for r_ in range(6):
        for c_ in range(4):
            h_ = rng.choice((8, 24, 200, 215, 265, 140, 330, 35, 190, 290))
            sh = rng.choice(("c", "s", "r", "c", "d"))
            apps.append(f'<i class="kmb-app" data-rc="{r_ + c_}" style="left:{_r((27 + c_ * 91) * k)}px;top:{_r((74 + r_ * 104) * k)}px;'
                        f'background:linear-gradient(160deg,hsl({h_},68%,63%),hsl({h_ + 12},62%,47%))"><b class="g{sh}"></b></i>'
                        f'<s class="kmb-al" data-rc="{r_ + c_}" style="left:{_r((27 + c_ * 91 + 32 - 19) * k)}px;top:{_r((74 + r_ * 104 + 70) * k)}px;'
                        f'width:{_r(rng.randint(26, 40) * k)}px"></s>')
    dock = "".join(f'<i class="kmb-app" style="left:{_r((27 + c_ * 91 - 12) * k)}px;top:{_r(16 * k)}px;'
                   f'background:linear-gradient(160deg,hsl({h_},65%,62%),hsl({h_ + 10},60%,46%))"><b class="g{sh}"></b></i>'
                   for c_, (h_, sh) in enumerate(((135, "c"), (210, "s"), (5, "r"), (45, "d"))))
    home = (f'<div class="kmb-wall" style="background:{_wall(rng)}"></div><div class="kmb-home">{"".join(apps)}</div>'
            f'<div class="kmb-dots"><i class="on"></i><i></i><i></i></div><div class="kmb-dock">{dock}</div>')

    icon = {"livraison": "bag", "minuteur": "timer", "paiement": "check"}[kind]
    FSV = 30 * UF
    vw = _textw(value, 12.5 * UF) if value else 0
    CW = min(252, 126 + 2 * max(34, vw + 14))
    fsc = round(min(12.5 * UF, ((CW - 126) / 2 - 14) / max(0.1, _textw(value, 1))), 2) if value else 12
    EW, EH = 371, (166 if prog is not None else 112)
    ibox = f'<span class="kmb-xi k-{kind}">{_ico(icon)}</span>'
    if kind == "paiement" and value:
        vhtml = _roll_html(value, "kmb-xv kmb-vr")
    else:
        vhtml = f'<span class="kmb-xv">{esc(value)}</span>'
    bar = ""
    if prog is not None:
        ends = f'<span class="kmb-pe">{_ico("home")}</span>' if kind == "livraison" else ""
        mk = f'<span class="kmb-pm">{_ico("bike")}</span>' if kind == "livraison" else ""
        bar = (f'<div class="kmb-pb{" wl" if kind == "livraison" else ""}"><i class="kmb-pt"></i><i class="kmb-pf"></i>{mk}{ends}</div>')
    expanded = (f'<div class="kmb-ex" style="width:{_r(EW * k)}px;height:{_r(EH * k)}px"><div class="kmb-xr">{ibox}<div class="kmb-xt"><b>{esc(label)}</b>'
                + (f'<span>{esc(sub)}</span>' if sub else "") + f'</div>{vhtml}</div>{bar}<div class="kmb-sheen"></div></div>')
    compact = f'<div class="kmb-cp"><span class="kmb-ci k-{kind}">{_ico(icon)}</span><span class="kmb-cv" style="font-size:{_r(fsc * k)}px">{esc(value)}</span></div>'
    screen = home + _status(clock, True) + _island(compact + expanded)
    html = _stage(g, _phone(g, screen, light_bar=True))

    js = _open(S, T, g, -18, 7)
    js.append(f'  document.querySelectorAll("{S} .kmb-app, {S} .kmb-al").forEach(function (c) {{ var q = +(c.dataset.rc || 0); '
              f'tl.fromTo(c, {{ opacity: 0, scale: 0.6 }}, {{ opacity: 1, scale: 1, duration: 0.4, ease: "d.pop", immediateRender: false }}, {T(0.15)} + q * {round(0.03 * f, 4)}); }});')
    js.append(tw(f"{S} .kmb-dock, {S} .kmb-dots, {S} .kmb-sb", "opacity: 0, y: 12", "opacity: 1, y: 0, duration: 0.4, stagger: 0.05, ease: 'd.out'", T(0.22)))
    # caméra : plongée vers le haut du téléphone, le téléphone se redresse face à nous
    ix, iy = _pt(g, 196.5, 11 + EH / 2)
    Sc = round(min(2.15, 0.7 * W / (EW * k)), 3)
    push = _cam(g, Sc, ix, iy, W * 0.5, _qy(g, 0.4))
    js.append(tw(f"{S} .kmb-cam", _cam_center(g, 1), push + ", duration: 0.95, ease: 'd.inOut'", T(0.35)))
    js.append(tw(f"{S} .kmb-phone", "rotationY: -18, rotationX: 7", "rotationY: -4, rotationX: 2, duration: 0.95, ease: 'd.inOut'", T(0.35)))
    js.append(tw(f"{S} .kmb-home, {S} .kmb-dock, {S} .kmb-dots", "opacity: 1", "opacity: 0.5, duration: 0.6, ease: 'd.out'", T(0.8)))
    # 3. agir : anticipation, pastille compacte, puis déploiement (la barre d'état s'efface comme sur iOS)
    I = f"{S} .kmb-isl"
    w0, h0, r0 = _r(126 * k), _r(37 * k), _r(18.5 * k)
    wc = _r(CW * k)
    we, he, re_ = _r(EW * k), _r(EH * k), _r(46 * k)
    js.append(tw(I, "scaleX: 1, scaleY: 1", "scaleX: 0.92, scaleY: 1.1, duration: 0.09, yoyo: true, repeat: 1, ease: 'd.inOut'", T(0.5)))
    js.append(tw(I, f"width: {w0}, height: {h0}, borderRadius: {r0}", f"width: {wc}, height: {h0}, borderRadius: {r0}, duration: 0.45, ease: 'd.pop'", T(0.62)))
    js.append(tw(f"{S} .kmb-cp", "autoAlpha: 0", "autoAlpha: 1, duration: 0.18, ease: 'd.out'", T(0.72)))
    js.append(tw(f"{S} .kmb-sg", "autoAlpha: 1", "autoAlpha: 0, duration: 0.15", T(0.62)))
    js.append(tw(f"{S} .kmb-ci", "scale: 0", "scale: 1, duration: 0.4, ease: 'd.pop'", T(0.72)))
    te = 1.02
    js.append(tw(f"{S} .kmb-cp", "autoAlpha: 1", "autoAlpha: 0, duration: 0.08", T(te)))
    js.append(tw(f"{S} .kmb-tm, {S} .kmb-si", "autoAlpha: 1", "autoAlpha: 0, duration: 0.12", T(te)))
    js.append(tw(I, f"width: {wc}, height: {h0}, borderRadius: {r0}", f"width: {we}, height: {he}, borderRadius: {re_}, duration: 0.6, ease: 'd.pop'", T(te)))
    js.append(tw(I, "boxShadow: '0 0 0 rgba(0,0,0,0)'", f"boxShadow: '0 {round(14 * k)}px {round(44 * k)}px rgba(0,0,0,.45)', duration: 0.6, ease: 'd.out'", T(te)))
    js.append(tw(f"{S} .kmb-ex", "autoAlpha: 0", "autoAlpha: 1, duration: 0.12", T(te + 0.1)))
    js.append(tw(f"{S} .kmb-xi", "scale: 0, rotation: -30", "scale: 1, rotation: 0, duration: 0.5, ease: 'd.pop'", T(te + 0.14)))
    js.append(tw(f"{S} .kmb-xt > *", "opacity: 0, x: -14", "opacity: 1, x: 0, duration: 0.4, stagger: 0.06, ease: 'd.out'", T(te + 0.18)))
    js.append(tw(f"{S} .kmb-xv", "opacity: 0, y: 12", "opacity: 1, y: 0, duration: 0.4, ease: 'd.out'", T(te + 0.24)))
    tpay = te + 0.85
    if kind == "paiement":
        js.append(tw(f"{S} .kmb-xi path", "strokeDasharray: 1, strokeDashoffset: 1", "strokeDasharray: 1, strokeDashoffset: 0, duration: 0.45, ease: 'd.inOut'", T(te + 0.28)))
        js.append(tw(f"{S} .kmb-ci path", "strokeDasharray: 1, strokeDashoffset: 1", "strokeDasharray: 1, strokeDashoffset: 0, duration: 0.4, ease: 'd.inOut'", T(0.76)))
        if value:
            js += _roll_js(f"{S} .kmb-vr", value, T(te + 0.26), dur=0.75)
    if prog is not None:
        js.append(tw(f"{S} .kmb-pt", "scaleX: 0", "scaleX: 1, duration: 0.45, ease: 'd.out'", T(te + 0.22)))
        js.append(tw(f"{S} .kmb-pf", "width: '0%'", f"width: '{round(prog * 100, 1)}%', duration: 0.8, ease: 'd.inOut'", T(te + 0.3)))
        if kind == "livraison":
            js.append(tw(f"{S} .kmb-pm", "left: '0%', scale: 0", f"left: '{round(prog * 100, 1)}%', scale: 1, duration: 0.8, ease: 'd.inOut'", T(te + 0.3)))
            js.append(tw(f"{S} .kmb-pe", "opacity: 0, scale: 0.5", "opacity: 1, scale: 1, duration: 0.35, ease: 'd.pop'", T(te + 0.36)))
    if kind == "minuteur":
        m_ = re.match(r"^(?:(\d+):)?(\d{1,2}):(\d{2})$", value)
        if m_:
            secs = int(m_.group(1) or 0) * 3600 + int(m_.group(2)) * 60 + int(m_.group(3))
            t_a = T(0.72)
            span = round(max(0.2, s0 + d - t_a), 3)
            hh = bool(m_.group(1))
            js.append(f'  (function () {{ var els = document.querySelectorAll("{S} .kmb-xv, {S} .kmb-cv"), o = {{ p: 0 }};'
                      f' tl.fromTo(o, {{ p: 0 }}, {{ p: 1, duration: {span}, ease: "none", immediateRender: false, onUpdate: function () {{'
                      f' var s = Math.max(0, {secs} - Math.floor(o.p * {span} + 1e-6)), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;'
                      f' var t = {"h + ':' + String(m).padStart(2, '0')" if hh else "String(m).padStart(2, '0')"} + ":" + String(x).padStart(2, "0");'
                      f' els.forEach(function (e) {{ e.textContent = t; }}); }} }}, {t_a}); }})();')
    # 4. payoff : la valeur se pose, retour haptique, reflet sur l'île
    js.append(tw(f"{S} .kmb-xv", "scale: 1", "scale: 1.12, duration: 0.14, yoyo: true, repeat: 1, ease: 'd.inOut'", T(tpay)))
    js.append(tw(f"{S} .kmb-phone", "x: 0", f"x: {max(2, round(3 * u))}, duration: 0.045, yoyo: true, repeat: 5, ease: 'sine.inOut'", T(tpay)))
    js.append(tw(f"{S} .kmb-ex .kmb-sheen", "xPercent: -160", "xPercent: 260, duration: 0.8, ease: 'd.inOut'", T(tpay + 0.05)))
    # 5. respirer : repli en pastille compacte, recul de la caméra
    tc = tpay + 0.6
    js.append(tw(f"{S} .kmb-ex", "autoAlpha: 1", "autoAlpha: 0, duration: 0.09, ease: 'd.in'", T(tc)))
    js.append(tw(I, f"width: {we}, height: {he}, borderRadius: {re_}", f"width: {wc}, height: {h0}, borderRadius: {r0}, duration: 0.55, ease: 'd.pop'", T(tc + 0.09)))
    js.append(tw(I, f"boxShadow: '0 {round(14 * k)}px {round(44 * k)}px rgba(0,0,0,.45)'", "boxShadow: '0 0 0 rgba(0,0,0,0)', duration: 0.4", T(tc + 0.05)))
    js.append(tw(f"{S} .kmb-cp", "autoAlpha: 0", "autoAlpha: 1, duration: 0.25, ease: 'd.out'", T(tc + 0.3)))
    js.append(tw(f"{S} .kmb-tm, {S} .kmb-si", "autoAlpha: 0", "autoAlpha: 1, duration: 0.25", T(tc + 0.3)))
    back = _cam(g, round(Sc * 0.8, 3), ix, iy, W * 0.5, _qy(g, 0.42))
    js.append(tw(f"{S} .kmb-cam", push, back + ", duration: 1.0, ease: 'd.inOut'", T(tc)))
    js.append(tw(f"{S} .kmb-home, {S} .kmb-dock, {S} .kmb-dots", "opacity: 0.5", "opacity: 1, duration: 0.6, ease: 'd.out'", T(tc + 0.2)))
    js += _drift(S, T, d, f, tc + 0.5, g, -4, 2)
    return html, js


# ---------------------------------------------------------------- styles
def css(W, ph, acc, on_acc):
    """Styles de la famille mobile (préfixe kmb-). Tailles internes en points iPhone x --k (posé sur le téléphone)."""
    u = W / 1080
    r, g_, b_ = _rgb(acc)

    def p(x):
        return f"calc(var(--k) * {x}px)"
    dk = _mix(acc, "#000000", 0.38)
    return f"""
  .kmb-stage {{ position: absolute; left: 0; top: 0; overflow: hidden; --kmb-acc: {acc}; --kmb-on: {on_acc}; --kmb-acc-d: {dk};
               --kmb-acc-a: rgba({r},{g_},{b_},.62); --kmb-w1: {_mix(acc, "#0c0f22", 0.8)}; --kmb-w2: #05060c;
               text-shadow: none; color: #111; font-variant-numeric: tabular-nums; }}
  .kmb-cam {{ position: absolute; inset: 0; transform-origin: 0 0; }}
  .kmb-glow {{ position: absolute; border-radius: 50%; background: radial-gradient(closest-side, rgba({r},{g_},{b_},.30), rgba({r},{g_},{b_},0)); opacity: 0; }}
  .kmb-phone {{ position: absolute; transform-style: preserve-3d; opacity: 0;
               background: linear-gradient(135deg, #8d8d93 0%, #3b3b40 18%, #9fa0a6 38%, #2c2c30 60%, #7b7c82 82%, #47474c 100%);
               box-shadow: inset 0 0 0 1px rgba(255,255,255,.28), 0 {round(30*u)}px {round(60*u)}px rgba(0,0,0,.45), 0 {round(70*u)}px {round(120*u)}px rgba(0,0,0,.35); }}
  .kmb-slab {{ position: absolute; display: block; background: linear-gradient(90deg, #6d6d72, #2a2a2e 50%, #8a8a90); }}
  .kmb-slab.sl {{ transform-origin: 0 50%; transform: rotateY(90deg); }}
  .kmb-slab.sr {{ transform-origin: 100% 50%; transform: rotateY(-90deg); }}
  .kmb-slab.st {{ transform-origin: 50% 0; transform: rotateX(-90deg); background: linear-gradient(180deg, #8a8a90, #2a2a2e); }}
  .kmb-slab.sb {{ transform-origin: 50% 100%; transform: rotateX(90deg); background: linear-gradient(0deg, #8a8a90, #2a2a2e); }}
  .kmb-btn {{ position: absolute; display: block; border-radius: 2px; background: linear-gradient(90deg, #5a5a5f, #a3a3a8 50%, #4a4a4f); }}
  .kmb-bez {{ position: absolute; background: #050506; box-shadow: inset 0 0 0 1px rgba(255,255,255,.07); }}
  .kmb-scr {{ position: absolute; overflow: hidden; background: #fff; isolation: isolate; font-family: inherit; color: #111; letter-spacing: -0.01em; }}
  .kmb-glare {{ position: absolute; inset: 0; pointer-events: none; z-index: 60; opacity: 0;
               background: linear-gradient(118deg, rgba(255,255,255,.20) 0%, rgba(255,255,255,.05) 30%, rgba(255,255,255,0) 42%, rgba(255,255,255,0) 70%, rgba(255,255,255,.06) 100%); }}
  .kmb-i {{ width: 100%; height: 100%; display: block; }}
  .kmb-sb {{ position: absolute; left: 0; right: 0; top: 0; height: {p(54)}; z-index: 40; color: #000; font-weight: 650; font-size: {p(17)}; }}
  .kmb-sb.lt {{ color: #fff; }}
  .kmb-tm {{ position: absolute; left: 0; width: {p(104)}; top: {p(19)}; text-align: center; letter-spacing: -0.02em; }}
  .kmb-si {{ position: absolute; right: {p(20)}; top: {p(22)}; display: flex; align-items: center; gap: {p(6)}; }}
  .kmb-sg {{ width: {p(18)}; height: {p(12)}; }} .kmb-wf {{ width: {p(16)}; height: {p(12)}; }} .kmb-bt {{ width: {p(27)}; height: {p(13)}; }}
  .kmb-iw {{ position: absolute; left: 0; right: 0; top: {p(11)}; display: flex; justify-content: center; z-index: 50; }}
  .kmb-isl {{ position: relative; width: {p(126)}; height: {p(37)}; border-radius: {p(18.5)}; background: #000; overflow: hidden; flex: none; }}
  .kmb-lens {{ position: absolute; left: calc(50% + {p(38)}); top: {p(13)}; width: {p(11)}; height: {p(11)}; border-radius: 50%; z-index: 3;
              background: radial-gradient(circle at 35% 35%, #2b3a63 0%, #0d1220 55%, #050608 100%); }}
  .kmb-hi {{ position: absolute; left: 50%; bottom: {p(8)}; width: {p(140)}; height: {p(5)}; margin-left: {p(-70)}; border-radius: {p(3)}; background: #000; z-index: 55; }}
  .kmb-hi.lt {{ background: #fff; }}
  .kmb-sheen {{ position: absolute; top: -20%; bottom: -20%; left: 0; width: 40%; pointer-events: none; transform: translateX(-160%) skewX(-18deg); z-index: 9;
               background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,.55) 50%, rgba(255,255,255,0) 100%); mix-blend-mode: soft-light; }}
  .kmb-rd {{ display: inline-block; height: 1.1em; overflow: hidden; vertical-align: top;
            -webkit-mask-image: linear-gradient(180deg, transparent 0%, #000 20%, #000 80%, transparent 100%); mask-image: linear-gradient(180deg, transparent 0%, #000 20%, #000 80%, transparent 100%); }}
  .kmb-rc {{ display: block; }} .kmb-rc i {{ display: block; height: 1.1em; line-height: 1.1em; font-style: normal; text-align: center; }}
  .kmb-rs {{ display: inline-block; line-height: 1.1em; }}

  /* chat */
  .kmb-chat {{ position: absolute; inset: 0; background: #fff; }}
  .kmb-vp {{ position: absolute; left: 0; right: 0; top: 0; overflow: hidden; }}
  .kmb-th {{ position: absolute; left: 0; right: 0; bottom: {p(10)}; display: flex; flex-direction: column; }}
  .kmb-sep {{ text-align: center; font-size: {p(12*UF)}; line-height: 1.3; color: #8e8e93; padding-bottom: {p(8)}; }}
  .kmb-sep b {{ font-weight: 650; }}
  .kmb-row {{ position: relative; display: flex; flex: none; }}
  .kmb-row.them {{ justify-content: flex-start; padding-left: {p(44)}; }}
  .kmb-row.me {{ justify-content: flex-end; padding-right: {p(12)}; }}
  .kmb-bb {{ position: relative; max-width: {p(0.74*393)}; box-sizing: border-box; padding: {p(8)} {p(13)}; border-radius: {p(19)};
            font-size: {p(17*UF)}; line-height: 1.25; overflow-wrap: anywhere; }}
  .kmb-row.them .kmb-bb {{ background: #e9e9eb; color: #111; }}
  .kmb-row.me .kmb-bb {{ background: var(--kmb-acc); color: var(--kmb-on); }}
  .kmb-row.them.tail .kmb-bb {{ border-bottom-left-radius: {p(5)}; }}
  .kmb-row.me.tail .kmb-bb {{ border-bottom-right-radius: {p(5)}; }}
  .kmb-row.ab .kmb-bb {{ display: flex; flex-direction: column; justify-content: center; gap: {p(11)}; padding: 0 {p(16)}; }}
  .kmb-row.ab .kmb-bb i {{ display: block; height: {p(8)}; border-radius: {p(4)}; background: rgba(0,0,0,.12); }}
  .kmb-row.me.ab .kmb-bb i {{ background: rgba(0,0,0,.16); }}
  .kmb-row.ab .kmb-bb {{ opacity: .72; }}
  .kmb-av {{ position: absolute; left: {p(8)}; bottom: 0; width: {p(28)}; height: {p(28)}; border-radius: 50%; display: flex; align-items: center; justify-content: center;
            background: linear-gradient(180deg, #a7adba, #858a96); color: #fff; font-size: {p(11.5)}; font-weight: 700; letter-spacing: 0; }}
  .kmb-rcpt {{ position: relative; align-self: flex-end; margin-right: {p(14)}; margin-top: {p(3)}; height: {p(11.5*UF*1.3)}; font-size: {p(11.5*UF)};
              line-height: 1.3; color: #8e8e93; font-weight: 600; overflow: hidden; min-width: {p(110)}; text-align: right; }}
  .kmb-rcpt span {{ position: absolute; right: 0; top: 0; white-space: nowrap; }}
  .kmb-rcpt .r1, .kmb-rcpt .r2 {{ opacity: 0; }}
  .kmb-live {{ opacity: 0; }}
  .kmb-tap {{ position: absolute; top: {p(-25)}; width: {p(40)}; height: {p(34)}; border-radius: {p(18)}; display: flex; align-items: center; justify-content: center;
             border: {p(2.5)} solid #fff; box-sizing: content-box; transform: scale(0); z-index: 3; font-size: {p(14)}; font-weight: 800; }}
  .kmb-tap.tt {{ right: {p(-14)}; background: var(--kmb-acc); color: var(--kmb-on); }}
  .kmb-tap.tm {{ left: {p(-14)}; background: #e9e9eb; color: var(--kmb-acc-d); }}
  .kmb-tap .kmb-i {{ width: {p(20)}; height: {p(20)}; }}
  .kmb-rip {{ position: absolute; inset: {p(-4)}; border-radius: 50%; border: {p(2)} solid var(--kmb-acc); opacity: 0; }}
  .kmb-typ {{ position: absolute; left: {p(44)}; bottom: {p(10)}; opacity: 0; }}
  .kmb-typ .kmb-bb {{ display: flex; gap: {p(5)}; align-items: center; height: {p(17*UF*1.25)}; background: #e9e9eb; border-bottom-left-radius: {p(5)}; padding: {p(8)} {p(15)}; box-sizing: content-box; }}
  .kmb-typ i {{ width: {p(9)}; height: {p(9)}; border-radius: 50%; background: #8e8e93; display: block; opacity: .35; }}
  .kmb-hd {{ position: absolute; left: 0; right: 0; top: 0; height: {p(132)}; background: rgba(247,247,248,.94); border-bottom: 1px solid rgba(0,0,0,.08); z-index: 20; }}
  .kmb-bk {{ position: absolute; left: {p(8)}; top: {p(72)}; width: {p(30)}; height: {p(30)}; color: var(--kmb-acc-d); }}
  .kmb-vd {{ position: absolute; right: {p(16)}; top: {p(74)}; width: {p(30)}; height: {p(26)}; color: var(--kmb-acc-d); }}
  .kmb-hav {{ position: absolute; left: 50%; top: {p(56)}; width: {p(50)}; height: {p(50)}; margin-left: {p(-25)}; border-radius: 50%; display: flex; align-items: center;
             justify-content: center; background: linear-gradient(180deg, #a7adba, #858a96); color: #fff; font-weight: 700; font-size: {p(19)}; }}
  .kmb-hn {{ position: absolute; left: {p(40)}; right: {p(40)}; top: {p(110)}; display: flex; justify-content: center; align-items: center; gap: {p(2)};
            font-size: {p(13.5*UF)}; font-weight: 650; color: #111; white-space: nowrap; }}
  .kmb-hn .kmb-i {{ width: {p(10)}; height: {p(10)}; color: #a1a1a6; flex: none; }}
  .kmb-cmp {{ position: absolute; left: 0; right: 0; bottom: 0; height: {p(90)}; background: #fff; z-index: 20; }}
  .kmb-pl {{ position: absolute; left: {p(12)}; top: {p(10)}; width: {p(34)}; height: {p(34)}; border-radius: 50%; background: #efeff2; color: #7c7c82; padding: {p(7)}; box-sizing: border-box; }}
  .kmb-fld {{ position: absolute; left: {p(54)}; right: {p(12)}; top: {p(8)}; height: {p(38)}; border-radius: {p(19)}; border: 1px solid #d6d6db; overflow: hidden;
             font-size: {p(17*UF*0.92)}; }}
  .kmb-phd {{ position: absolute; left: {p(14)}; top: 50%; transform: translateY(-50%); color: #b5b5ba; }}
  .kmb-qw {{ position: absolute; right: {p(46)}; top: 50%; transform: translateY(-50%); min-width: calc(100% - {p(60)}); white-space: nowrap; color: #111; }}
  .kmb-caret {{ display: inline-block; width: {p(2)}; height: 1.1em; margin-left: 1px; vertical-align: -0.18em; background: var(--kmb-acc-d); opacity: 0; }}
  .kmb-mic, .kmb-snd {{ position: absolute; right: {p(4)}; top: {p(3)}; width: {p(30)}; height: {p(30)}; border-radius: 50%; box-sizing: border-box; }}
  .kmb-mic {{ color: #9a9aa0; padding: {p(5)}; }}
  .kmb-snd {{ background: var(--kmb-acc); color: var(--kmb-on); padding: {p(6)}; opacity: 0; }}

  /* notifs */
  .kmb-wall {{ position: absolute; inset: -4%; }}
  .kmb-lock {{ position: absolute; left: 50%; top: {p(60)}; width: {p(20)}; height: {p(20)}; margin-left: {p(-10)}; color: #fff; }}
  .kmb-date {{ position: absolute; left: 0; right: 0; top: {p(88)}; text-align: center; color: rgba(255,255,255,.88); font-size: {p(18*UF*0.92)}; font-weight: 600;
 }}
  .kmb-clock {{ position: absolute; left: 0; right: 0; top: {p(108)}; text-align: center; color: rgba(255,255,255,.94); font-size: {p(98)}; font-weight: 700;
               letter-spacing: -0.03em; line-height: 1; }}
  .kmb-nt {{ position: absolute; top: 0; box-sizing: border-box; padding: {p(14)}; border-radius: {p(22)}; background: rgba(246,246,248,.86); color: #111;
            display: flex; gap: {p(12)}; overflow: hidden; box-shadow: 0 {p(6)} {p(18)} rgba(0,0,0,.12); }}
  .kmb-scr .kmb-nt {{ opacity: 0; visibility: hidden; }}
  .kmb-pop {{ opacity: 0; visibility: hidden; transform: translateZ(1px); background: rgba(250,250,252,.98); }}
  .kmb-ai {{ flex: none; width: {p(40)}; height: {p(40)}; border-radius: {p(10)}; display: flex; align-items: center; justify-content: center; overflow: hidden;
            box-shadow: inset 0 0 0 1px rgba(0,0,0,.06); font-size: {p(15)}; font-weight: 800; }}
  .kmb-lg {{ width: 58%; height: 58%; display: block; }}
  .kmb-nx {{ flex: 1; min-width: 0; }}
  .kmb-nh {{ display: flex; align-items: baseline; gap: {p(8)}; font-size: {p(15.5*UF)}; line-height: 1.24; }}
  .kmb-nh b {{ flex: 1; min-width: 0; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .kmb-nh time {{ flex: none; font-size: {p(13*UF*0.92)}; color: #6e6e73; }}
  .kmb-nx p {{ margin: 0; font-size: {p(15.5*UF)}; line-height: 1.24; color: #222; display: -webkit-box; -webkit-box-orient: vertical; overflow: hidden; }}
  .kmb-pill {{ position: absolute; left: 50%; top: 0; height: {p(40)}; margin-left: {p(-56)}; min-width: {p(112)}; box-sizing: border-box; padding: 0 {p(14)};
              display: flex; align-items: center; justify-content: center; gap: {p(5)}; border-radius: {p(20)}; background: rgba(255,255,255,.24);
              box-shadow: inset 0 0 0 1px rgba(255,255,255,.25); color: #fff; font-size: {p(17*UF)}; font-weight: 750; opacity: 0; z-index: 30; }}
  .kmb-pill .kmb-i {{ width: {p(17)}; height: {p(17)}; flex: none; margin-right: {p(3)}; }}
  .kmb-roll {{ display: inline-flex; }} .kmb-pill .kmb-rd {{ width: 0.6em; }}
  .kmb-dim {{ position: absolute; inset: 0; background: rgba(4,5,10,.5); opacity: 0; z-index: 35; }}
  .kmb-qb {{ position: absolute; bottom: {p(44)}; width: {p(50)}; height: {p(50)}; border-radius: 50%; background: rgba(0,0,0,.28); color: #fff; padding: {p(14)};
            box-sizing: border-box; box-shadow: inset 0 0 0 1px rgba(255,255,255,.12); z-index: 20; }}
  .kmb-qb.l {{ left: {p(46)}; }} .kmb-qb.r {{ right: {p(46)}; }}
  .kmb-off {{ position: absolute; inset: 0; background: #000; z-index: 58; }}

  /* island */
  .kmb-home {{ position: absolute; inset: 0; }}
  .kmb-app {{ position: absolute; display: block; width: {p(64)}; height: {p(64)}; border-radius: {p(15)}; box-shadow: inset 0 1px 0 rgba(255,255,255,.3), 0 {p(2)} {p(6)} rgba(0,0,0,.18); }}
  .kmb-app b {{ position: absolute; left: 30%; top: 30%; width: 40%; height: 40%; background: rgba(255,255,255,.88); }}
  .kmb-app b.gc {{ border-radius: 50%; }} .kmb-app b.gs {{ border-radius: 22%; }}
  .kmb-app b.gr {{ border-radius: 50%; background: none; border: {p(5)} solid rgba(255,255,255,.88); box-sizing: border-box; }}
  .kmb-app b.gd {{ border-radius: 50% 50% 50% 8%; }}
  .kmb-al {{ position: absolute; display: block; height: {p(6)}; border-radius: {p(3)}; background: rgba(255,255,255,.7); }}
  .kmb-dots {{ position: absolute; left: 0; right: 0; bottom: {p(140)}; display: flex; justify-content: center; gap: {p(8)}; }}
  .kmb-dots i {{ width: {p(7)}; height: {p(7)}; border-radius: 50%; background: rgba(255,255,255,.4); }} .kmb-dots i.on {{ background: #fff; }}
  .kmb-dock {{ position: absolute; left: {p(12)}; right: {p(12)}; bottom: {p(12)}; height: {p(96)}; border-radius: {p(34)}; background: rgba(255,255,255,.2);
              box-shadow: inset 0 0 0 1px rgba(255,255,255,.14); }}
  .kmb-cp {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: space-between; padding: 0 {p(9)} 0 {p(8)}; opacity: 0; visibility: hidden; z-index: 2; }}
  .kmb-ci {{ width: {p(24)}; height: {p(24)}; border-radius: 50%; padding: {p(4.5)}; box-sizing: border-box; background: var(--kmb-acc); color: var(--kmb-on); }}
  .kmb-cv {{ color: var(--kmb-acc); font-size: {p(13.5*UF)}; font-weight: 750; letter-spacing: -0.01em; white-space: nowrap; padding-right: {p(4)}; }}
  .kmb-ex {{ position: absolute; left: 0; top: 0; opacity: 0; visibility: hidden; color: #fff; box-sizing: border-box; padding: {p(30)} {p(22)} {p(20)}; z-index: 4; }}
  .kmb-xr {{ display: flex; align-items: center; gap: {p(13)}; }}
  .kmb-xi {{ flex: none; width: {p(52)}; height: {p(52)}; border-radius: {p(15)}; padding: {p(12)}; box-sizing: border-box; background: var(--kmb-acc); color: var(--kmb-on); }}
  .kmb-ci.k-paiement, .kmb-xi.k-paiement {{ background: #30d158; color: #fff; }}
  .kmb-xt {{ flex: 1; min-width: 0; display: flex; flex-direction: column; gap: {p(3)}; }}
  .kmb-xt b {{ font-size: {p(16*UF)}; font-weight: 700; line-height: 1.12; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }}
  .kmb-ex .kmb-sheen {{ opacity: .45; }}
  .kmb-xt span {{ font-size: {p(13.5*UF)}; color: rgba(255,255,255,.6); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .kmb-xv {{ flex: none; display: inline-flex; color: var(--kmb-acc); font-size: {p(26*UF)}; font-weight: 800; letter-spacing: -0.03em; line-height: 1.1; transform-origin: 100% 50%; }}
  .kmb-pb {{ position: relative; margin-top: {p(24)}; height: {p(8)}; }}
  .kmb-pb.wl {{ margin-right: {p(34)}; }}
  .kmb-pt {{ position: absolute; inset: 0; border-radius: {p(4)}; background: rgba(255,255,255,.18); transform-origin: 0 50%; }}
  .kmb-pf {{ position: absolute; left: 0; top: 0; bottom: 0; width: 0; border-radius: {p(4)}; background: var(--kmb-acc); box-shadow: 0 0 {p(12)} rgba({r},{g_},{b_},.6); }}
  .kmb-pm {{ position: absolute; top: 50%; left: 0; width: {p(30)}; height: {p(30)}; margin: {p(-15)} 0 0 {p(-15)}; border-radius: 50%; background: var(--kmb-acc);
            color: var(--kmb-on); padding: {p(6)}; box-sizing: border-box; border: {p(2.5)} solid #000; }}
  .kmb-pe {{ position: absolute; right: {p(-36)}; top: 50%; width: {p(24)}; height: {p(24)}; margin-top: {p(-12)}; color: rgba(255,255,255,.85); opacity: 0; }}"""


TYPES = {"chat": chat, "notifs": notifs, "island": island}
