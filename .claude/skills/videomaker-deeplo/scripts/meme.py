"""MÈME PHOTO EN BOUCLE : une photo, deux phrases, 7 à 9 s qui se rejouent sans que la reprise se voie.

  python meme.py <job> <slug> --photo <fichier> --texte "ligne 1 | ligne 2" --texte "chute 1 | chute 2" --apercu
  python meme.py <job> <slug>                       # rendu, avec les réglages gardés dans work/<slug>_meme.json
  python meme.py <job> <slug> --musique <fichier> [--bpm 127] [--depart 7.5] [--ralentir 10]

- L'image vit sans qu'on voie d'animation : tremblement de main léger et, si on le demande, des zones qui bougent
  (`effets` : pluie, eau, scintille, feuillage). Tous les mouvements sont périodiques : la dernière image rejoint la première.
- Le texte est entier dès la première image, dans la zone sûre de la plateforme, sans couvrir de visage (mesuré).
- Avec une musique, la durée devient un nombre entier de mesures : le son boucle aussi. Sans musique, la vidéo sort muette
  (à compléter avec un son de l'application au moment de publier).

work/<slug>_meme.json : {"photo", "textes": [["ligne", ...], ...], "effets": [{"type": "pluie|eau|scintille|feuillage",
"zone": [[x, y], ...] en % de la photo, "force": 1}], "mouvement": 1, "centre": [50, 50], "position": "auto|haut|bas",
"plateforme": "tous", "duree": 8, "taille": null, "police": null, "graisse": 640,
"musique": {"fichier", "bpm", "depart", "ralentir"}}
"""
import argparse
import re
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from common import ROOT, ffmpeg_has, job_dir, out, fail, read_json, write_json

W, H, FPS = 1080, 1920, 30
MARGE = 1.035        # l'image dépasse un peu du cadre : le tremblement ne montre jamais un bord
LARGEUR = 0.86       # largeur utile du texte
TAILLE_MAX, TAILLE_MIN = 112, 74
LUFS, CRETE = -14.0, -1.0
SR = 48000
EFFETS = ("pluie", "eau", "scintille", "feuillage")
TAU = 2 * np.pi


# ---------------------------------------------------------------- photo

