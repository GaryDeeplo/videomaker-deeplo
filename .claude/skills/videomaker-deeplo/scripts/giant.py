"""MOT GÉANT DERRIÈRE LA PERSONNE, PLACÉ PAR LA MESURE (montage de clips, build_footage.py « giant »).

Le détourage (cutout.person_matte) est d'abord CONTRÔLÉ : un masque qui prend un cadre entier (vignette d'appel, écran,
fenêtre : longs bords droits) ou plus de la moitié de l'image est refusé, et le mot passe devant au lieu d'être coupé
n'importe comment. Sinon la hauteur du mot est choisie en mesurant, image par image, la part du mot que la personne
cache : le mot doit rester lisible (≤ 28 % caché en moyenne, ≤ 45 % au pire, et aucune lettre cachée à plus de 25 % en
moyenne ni 55 % sur une image) et, si possible, passer derrière la tête (au moins 3 % caché, sinon l'effet ne se voit
pas). Rien n'est décidé à l'œil.

  python giant.py <job> <video> --text CODE [--from S --dur D]      # rapport seul : mode, hauteur, part cachée, raison
"""
import argparse
import subprocess
from pathlib import Path

import numpy as np

from common import job_dir, out

COVER_MEAN, COVER_MAX, COVER_MIN, LETTER_MAX, LETTER_PEAK = 0.28, 0.45, 0.03, 0.25, 0.55
MATTE_MAX = 0.55      # au-delà, le masque a pris le décor
EDGE_SPAN = 0.38      # un bord droit plus long que ça (part de la largeur ou de la hauteur) = un cadre, pas une personne
HS = 240              # hauteur de travail des masques
PERSON_MIN = 0.12     # la plus grande forme du masque doit faire au moins ça de la hauteur de l'image pour être une personne
FLAT_SPAN = 0.12      # haut du sujet tranché à plat sur plus que ça de la largeur, à l'intérieur de l'image = coupé par la source


def flat_top(m):
    """Plus long segment horizontal où le sujet commence d'un coup (haut tranché net), hors bord haut de l'image ; part de la largeur."""
    top = m[1:] & ~m[:-1]  # pixels où le masque commence en descendant
    best = 0
    for row in top[2:]:    # le bord haut de l'image (sujet coupé par le cadre du plan) est naturel : ignoré
        if row.any():
            r = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
            s, e = np.where(r == 1)[0], np.where(r == -1)[0]
            best = max(best, int((e - s).max()))
    return best / m.shape[1]


def person_height(m):
    """Hauteur (part de l'image) de la plus grande forme du masque."""
    import cv2
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    if n <= 1:
        return 0.0
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    return st[k, cv2.CC_STAT_HEIGHT] / m.shape[0]


def head_zone(frames):
    """Masque de la tête : le haut du sujet (30 % de sa hauteur) image par image ; c'est ce qu'un mot posé devant ne doit pas couvrir."""
    z = np.zeros_like(frames, dtype=bool)
    for k, a in enumerate(frames):
        rows = np.where((a > 128).any(axis=1))[0]
        if len(rows):
            y0, y1 = rows[0], rows[0] + int(0.3 * (rows[-1] - rows[0] + 1))
            z[k, y0:y1] = a[y0:y1] > 128
    return z


