"""DÉTOURAGE DU SUJET : la personne découpée en vidéo transparente (WebM avec couche alpha), pour poser un titre géant
DERRIÈRE elle (la personne passe devant le texte, comme dans les reels tendance). Tout en local : rembg + modèle
u2net_human_seg (birefnet-portrait possible mais ~12 s par image) déjà présents dans ~/.u2net, aucun service en ligne.
Masque affiné par filtre guidé à 1440 px, lissé selon le mouvement, contours décontaminés.

  python cutout.py <job> <video> --from S --dur D [--model u2net_human_seg] [--h 960]   # test : assets/cutout/<…>.webm
  build_composition.py <job> <slug> --derriere "MONTAGE AUTO" [--derriere-mot <mot dit>]   # usage normal

Masque lissé d'une image à l'autre (pas de scintillement) et adouci sur les bords ; 2 à 3 s de vidéo = 20 à 60 s de
calcul selon le modèle. Le fichier est mis en cache (même extrait, même modèle : pas recalculé).
"""
import argparse
import hashlib
import subprocess
from pathlib import Path

import numpy as np

from common import job_dir, out

FPS = 30


def vsize(src):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                        str(src)], capture_output=True, text=True)
    w, h = r.stdout.strip().split(",")[:2]
    return int(w), int(h)


def _box(x, r):
    import cv2
    return cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1), borderType=cv2.BORDER_REFLECT)


def guided(I, p, r, eps):
    """Filtre guidé (He et al.) : le masque grossier suit les vrais bords de l'image (cheveux, épaules, doigts)."""
    mI, mp = _box(I, r), _box(p, r)
    a = (_box(I * p, r) - mI * mp) / (_box(I * I, r) - mI * mI + eps)
    b = mp - a * mI
    return _box(a, r) * I + _box(b, r)


def decontaminate(f, a):
    """Bords semi-transparents : la couleur du fond qui « bave » dans le contour est remplacée par celle du sujet voisin
    (plus de liseré clair ou coloré autour de la personne posée sur un autre fond)."""
    import cv2
    solid = (a > 0.96).astype(np.float32)
    k = max(3, int(round(f.shape[0] * 0.006)) | 1)
    num = cv2.GaussianBlur(f.astype(np.float32) * solid[..., None], (0, 0), k)
    den = cv2.GaussianBlur(solid, (0, 0), k)[..., None]
    fg = num / np.maximum(den, 1e-4)
    w = np.clip((1 - a) * 1.6, 0, 1)[..., None] * (den > 0.02)  # plus le bord est transparent, plus on corrige
    w = np.where((a > 0.01)[..., None], w, 0)
    return np.clip(f * (1 - w) + fg * w, 0, 255).astype(np.uint8)


def person_matte(job, src, start, dur, height=1440, model="u2net_human_seg"):
    """-> chemin relatif assets/cutout/<…>.webm : le sujet seul (fond transparent). Masque du modèle affiné par un filtre
    guidé à la taille de sortie (bords des cheveux), lissé dans le temps selon le mouvement (pas de traîne), contours
    décontaminés (pas de liseré), légèrement resserré (le fond ne déborde pas)."""
    import cv2
    from rembg import new_session, remove
    mt = Path(src).stat().st_mtime_ns if Path(src).exists() else 0  # source refaite (nouveau dérush) : détourage recalculé
    key = hashlib.md5(f"{src}|{mt}|{start:.3f}|{dur:.3f}|{height}|{model}|v3".encode()).hexdigest()[:10]
    d = job / "assets" / "cutout"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{Path(src).stem[:20]}-{key}.webm"
    if dst.exists():
        return f"assets/cutout/{dst.name}"
    sw, sh = vsize(src)
    H = min(height, sh)
    H -= H % 2
    W = round(sw * H / sh / 2) * 2
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src), "-vf",
                        f"fps={FPS},scale={W}:{H}:flags=lanczos", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    n = len(p.stdout) // (W * H * 3)
    frames = np.frombuffer(p.stdout[:n * W * H * 3], np.uint8).reshape(n, H, W, 3)
    sess = new_session(model)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                            "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", "-b:v", "0", "-crf", "22", "-deadline", "good",
                            "-cpu-used", "4", "-row-mt", "1", str(dst)], stdin=subprocess.PIPE)
    prev, prev_g = None, None
    small = (max(2, round(W * 512 / H / 2) * 2), 512) if H > 512 else (W, H)  # le modèle travaille en ~320 px : inutile d'aller plus haut
    r = max(3, round(H * 0.003))  # rayon court + eps petit : le bord colle à l'image sans s'étaler (pas de halo)
    for f in frames:
        m = remove(cv2.resize(f, small, interpolation=cv2.INTER_AREA), session=sess, only_mask=True)
        m = cv2.resize(np.asarray(m), (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
        q = np.clip(guided(g, m, r, 1e-4), 0, 1)
        if prev is None:
            cur = q
        else:  # lissage dans le temps : fort à l'arrêt (bords stables), faible quand ça bouge (pas de traîne)
            band = (m > 0.05) & (m < 0.95)
            mv = float(np.abs(g - prev_g)[band].mean()) if band.any() else 0.0
            k = float(np.clip(0.5 - mv * 12, 0.1, 0.5))
            cur = k * prev + (1 - k) * q
        prev, prev_g = cur, g
        a = np.clip((cur - 0.25) / 0.55, 0, 1)  # bord resserré d'un rien : le fond ne déborde pas
        rgba = np.dstack([decontaminate(f, a), (a * 255).astype(np.uint8)])
        enc.stdin.write(rgba.tobytes())
    enc.stdin.close()
    enc.wait()
    if enc.returncode != 0 or not dst.exists():
        raise RuntimeError("encodage du détourage échoué")
    return f"assets/cutout/{dst.name}"


def head_top(job, rel):
    """Haut de la tête (part de la hauteur, 0 = haut) : première ligne où le sujet occupe le centre, médiane sur l'extrait."""
    tops = []
    p = subprocess.run(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-i", str(job / rel), "-vf", "fps=4,alphaextract,scale=-2:240",
                        "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    w, h = vsize(job / rel)
    hh = 240
    ww = round(w * hh / h / 2) * 2
    n = len(p.stdout) // (ww * hh)
    for k in range(n):
        a = np.frombuffer(p.stdout[k * ww * hh:(k + 1) * ww * hh], np.uint8).reshape(hh, ww)
        mid = a[:, ww // 4: 3 * ww // 4]
        rows = np.where((mid > 128).mean(axis=1) > 0.08)[0]
        if len(rows):
            tops.append(rows[0] / hh)
    return float(np.median(tops)) if tops else 0.3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("video")
    ap.add_argument("--from", dest="start", type=float, default=0.0)
    ap.add_argument("--dur", type=float, default=2.5)
    ap.add_argument("--model", default="u2net_human_seg")
    ap.add_argument("--h", type=int, default=1440)
    a = ap.parse_args()
    job = job_dir(a.job)
    src = Path(a.video) if Path(a.video).is_absolute() else job / a.video
    rel = person_matte(job, src, a.start, a.dur, a.h, a.model)
    out(ok=True, fichier=rel)


if __name__ == "__main__":
    main()