def load_photo(path, centre):
    """Photo recadrée en 9:16 (avec marge), à l'échelle de sortie -> (image BGR, facteur d'agrandissement, passage % -> px)."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")  # PIL : chemins accentués et photos de téléphone tournées
    src = np.asarray(im)[..., ::-1]
    sh, sw = src.shape[:2]
    bw, bh = round(W * MARGE), round(H * MARGE)
    k = max(bw / sw, bh / sh)
    img = cv2.resize(src, (max(bw, round(sw * k)), max(bh, round(sh * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LANCZOS4)
    gh, gw = img.shape[:2]
    x0 = int(np.clip(gw * centre[0] / 100 - bw / 2, 0, gw - bw))
    y0 = int(np.clip(gh * centre[1] / 100 - bh / 2, 0, gh - bh))
    lost = 1 - (bw * bh) / (gw * gh)
    return img[y0:y0 + bh, x0:x0 + bw].copy(), k, lost, lambda p: (p[0] / 100 * gw - x0, p[1] / 100 * gh - y0)


def faces(img):
    from face import MODEL
    k = 640 / img.shape[1]
    small = cv2.resize(img, (640, round(img.shape[0] * k)))
    det = cv2.FaceDetectorYN.create(str(MODEL), "", (small.shape[1], small.shape[0]), 0.7, 0.3, 50)
    _, res = det.detect(small)
    return [[float(v) / k for v in f[:4]] for f in (res if res is not None else [])]


# ---------------------------------------------------------------- mouvement

class Effet:
    """Une zone qui bouge, calculée seulement dans son rectangle."""

    def __init__(self, spec, img, to_px, rng):
        self.type, f = spec["type"], float(spec.get("force", 1))
        poly = np.int32([to_px(p) for p in spec["zone"]])
        h, w = img.shape[:2]
        mask = np.zeros((h, w), np.uint8)
        cv2.fillPoly(mask, [poly], 255)
        soft = 14 if self.type == "feuillage" else 8
        mask = cv2.GaussianBlur(cv2.erode(mask, np.ones((soft, soft), np.uint8)), (0, 0), soft * 0.8).astype(np.float32) / 255
        ys, xs = np.where(mask > 0.004)
        if not len(xs):
            fail(f"zone vide pour l'effet « {self.type} » : les points sont en % de la photo (0 à 100)")
        self.x0, self.x1, self.y0, self.y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
        self.m = mask[self.y0:self.y1, self.x0:self.x1]
        zh, zw = self.m.shape
        self.u, self.v = np.meshgrid(np.arange(zw, dtype=np.float32) + self.x0, np.arange(zh, dtype=np.float32) + self.y0)
        self.f = f

        def noise(cell):
            n = rng.standard_normal((zh // cell + 3, zw // cell + 3)).astype(np.float32)
            return cv2.resize(n, (zw, zh), interpolation=cv2.INTER_CUBIC)
        self.n = [noise(14) for _ in range(4)]
        if self.type in ("scintille", "pluie"):  # seuls les points brillants (gouttes, reflets, lumières) scintillent
            g = cv2.cvtColor(img[self.y0:self.y1, self.x0:self.x1], cv2.COLOR_BGR2GRAY).astype(np.float32)
            self.spark = cv2.GaussianBlur(np.clip((g - cv2.GaussianBlur(g, (0, 0), 9) - 6) / 45, 0, 1), (0, 0), 1.2) * self.m
            self.phase = noise(16) * 3.2
        if self.type == "pluie":
            k = max(20, round(zw * zh / 6000))
            self.drops = [(rng.uniform(0, zw), rng.uniform(0, 1), int(rng.integers(3, 7)), rng.uniform(14, 34), rng.uniform(.10, .26))
                          for _ in range(min(k, 160))]

    def apply(self, img, t):
        a, m, f = TAU * t, self.m, self.f
        n1, n2, n3, n4 = self.n
        s, c = lambda k: float(np.sin(k * a)), lambda k: float(np.cos(k * a))
        dx = dy = None
        if self.type == "eau":
            dx = m * f * (3.0 * np.sin(self.v / 9 + 3 * a) + 1.9 * np.sin(self.u / 31 + self.v / 17 - 2 * a))
            dy = m * f * (1.8 * np.sin(self.u / 23 + 2 * a) + 1.2 * np.sin(self.v / 7 - 4 * a))
        elif self.type == "feuillage":
            dx = m * f * (2.6 * np.sin(a + self.u / 210) + 1.3 * np.sin(3 * a + self.u / 90 + self.v / 140))
            dy = m * f * np.sin(2 * a + self.u / 120)
        elif self.type == "pluie":
            dx, dy = m * f * 1.4 * (n1 * s(3) + n2 * c(3)), m * f * 2.0 * (n3 * s(3) + n4 * c(3))
        z = img[self.y0:self.y1, self.x0:self.x1]
        if dx is not None:
            z = cv2.remap(img, self.u + dx.astype(np.float32), self.v + dy.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
        z = z.astype(np.float32)
        if self.type in ("scintille", "pluie"):
            z *= (1 + f * self.spark * (.55 * np.sin(3 * a + self.phase) + .35 * np.sin(5 * a + 1.7 * self.phase)))[..., None]
        if self.type == "eau":
            z *= (1 + .05 * f * m * np.sin(self.u / 18 + self.v / 8 + 3 * a))[..., None]
        if self.type == "pluie":
            zh, zw = m.shape
            lay = np.zeros((zh, zw), np.float32)
            for x, p, v, ln, o in self.drops:  # v est entier : chaque goutte retrouve sa place à la fin de la boucle
                y = ((p + v * t) % 1.0) * (zh + 40) - 40
                cv2.line(lay, (int(x), int(y)), (int(x - ln * .1), int(y + ln)), float(o * f), 1, cv2.LINE_AA)
            z += (cv2.GaussianBlur(lay, (0, 0), .8) * m)[..., None] * np.float32([175, 190, 205])
        img[self.y0:self.y1, self.x0:self.x1] = np.clip(z, 0, 255).astype(np.uint8)


def frame(base, effects, t, move):
    """L'image à l'instant t de la boucle (0 à 1) : tout est fait de sinus à fréquence entière, donc t = 1 redonne t = 0."""
    img = base.copy() if effects else base
    for e in effects:
        e.apply(img, t)
    a = TAU * t
    ang = move * np.deg2rad(.11 * np.sin(a + .6) + .05 * np.sin(2 * a))
    tx = move * (4.5 * np.sin(a) + 1.8 * np.sin(3 * a + 1))
    ty = move * (3.7 * np.sin(a + 1.9) + 1.7 * np.sin(2 * a + .4))
    bh, bw = base.shape[:2]
    c, s = np.cos(ang), np.sin(ang)
    m = np.float32([[c, -s, W / 2 + tx - c * bw / 2 + s * bh / 2], [s, c, H / 2 + ty - s * bw / 2 - c * bh / 2]])
    return cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


# ---------------------------------------------------------------- texte

def font_file(cfg):
    if cfg.get("police"):
        p = Path(cfg["police"])
        return p if p.is_absolute() else ROOT / p
    try:
        from polices import get
        return ROOT / get("Sofia Sans Extra Condensed")
    except (SystemExit, OSError):  # hors ligne au premier usage : police livrée
        return Path(__file__).resolve().parent.parent / "vendor" / "fonts" / "Anton-Regular.ttf"


def font_at(path, size, weight):
    f = ImageFont.truetype(str(path), size)
    try:
        axes = f.get_variation_axes()
        f.set_variation_by_axes([min(max(weight, a["minimum"]), a["maximum"]) if i == 0 else a["default"] for i, a in enumerate(axes)])
    except OSError:  # police non variable
        pass
    return f


def missing_glyphs(path, text):
    from fontTools.ttLib import TTFont
    cmap = TTFont(str(path), lazy=True).getBestCmap()
    return sorted({c for c in text if not c.isspace() and ord(c) not in cmap})


def text_layer(blocks, path, size, weight, y0):
    """-> (calque RGB, alpha, lignes [(x0, y0, x1, y1)])"""
    f = font_at(path, size, weight)
    step, gap, stroke = round(size * 1.09), round(size * .74), max(4, round(size * .068))
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d, y, boxes = ImageDraw.Draw(im), y0, []
    for bl in blocks:
        for line in bl:
            w = d.textlength(line, font=f)
            d.text(((W - w) / 2, y), line, font=f, fill=(255, 255, 255, 255), stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
            boxes.append([(W - w) / 2, y, (W + w) / 2, y + step])
            y += step
        y += gap
    a = np.asarray(im).astype(np.float32)
    return a[..., 2::-1], a[..., 3:] / 255, boxes, y - gap - y0


def covered(boxes, fcs):
    """Part du visage le plus touché que le texte recouvre."""
    worst = 0.0
    for x, y, w, h in fcs:
        hit = sum(max(0, min(b[2], x + w) - max(b[0], x)) * max(0, min(b[3], y + h) - max(b[1], y)) for b in boxes)
        worst = max(worst, hit / (w * h))
    return worst


def place_text(cfg, fcs):
    """La plus grande taille qui tient dans la largeur et la zone sûre sans toucher un visage ; en haut d'abord, puis en bas."""
    from face import zone_titres
    top, bot, name = zone_titres(cfg["plateforme"], H)
    top = min(top, 262)
    blocks, path, weight = cfg["textes"], font_file(cfg), cfg["graisse"]
    d = ImageDraw.Draw(Image.new("L", (8, 8)))
    f100 = font_at(path, 100, weight)
    widest = max(d.textlength(x, font=f100) for bl in blocks for x in bl)
    size0 = int(min(TAILLE_MAX, 100 * W * LARGEUR / widest))
    if cfg.get("taille"):
        size0 = int(cfg["taille"])
    if size0 < TAILLE_MIN:
        fail(f"une ligne est trop longue pour être lue sur un téléphone (taille {size0}, minimum {TAILLE_MIN}) : coupe-la avec « | »")
    spots = {"haut": ("haut",), "bas": ("bas",)}.get(cfg["position"], ("haut", "bas"))
    sizes = [size0] if cfg.get("taille") else range(size0, TAILLE_MIN - 1, -4)
    best = None
    for spot in spots:
        for size in sizes:
            h = sum(len(b) for b in blocks) * round(size * 1.09) + (len(blocks) - 1) * round(size * .74)
            if h > bot - top:
                continue
            y0 = top if spot == "haut" else bot - h
            rgb, al, boxes, _ = text_layer(blocks, path, size, weight, y0)
            c = covered(boxes, fcs)
            if best is None or c < best["couvert"] - 0.01:
                best = {"rgb": rgb, "al": al, "boxes": boxes, "taille": size, "position": spot, "couvert": c, "zone": name}
            if c <= 0.02:
                return best
    return best or fail("le texte ne tient pas dans la zone sûre : raccourcis-le (4 lignes au plus)")


