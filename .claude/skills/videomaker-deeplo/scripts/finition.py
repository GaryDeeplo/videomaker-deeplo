"""FINITION DE L'IMAGE : balance des blancs et courbe de base des rushs, nettoyage des petites sources avant
agrandissement, passe de finition du master (débandage, grain fin, encodage soigné). Appelé par build_cut.py (rushs)
et finalize.py (master) ; rien à lancer à part.

  visual.grade : "auto" (défaut) | false   balance des blancs mesurée + courbe douce
  visual.lut   : "brands/<marque>/look.cube"   LUT 3D de la marque, appliquée après la balance (facultatif)
  visual.grain : 3 (défaut, 0 = sans)   grain de luminance du master : lie vidéo et graphismes, casse les bandes

Balance des blancs (« white patch ») : moyenne des pixels les plus clairs non brûlés (8 % du haut), ramenée au neutre.
Si cette zone est franchement colorée (coucher de soleil, néon voulu), la correction est réduite : on corrige une
dominante, pas une ambiance. Gains bornés (0,7 à 1,35), luminance conservée.
"""
import subprocess

import numpy as np

FLAGS = "lanczos+accurate_rnd+full_chroma_int"
CURVE = "curves=master='0/0.018 0.25/0.235 0.5/0.5 0.75/0.77 1/0.985'"  # noirs à peine relevés, léger contraste


def _frames(src, times, conv, w=256):
    """Images RGB (uint8) de la source aux instants donnés, après la conversion de couleurs de la chaîne."""
    out = []
    for t in times:
        p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1", "-vf",
                            f"{conv + ',' if conv else ''}scale={w}:-2:in_color_matrix=bt709:in_range=tv:flags=bilinear,format=rgb24",
                            "-f", "rawvideo", "-"], capture_output=True)
        if p.stdout:
            a = np.frombuffer(p.stdout, np.uint8)
            h = len(a) // (w * 3)
            if h:
                out.append(a[:h * w * 3].reshape(h, w, 3).astype(np.float32))
    return out


SKIN_G, SKIN_B = (0.72, 0.86), (0.58, 0.74)  # rapports V/R et B/R d'une peau sous lumière neutre (toutes carnations)


def _skin(frames):
    """Couleur moyenne de la peau (joues, front) sur les images où un visage est trouvé (YuNet), sinon None."""
    try:
        import cv2
        from face import MODEL
    except Exception:  # noqa: BLE001
        return None
    vals = []
    for f in frames:
        h, w = f.shape[:2]
        det = cv2.FaceDetectorYN.create(str(MODEL), "", (w, h), 0.7, 0.3, 50)
        _, faces = det.detect(np.ascontiguousarray(f[:, :, ::-1]).astype(np.uint8))
        if faces is None or not len(faces):
            continue
        x, y, fw, fh = [int(v) for v in max(faces, key=lambda fc: fc[2] * fc[3])[:4]]
        if fw < 24:
            continue
        roi = f[max(0, y + int(fh * 0.2)):y + int(fh * 0.7), max(0, x + int(fw * 0.25)):x + int(fw * 0.75)].reshape(-1, 3)
        lum = roi.max(axis=1)
        roi = roi[(lum > 40) & (lum < 245)]  # ni ombres ni reflets
        if len(roi) > 30:
            vals.append(np.median(roi, axis=0))
    return np.median(np.array(vals), axis=0) if len(vals) >= 2 else None