def alpha_frames(job, rel, fps=4):
    """Masques (0-255) de la vidéo détourée, réduits à HS px de haut."""
    from cutout import vsize
    w, h = vsize(job / rel)
    ws = round(w * HS / h / 2) * 2
    p = subprocess.run(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-i", str(job / rel), "-vf", f"fps={fps},alphaextract,scale={ws}:{HS}",
                        "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    n = len(p.stdout) // (ws * HS)
    return np.frombuffer(p.stdout[:n * ws * HS], np.uint8).reshape(n, HS, ws)


def matte_check(frames):
    """-> (ok, raison, couverture médiane). Refuse un masque qui couvre trop ou qui a de longs bords droits (un cadre)."""
    if not len(frames):
        return False, "détourage vide", 0.0
    covs, rect, flat = [], 0, 0
    for a in frames:
        m = a > 128
        covs.append(float(m.mean()))
        dy = np.abs(np.diff(m.astype(np.int8), axis=0)).mean(axis=1)  # par ligne : part des colonnes où le masque change
        dx = np.abs(np.diff(m.astype(np.int8), axis=1)).mean(axis=0)
        rect += bool(dy.max(initial=0) > EDGE_SPAN or dx.max(initial=0) > EDGE_SPAN)
        flat += flat_top(m) > FLAT_SPAN
    cov = float(np.median(covs))
    if cov > MATTE_MAX:
        return False, f"le détourage couvre {cov:.0%} de l'image (décor pris avec la personne)", cov
    if rect > 0.3 * len(frames):
        return False, "le détourage a des bords droits : il a pris un cadre (vignette, écran), pas une personne", cov
    if flat > 0.3 * len(frames):
        return False, "la personne est coupée à plat par un bord de la source (tête coupée par une vignette) : derrière, la coupe se verrait", cov
    if cov < 0.005:
        return False, "personne de détectée dans le plan", cov
    tall = float(np.median([person_height(a > 128) for a in frames]))
    if tall < PERSON_MIN:
        return False, f"le détourage n'a trouvé qu'un objet ({tall:.0%} de la hauteur), pas une personne", cov
    return True, "", cov


def word_box(text, W, H):
    """Taille de police et boîte du mot (px) : il tient dans 84 % de la largeur, même avec le léger zoom du plan."""
    fs = int(min(W * 0.333, W * 0.84 / (max(1, len(text)) * 0.66)))
    return fs, int(len(text) * 0.66 * fs), int(0.74 * fs)


def safe_y(y, fs, small_h, H, plateforme="tous"):
    """Hauteur demandée à la main ramenée dans la zone sûre de la plateforme (face.zone_titres) : le mot entier, petite
    ligne comprise, reste hors de l'interface. -> (y, note | None)."""
    from face import zone_titres
    top, bot, nom = zone_titres(plateforme, H)
    lo, hi = top + 0.4 * fs + small_h, bot - 0.37 * fs
    y2 = int(min(max(y, lo), max(lo, hi)))
    if y2 == int(y):
        return int(y), None
    return y2, f"{'remonté' if y2 < y else 'descendu'} de {abs(y2 - int(y))} px (zone sûre {nom})"


def coverage(frames, W, H, yc, bw, bh, letters=1):
    """Part du mot cachée par la personne, mot centré à yc px : (moyenne, pire image, pire lettre en moyenne, pire lettre sur
    une image). Une lettre trop cachée change le mot : « SPORT » qui perd son S se lit « PORT »."""
    hs, ws = frames.shape[1:]
    sx, sy = ws / W, hs / H
    x0, x1 = int((W - bw) / 2 * sx), int((W + bw) / 2 * sx)
    y0, y1 = int((yc - bh / 2) * sy), int((yc + bh / 2) * sy)
    if y0 < 0 or y1 > hs:
        return 1.0, 1.0, 1.0, 1.0
    m = frames[:, y0:y1, x0:x1] > 128
    c = m.mean(axis=(1, 2))
    cols = [cc for cc in np.array_split(np.arange(m.shape[2]), max(1, letters)) if len(cc)]
    per = np.stack([m[:, :, cc].mean(axis=(1, 2)) for cc in cols])  # lettre x image
    return float(c.mean()), float(c.max()), float(per.mean(axis=1).max()), float(per.max())


def place(job, video_rel, start, dur, text, W, H, mode="auto", avoid=((0.0, 0.18), (0.86, 1.0))):
    """-> {"mode": "behind"|"front", "y": centre px, "fs", "cutout": rel|None, "cache": part cachée, "raison"}.
    avoid : bandes de hauteur (part de H) où le mot ne va pas (horloge / titres en haut, interface Instagram en bas)."""
    fs, bw, bh = word_box(text, W, H)
    cands = [int(H * f) for f in np.arange(0.2, 0.84, 0.0125)
             if all(not (lo * H < H * f + bh / 2 and H * f - bh / 2 < hi * H) for lo, hi in avoid)]
    res = {"fs": fs, "cutout": None}
    from cutout import person_matte
    try:
        rel = person_matte(job, job / video_rel, start, dur)
    except Exception as e:  # pas de rembg, vidéo illisible : devant
        return {**res, "mode": "front", "y": int(H * 0.42), "cache": 0, "raison": f"devant : détourage impossible ({e})"}
    frames = alpha_frames(job, rel)
    ok, why, _ = matte_check(frames)
    if mode == "front":  # devant demandé : placé quand même hors de la tête, sur la zone calme
        return {**res, "mode": "front", "y": front_y(job, video_rel, start, dur, frames if ok else frames[:0], cands, W, H, bw, bh), "cache": 0,
                "raison": "devant (demandé)"}
    scored = [(yc, *coverage(frames, W, H, yc, bw, bh, len(text))) for yc in cands]
    if not ok:
        return {**res, "mode": "front", "y": front_y(job, video_rel, start, dur, frames, cands, W, H, bw, bh), "cache": 0, "raison": f"devant : {why}"}
    good = [s for s in scored if s[1] <= COVER_MEAN and s[2] <= COVER_MAX and s[3] <= LETTER_MAX and s[4] <= LETTER_PEAK]
    behind = [s for s in good if s[1] >= COVER_MIN]
    if behind:  # le plus d'effet « derrière » qui reste lisible ; à égalité, le plus haut (le mot coiffe la personne)
        yc, cm = max(behind, key=lambda s: (round(s[1], 2), -s[0]))[:2]
        return {**res, "mode": "behind", "y": yc, "cutout": rel, "cache": round(cm, 2), "raison": f"derrière, {cm:.0%} du mot caché"}
    if good:  # la personne n'atteint jamais le mot : derrière quand même, au plus près d'elle
        yc, cm = max(good, key=lambda s: (s[1], -abs(s[0] - H * 0.4)))[:2]
        return {**res, "mode": "behind", "y": yc, "cutout": rel, "cache": round(cm, 2), "raison": "derrière (la personne ne passe pas devant le mot)"}
    cm = min(s[1] for s in scored)  # partout trop caché : devant, là où il gêne le moins
    return {**res, "mode": "front", "y": front_y(job, video_rel, start, dur, frames, cands, W, H, bw, bh), "cache": 0,
            "raison": f"devant : derrière, il serait caché à {cm:.0%} au mieux"}


def busy(job, video_rel, start, dur, W, H, cands, bw, bh):
    """Détail de l'image sous le mot (gradient moyen, 0-1) pour chaque hauteur : un texte posé devant se lit mieux sur une zone calme."""
    import cv2
    from cutout import vsize
    w, h = vsize(job / video_rel)
    ws = round(w * HS / h / 2) * 2
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(job / video_rel), "-vf",
                        f"fps=2,scale={ws}:{HS}", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    n = len(p.stdout) // (ws * HS)
    if not n:
        return {yc: 0.0 for yc in cands}
    g = np.frombuffer(p.stdout[:n * ws * HS], np.uint8).reshape(n, HS, ws).astype(np.float32) / 255
    e = np.stack([np.hypot(cv2.Sobel(f, cv2.CV_32F, 1, 0), cv2.Sobel(f, cv2.CV_32F, 0, 1)) for f in g]).mean(axis=0)
    sx, sy = ws / W, HS / H
    x0, x1 = int((W - bw) / 2 * sx), int((W + bw) / 2 * sx)
    return {yc: float(e[max(0, int((yc - bh / 2) * sy)):int((yc + bh / 2) * sy), x0:x1].mean()) for yc in cands}


def front_y(job, video_rel, start, dur, frames, cands, W, H, bw, bh):
    """Hauteur d'un mot posé devant : jamais sur la tête (haut du sujet détouré), puis sur la zone la plus calme de l'image."""
    hz = head_zone(frames) * np.uint8(255) if len(frames) else None
    bz = busy(job, video_rel, start, dur, W, H, cands, bw, bh)
    head = {yc: (coverage(hz, W, H, yc, bw, bh)[0] if hz is not None else 0.0) for yc in cands}
    return min(cands, key=lambda yc: (round(head[yc], 2), round(bz[yc], 3), abs(yc - H * 0.5)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("video", help="vidéo du plan à la taille finale (assets/footage/…), chemin relatif au job")
    ap.add_argument("--text", required=True)
    ap.add_argument("--from", dest="start", type=float, default=0.0)
    ap.add_argument("--dur", type=float, default=2.5)
    ap.add_argument("--size", default="1080x1920")
    a = ap.parse_args()
    job = job_dir(a.job)
    W, H = (int(x) for x in a.size.split("x"))
    out(ok=True, **place(job, a.video, a.start, a.dur, a.text, W, H))


if __name__ == "__main__":
    main()