# ---------------------------------------------------------------- musique

def decode(path, dst, af=None):
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vn", *(["-af", af] if af else []), "-ac", "2", "-ar", str(SR), str(dst)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        fail("musique illisible", detail=r.stderr[-300:])


def beat_grid(y):
    """(BPM, instants des temps) mesurés."""
    import librosa
    m = librosa.resample(y.mean(1).astype(np.float32), orig_sr=SR, target_sr=22050)
    tempo, beats = librosa.beat.beat_track(y=m, sr=22050, units="time")
    bpm = float(np.atleast_1d(tempo)[0])
    if len(beats) > 8:  # pente des temps : plus juste que le tempo rendu par l'estimateur
        bpm = 60 / float(np.polyfit(np.arange(len(beats)), beats, 1)[0])
    return bpm, np.asarray(beats, float), m


def best_start(m, beats, length):
    """Départ sur un temps : passage énergique dont la suite ressemble au début (la reprise s'entend moins)."""
    import librosa
    hop = 512
    rms = librosa.feature.rms(y=m, hop_length=hop)[0]
    mf = librosa.feature.mfcc(y=m, sr=22050, n_mfcc=13, hop_length=hop)
    on = librosa.onset.onset_strength(y=m, sr=22050, hop_length=hop)
    fr = lambda t: int(t * 22050 / hop)
    res = []
    for b in beats:
        a, e = fr(b), fr(b + length)
        if e + 43 >= mf.shape[1]:
            break
        head, tail = mf[:, a:a + 43], mf[:, e:e + 43]
        res.append((b, rms[a:e].mean(), -np.linalg.norm(head - tail, axis=0).mean(), on[max(0, a - 1):a + 3].max()))
    if not res:
        return 0.0
    r = np.array(res)
    z = lambda v: (v - v.mean()) / (v.std() + 1e-9)
    return float(r[np.argmax(1.2 * z(r[:, 1]) + 1.5 * z(r[:, 2]) + z(r[:, 3])), 0])