def white_balance(src, segs, conv=""):
    """-> (gains R, G, B), rapport. segs : [(début, fin)] gardés du rush (instants dans la source).
    Visage présent : la peau sert de référence (lumières mélangées, mur chaud, LED bleue : seule la peau ne ment pas) ;
    on ne corrige que si elle sort de la plage d'une peau naturelle. Sinon : les pixels clairs non brûlés (white patch)."""
    times = []
    for s, e in segs:
        times += [s + (e - s) * f for f in (0.3, 0.7)] if e - s > 1.5 else [(s + e) / 2]
    times = times[:: max(1, len(times) // 10)][:10]
    fr = _frames(src, times, conv, w=320)
    if not fr:
        return (1.0, 1.0, 1.0), {"balance": "non mesurée"}
    px = np.concatenate([f.reshape(-1, 3) for f in fr])
    px = px[px.max(axis=1) < 250]  # pas les zones brûlées
    if len(px) < 500:
        return (1.0, 1.0, 1.0), {"balance": "image trop claire"}
    Y = np.array([0.2126, 0.7152, 0.0722])
    skin = _skin(fr)
    if skin is not None:
        r, gr_, br_ = max(float(skin[0]), 1.0), float(skin[1]) / max(float(skin[0]), 1.0), float(skin[2]) / max(float(skin[0]), 1.0)
        tg = min(max(gr_, SKIN_G[0]), SKIN_G[1])  # dans la plage : rien ; hors plage : ramené au bord le plus proche
        tb = min(max(br_, SKIN_B[0]), SKIN_B[1])
        g = np.array([1.0, tg / max(gr_, 1e-3), tb / max(br_, 1e-3)])
        g = 1 + (g - 1) * 0.85
        mode, ref = "peau", skin
    else:
        lum = px @ Y
        top = px[lum >= np.percentile(lum, 92)]
        ref = top.mean(axis=0)
        sat = float((ref.max() - ref.min()) / max(ref.max(), 1))
        strength = 0.85 if sat < 0.35 else (0.5 if sat < 0.5 else 0.2)  # zone claire très colorée : ambiance voulue
        g = ref.mean() / np.maximum(ref, 1)
        g = 1 + (g - 1) * strength
        mode = "zones claires"
    g = np.clip(g, 0.7, 1.35)
    y0 = float(px.mean(axis=0) @ Y)
    y1 = float((px.mean(axis=0) * g) @ Y)
    g = g * (y0 / max(y1, 1))  # luminance conservée
    g = tuple(round(float(x), 3) for x in g)
    if max(abs(x - 1) for x in g) < 0.02:
        g = (1.0, 1.0, 1.0)
    return g, {"balance": f"R×{g[0]} V×{g[1]} B×{g[2]}", "reference": mode, "mesure": [round(float(x)) for x in ref]}


def lut_path(p):
    """Chemin d'un .cube échappé pour un filtre ffmpeg (Windows : C\\:/…)."""
    return str(p).replace("\\", "/").replace(":", "\\:")


def grade_chain(gains, lut=None, curve=True):
    """Filtres à poser en fin de chaîne d'un rush déjà en BT.709 limité (yuv420p) : RGB, gains, courbe, LUT, retour."""
    if gains == (1.0, 1.0, 1.0) and not lut and not curve:
        return ""
    parts = ["scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=" + FLAGS, "format=gbrpf32le"]
    if gains != (1.0, 1.0, 1.0):
        parts.append(f"colorchannelmixer=rr={gains[0]}:gg={gains[1]}:bb={gains[2]}")
    if curve:
        parts.append(CURVE)
    if lut:
        parts.append(f"lut3d=file='{lut_path(lut)}':interp=tetrahedral")
    parts += ["scale=in_range=pc:out_color_matrix=bt709:out_range=tv:flags=" + FLAGS, "format=yuv420p"]
    return ",".join(parts)


def restore_before_upscale():
    """Petite source compressée (WhatsApp, 480p) : blocs et bruit retirés AVANT l'agrandissement (sinon on les agrandit)."""
    return "deblock=filter=strong:block=8,hqdn3d=2:1.5:3:3"


def sharpen_after_upscale(k):
    """Netteté adaptative (CAS) après l'agrandissement : pas de halo comme unsharp, chroma intacte."""
    return f"cas={0.45 if k > 1.3 else 0.3}"


def master_vf(grain=3):
    """Passe de finition du master (depuis un rendu ProRes ou h264) : débandage, grain fin de luminance, 4:2:0 précis."""
    vf = [f"scale=out_color_matrix=bt709:out_range=tv:flags={FLAGS}", "format=yuv444p",
          "deband=1thr=0.012:2thr=0.012:3thr=0.012:range=16:blur=1"]
    if grain:
        vf.append(f"noise=c0s={int(grain)}:c0f=t+u")
    vf.append(f"scale=flags={FLAGS},format=yuv420p")
    return ",".join(vf)


MASTER_X264 = ["-c:v", "libx264", "-preset", "slow", "-crf", "16", "-tune", "film",
               "-x264-params", "aq-mode=3:aq-strength=0.9:deblock=-1,-1:bframes=3",
               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
               "-pix_fmt", "yuv420p"]
