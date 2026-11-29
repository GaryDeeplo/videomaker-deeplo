"""SYSTÈME D'ANIMATION DE LA MARQUE : un seul jeu de courbes pour toute la vidéo, réglé par la vitesse de la charte
(visual.motionStyle : « punchy » ou « doux »). Appelé par les monteurs au moment d'écrire la page ; rien à lancer.

Courbes enregistrées dans GSAP (gsap.registerEase) :
  d.out    arrivée : rapide puis posée (Bézier « expo » de la marque)
  d.inOut  déplacement d'un point à un autre
  d.in     départ (sorties)
  d.pop    arrivée avec dépassement : ressort amorti calculé (pas le rebond « back » de tous les templates)
Puis les courbes génériques écrites par les monteurs (power2/3/4.out, expo.out, back.out(…), power2/3.in, power2/3.inOut)
sont remplacées dans la page par celles de la marque : toutes les entrées d'une vidéo parlent la même langue.
Les courbes de dérive (none, sine.inOut, power1.*) restent : elles décrivent un mouvement continu, pas une entrée.
"""
import re

PRESETS = {
    # (Bézier d'arrivée, Bézier de déplacement, Bézier de départ, amortissement du ressort, pulsation)
    "punchy": ((0.16, 1.0, 0.3, 1.0), (0.7, 0.0, 0.2, 1.0), (0.55, 0.0, 0.85, 0.35), 0.55, 15.0),
    "doux": ((0.22, 1.0, 0.36, 1.0), (0.6, 0.0, 0.3, 1.0), (0.45, 0.0, 0.75, 0.4), 0.85, 10.0),
}


def prelude(style="punchy"):
    """<script> à poser juste après celui de GSAP : enregistre les courbes de la marque."""
    o, io, i, zeta, w = PRESETS.get(style if style in PRESETS else "punchy")
    return f"""<script>
  (function () {{  /* courbes de la marque (motion.py, style {style if style in PRESETS else "punchy"}) */
    function bez(x1, y1, x2, y2) {{
      function a(p1, p2) {{ return 1 - 3 * p2 + 3 * p1; }} function b(p1, p2) {{ return 3 * p2 - 6 * p1; }} function c(p1) {{ return 3 * p1; }}
      function at(t, p1, p2) {{ return ((a(p1, p2) * t + b(p1, p2)) * t + c(p1)) * t; }}
      function sl(t, p1, p2) {{ return 3 * a(p1, p2) * t * t + 2 * b(p1, p2) * t + c(p1); }}
      return function (x) {{
        if (x <= 0) return 0; if (x >= 1) return 1;
        var t = x;
        for (var k = 0; k < 8; k++) {{ var s = sl(t, x1, x2); if (Math.abs(s) < 1e-6) break; t -= (at(t, x1, x2) - x) / s; }}
        t = Math.min(1, Math.max(0, t));
        return at(t, y1, y2);
      }};
    }}
    function springN(z, w) {{
      var wd = w * Math.sqrt(1 - z * z);
      return function (p) {{
        if (p <= 0) return 0; if (p >= 1) return 1;
        var t = p * 0.9;  /* 0,9 s de ressort sur la durée du tween ; la dernière image est forcée à 1 */
        return 1 - Math.exp(-z * w * t) * (Math.cos(wd * t) + (z * w / wd) * Math.sin(wd * t));
      }};
    }}
    gsap.registerEase("d.out", bez({o[0]}, {o[1]}, {o[2]}, {o[3]}));
    gsap.registerEase("d.inOut", bez({io[0]}, {io[1]}, {io[2]}, {io[3]}));
    gsap.registerEase("d.in", bez({i[0]}, {i[1]}, {i[2]}, {i[3]}));
    gsap.registerEase("d.pop", springN({zeta}, {w}));
  }})();
</script>"""


SWAP = [
    (re.compile(r'ease:\s*"back\.out\([\d.]*\)"'), 'ease: "d.pop"'),
    (re.compile(r'ease:\s*"back\.out"'), 'ease: "d.pop"'),
    (re.compile(r'ease:\s*"(?:bounce|elastic)\.out(?:\([\d., ]*\))?"'), 'ease: "d.pop"'),
    (re.compile(r'ease:\s*"(?:power[234]|expo|circ)\.out"'), 'ease: "d.out"'),
    (re.compile(r'ease:\s*"(?:power[234]|expo|circ)\.inOut"'), 'ease: "d.inOut"'),
    (re.compile(r'ease:\s*"(?:power[234]|expo|circ)\.in"'), 'ease: "d.in"'),
]


def apply(page, vis):
    """Page HTML -> même page avec les courbes de la marque (prélude après GSAP + courbes génériques remplacées).
    visual.motionSystem: false pour garder les courbes d'origine."""
    if "courbes de la marque (motion.py" in page:  # déjà posé (les composants du kit écrivent eux-mêmes « d.out »)
        return page
    if vis.get("motionSystem") is False:  # courbes d'origine, mais les composants du kit ont besoin des d.* : prélude seul
        m = re.search(r'<script src="[^"]*gsap[^"]*"></script>', page)
        return page[:m.end()] + chr(10) + prelude(vis.get("motionStyle", "punchy")) + page[m.end():] if m else page
    m = re.search(r'<script src="[^"]*gsap[^"]*"></script>', page)
    if not m:
        return page
    page = page[:m.end()] + "\n" + prelude(vis.get("motionStyle", "punchy")) + page[m.end():]
    head, sep, body = page.partition("</head>")
    for rx, rep in SWAP:
        body = rx.sub(rep, body)
    return head + sep + body