def loudness(x, work):
    """Niveau intégré (LUFS) et crête d'un extrait, mesurés sur 4 passages (une boucle de 8 s est courte pour la mesure)."""
    import soundfile as sf
    p = work / "_mesure.wav"
    sf.write(p, np.tile(x, (4, 1)), SR, subtype="PCM_24")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    p.unlink()
    tail = r[r.rfind("Summary"):]
    return float(re.search(r"I:\s*(-?[\d.]+)", tail).group(1)), float(re.search(r"Peak:\s*(-?[\d.]+)", tail).group(1))


def make_loop(job, slug, mus, wanted):
    """Extrait d'un nombre entier de mesures, étiré de moins de 0,5 % pour tomber sur un nombre entier d'images -> (wav, images, rapport)."""
    import soundfile as sf
    from scipy.signal import resample
    work = job / "work"
    src = Path(mus["fichier"])
    src = src if src.is_absolute() else job / src
    if not src.exists():
        fail(f"musique introuvable : {src}")
    full = work / f"{slug}_musique.wav"
    decode(src, full)
    y, _ = sf.read(full)
    measured, beats, m = beat_grid(y)
    bpm = float(mus.get("bpm") or measured)
    slow = float(mus.get("ralentir") or 0)
    if slow:
        if bpm - slow < 40:
            fail("ralentissement trop fort")
        k = (bpm - slow) / bpm
        decode(src, full, f"rubberband=tempo={k:.6f}" if ffmpeg_has("rubberband") else f"atempo={k:.6f}")
        y, _ = sf.read(full)
        bpm -= slow
        measured, beats, m = beat_grid(y)
    bar = 240 / bpm
    bars = max(2, 2 * round(wanted / bar / 2))  # nombre pair de mesures, au plus près de la durée voulue
    length = bars * bar
    if length > len(y) / SR:
        fail(f"musique trop courte : {len(y) / SR:.1f} s pour une boucle de {length:.1f} s")
    start = float(mus["depart"]) if mus.get("depart") is not None else best_start(m, beats, length)
    start = min(start, len(y) / SR - length)
    n = round(length * FPS)
    i, ln = round(start * SR), round(length * SR)
    x = resample(y[i:i + ln], round(n / FPS * SR))
    lufs, _ = loudness(x, work)
    g = LUFS - lufs
    for _ in range(3):  # limiteur puis mesure : le gain se corrige jusqu'au niveau visé
        z = x * 10 ** (g / 20)
        lim = 10 ** ((CRETE - .6) / 20)
        sf.write(work / "_g.wav", np.tile(z, (3, 1)), SR, subtype="FLOAT")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(work / "_g.wav"), "-af", f"alimiter=limit={lim:.4f}:level=false:attack=4:release=60",
                        "-c:a", "pcm_f32le", str(work / "_l.wav")], check=True)
        z = sf.read(work / "_l.wav")[0][len(x):2 * len(x)]  # passage du milieu : le limiteur est déjà installé, la reprise est continue
        lufs, peak = loudness(z, work)
        if abs(lufs - LUFS) < .3:
            break
        g += LUFS - lufs
    for p in ("_g.wav", "_l.wav"):
        (work / p).unlink(missing_ok=True)
    f = round(.004 * SR)  # 4 ms : pas de claquement à la reprise
    r = np.linspace(0, 1, f)[:, None]
    z[:f] *= r
    z[-f:] *= r[::-1]
    wav = work / f"{slug}_boucle.wav"
    sf.write(wav, z, SR, subtype="PCM_24")
    full.unlink(missing_ok=True)
    rep = {"bpm": round(bpm, 2), "bpm_mesure": round(measured, 2), "mesures": bars, "depart_s": round(start, 3), "lufs": lufs, "crete_db": peak}
    if mus.get("bpm") and not any(abs(measured / bpm / k - 1) < .02 for k in (.5, 1, 2)):  # moitié ou double : même pulsation
        rep["attention"] = f"le BPM donné ({bpm:.0f}) ne correspond pas au BPM mesuré ({measured:.0f}) : la boucle risque de sauter"
    return wav, n, rep


# ---------------------------------------------------------------- commande

def settings(a, job):
    f = job / "work" / f"{a.slug}_meme.json"
    cfg = read_json(f) if f.exists() else {}
    if a.photo:
        src = Path(a.photo)
        if not src.is_file():
            fail(f"photo introuvable : {a.photo}")
        dst = job / "assets" / f"{a.slug}_photo{src.suffix.lower()}"
        dst.parent.mkdir(exist_ok=True)
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        cfg["photo"] = dst.relative_to(job).as_posix()
    if a.texte:
        cfg["textes"] = [[x.strip() for x in t.split("|") if x.strip()] for t in a.texte if t.strip()]
    if a.musique:
        src = Path(a.musique)
        if not src.is_file():
            fail(f"musique introuvable : {a.musique}")
        cfg["musique"] = {"fichier": str(src.resolve())}
    for k in ("bpm", "depart", "ralentir"):
        if getattr(a, k) is not None:
            if not cfg.get("musique"):
                fail(f"--{k} demande une musique (--musique <fichier>)")
            cfg["musique"][k] = getattr(a, k)
    if a.sans_musique:
        cfg.pop("musique", None)
    for k in ("duree", "position", "plateforme", "mouvement", "taille"):
        if getattr(a, k) is not None:
            cfg[k] = getattr(a, k)
    if a.centre:
        cfg["centre"] = [float(v) for v in a.centre.split(",")]
    for k, v in {"effets": [], "mouvement": 1.0, "centre": [50, 50], "position": "auto", "plateforme": "tous", "duree": 8.0,
                 "taille": None, "police": None, "graisse": 640}.items():
        cfg.setdefault(k, v)
    if not cfg.get("photo") or not cfg.get("textes"):
        fail("il manque la photo ou le texte : --photo <fichier> --texte \"ligne 1 | ligne 2\" --texte \"chute\"")
    bad = [e.get("type") for e in cfg["effets"] if e.get("type") not in EFFETS or len(e.get("zone", [])) < 3]
    if bad:
        fail(f"effet inconnu ou zone incomplète : {bad} (types : {', '.join(EFFETS)} ; zone = 3 points au moins, en % de la photo)")
    write_json(f, cfg)
    return cfg


def main():
    ap = argparse.ArgumentParser(description="Mème photo en boucle : une photo, deux phrases, une boucle invisible.")
    ap.add_argument("job")
    ap.add_argument("slug")
    ap.add_argument("--photo", help="photo verticale (9:16 de préférence)")
    ap.add_argument("--texte", action="append", help="un bloc de texte, lignes séparées par « | » ; à répéter pour la chute")
    ap.add_argument("--duree", type=float, help="durée visée en secondes (8 par défaut ; avec musique : nombre pair de mesures le plus proche)")
    ap.add_argument("--position", choices=["auto", "haut", "bas"])
    ap.add_argument("--plateforme", choices=["tous", "reels", "tiktok", "shorts"])
    ap.add_argument("--mouvement", type=float, help="tremblement de main : 0 (fixe) à 2 (marqué), 1 par défaut")
    ap.add_argument("--taille", type=int, help="taille du texte en px (automatique par défaut)")
    ap.add_argument("--centre", help="point à garder au centre si la photo n'est pas en 9:16, en pourcents : 40,50")
    ap.add_argument("--musique", help="fichier audio dont tu as les droits")
    ap.add_argument("--bpm", type=float, help="tempo du morceau (mesuré si absent)")
    ap.add_argument("--depart", type=float, help="début de l'extrait en secondes (choisi si absent)")
    ap.add_argument("--ralentir", type=float, help="ralentit de N BPM sans changer la hauteur")
    ap.add_argument("--sans-musique", action="store_true")
    ap.add_argument("--apercu", action="store_true", help="une seule image : work/<slug>_meme.jpg")
    a = ap.parse_args()
    job = job_dir(a.job)
    (job / "work").mkdir(exist_ok=True)
    (job / "renders").mkdir(exist_ok=True)
    cfg = settings(a, job)
    base, zoom, lost, to_px = load_photo(job / cfg["photo"], cfg["centre"])
    ox, oy = (base.shape[1] - W) / 2, (base.shape[0] - H) / 2
    fcs = [[x - ox, y - oy, w, h] for x, y, w, h in faces(base)]
    lost_chars = missing_glyphs(font_file(cfg), "".join(x for b in cfg["textes"] for x in b))
    if lost_chars:
        fail(f"caractères absents de la police : {' '.join(lost_chars)} (un emoji se met dans la légende du post, pas sur l'image)")
    txt = place_text(cfg, fcs)
    y0, y1 = max(0, int(txt["boxes"][0][1]) - 12), min(H, int(txt["boxes"][-1][3]) + 40)
    rgb, al = txt["rgb"][y0:y1], txt["al"][y0:y1]
    effects = [Effet(e, base, to_px, np.random.default_rng(7 + i)) for i, e in enumerate(cfg["effets"])]
    move = float(np.clip(cfg["mouvement"], 0, 2))

    def finished(t):
        im = frame(base, effects, t, move)
        im[y0:y1] = (im[y0:y1] * (1 - al) + rgb * al).astype(np.uint8)
        return im
    notes = []
    if zoom > 1.6:
        notes.append(f"photo agrandie {zoom:.1f} fois : elle sera floue, prends-en une plus grande")
    if lost > .3:
        notes.append(f"{lost:.0%} de la photo sort du cadre 9:16 : vérifie le cadrage (--centre x,y)")
    if txt["couvert"] > .02:
        notes.append(f"le texte recouvre {txt['couvert']:.0%} d'un visage : raccourcis-le ou choisis une photo avec de la place en haut")
    text_rep = {"taille": txt["taille"], "position": txt["position"], "zone_sure": txt["zone"], "visages": len(fcs)}
    if a.apercu:
        p = job / "work" / f"{a.slug}_meme.jpg"
        p.write_bytes(cv2.imencode(".jpg", finished(0), [1, 93])[1].tobytes())
        return out(ok=True, apercu=str(p), texte=text_rep, effets=[e["type"] for e in cfg["effets"]], a_verifier=notes or None,
                   suite="REGARDE l'image, montre-la, puis relance sans --apercu")
    wav, n, son = make_loop(job, a.slug, cfg["musique"], cfg["duree"]) if cfg.get("musique") else (None, round(cfg["duree"] * FPS), None)
    dst = job / "renders" / f"{a.slug}.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           *(["-i", str(wav)] if wav else []), "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "16", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           *(["-c:a", "aac", "-b:a", "256k"] if wav else []), "-movflags", "+faststart", str(dst)]
    t0 = time.time()
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    keep = {}
    for i in range(n):
        im = finished(i / n)
        if i in (0, 1, 2, n - 1):
            keep[i] = im.astype(np.float32)
        p.stdin.write(im.tobytes())
    p.stdin.close()
    if p.wait():
        fail("encodage raté")
    diff = lambda x, y: float(np.abs(keep[x] - keep[y]).mean())
    seam, near = diff(n - 1, 0), (diff(0, 1) + diff(1, 2)) / 2
    if seam > 1.6 * near + .2:
        notes.append("la reprise de la boucle se voit")
    cover = job / "renders" / f"{a.slug}_couverture.jpg"
    cover.write_bytes(cv2.imencode(".jpg", keep[0].astype(np.uint8), [1, 93])[1].tobytes())
    out(ok=True, video=str(dst), couverture=str(cover), duree=round(n / FPS, 3), images=n, rendu_s=round(time.time() - t0, 1),
        boucle={"reprise": round(seam, 2), "entre_deux_images": round(near, 2)}, texte=text_rep, son=son, a_verifier=notes or None,
        suite="montre la vidéo ; légende du post : une phrase qui prolonge la blague" + ("" if wav else " ; vidéo muette : ajoute un son dans l'application"))


if __name__ == "__main__":
    main()
