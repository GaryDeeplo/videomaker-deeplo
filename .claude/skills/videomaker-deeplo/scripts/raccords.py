"""RACCORDS DU DÉRUSH (son) : bords de coupe calés sur le creux de la voix, fondus enchaînés entre les morceaux, fond
de pièce (room tone) sous toute la voix. Appelé par build_cut.py ; rien à lancer à part.

  - Bords : un début de coupe collé au premier mot (< 60 ms) recule jusqu'au creux d'énergie le plus proche avant lui ;
    une fin collée au dernier mot (< 100 ms) avance jusqu'au creux après lui. Jamais dans un mot voisin (hésitation
    retirée comprise). Les bords déjà dans un blanc ne bougent pas : le rythme du dérush reste le même.
  - Fondus enchaînés de 40 ms (qsin) : plus de descente au silence numérique à chaque coupe.
  - Fond de pièce : le timbre de la seconde la plus calme du rush (hors mots, hors silence numérique), recréé en souffle
    continu qui ne se répète jamais (spectre moyen, phases aléatoires à graine fixe), à -6 dB sous la voix ; jamais une
    boucle qui s'entend. Seulement si la pièce est calme (sous -55 dB) et stable (écart type sous 3 dB) : dehors (vent,
    circulation), rien.
"""
import subprocess

import numpy as np

SR, HOP = 16000, 160  # 10 ms
XF = 0.04
RT_MAX_DB, RT_MAX_STD = -55.0, 3.0  # fond de pièce seulement si la pièce est calme et stable (sinon rien)


def energy(src):
    """dB RMS par tranche de 10 ms du son de la source (mono 16 kHz)."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True)
    a = np.frombuffer(p.stdout, np.float32)
    n = len(a) // HOP
    if not n:
        return np.zeros(0)
    return 20 * np.log10(np.sqrt(np.mean(a[:n * HOP].reshape(n, HOP) ** 2, axis=1) + 1e-12))


def _argmin(en, lo, hi):
    a, b = max(0, int(lo * 100)), min(len(en), int(hi * 100))
    if b - a < 2:
        return None
    sm = np.convolve(en[a:b], np.ones(3) / 3, mode="same")  # creux sur 30 ms, pas un échantillon isolé
    return (a + int(np.argmin(sm))) / 100


def refine(segs, words, en):
    """-> (segments, nombre de bords déplacés). words : tous les mots de la source (mots retirés compris)."""
    ws = sorted(words, key=lambda w: w["start"])
    out, moved = [], 0
    for i, (s, e) in enumerate(segs):
        prev_end = max([w["end"] for w in ws if w["end"] <= s + 0.02] or [0.0])
        first = next((w for w in ws if w["start"] >= s - 0.05), None)
        if first and s > first["start"] - 0.06:  # début collé au premier mot : recule jusqu'au creux
            lo = max(prev_end + 0.02, first["start"] - 0.2, out[-1][1] + 0.02 if out else 0.0)
            t = _argmin(en, lo, first["start"] - 0.05)
            if t is not None and t < s:
                s, moved = t, moved + 1
        last = max((w for w in ws if w["end"] <= e + 0.05 and w["start"] >= s), key=lambda w: w["end"], default=None)
        nxt = min([w["start"] for w in ws if w["start"] >= e - 0.02] or [1e9])
        if last and e < last["end"] + 0.1:  # fin collée au dernier mot : avance jusqu'au creux (le mot finit vraiment)
            nx_seg = segs[i + 1][0] if i + 1 < len(segs) else 1e9
            t = _argmin(en, last["end"] + 0.08, min(nxt - 0.02, last["end"] + 0.22, nx_seg - 0.05))
            if t is not None and t > e:
                e, moved = t, moved + 1
        if e - s > 0.05:
            out.append((round(s, 3), round(e, 3)))
    return out, moved


def clamp_to_clips(segs, clips):
    """Plusieurs rushs assemblés (multi.py) : un morceau ne déborde jamais sur la pause entre deux prises (image figée du
    clip précédent : canapé vide, personne qui se lève). -> (segments, nombre de bords ramenés)."""
    out, fixed = [], 0
    spans = [(float(c["debut"]), float(c["debut"]) + float(c["duree"])) for c in clips or []]
    for s, e in segs:
        mid = (s + e) / 2
        span = next(((a, b) for a, b in spans if a <= mid <= b), None)
        if span:
            s2, e2 = max(s, span[0]), min(e, span[1] - 0.02)  # 1re image de la prise : le mot peut commencer tout de suite
            fixed += (s2 != s) + (e2 != e)
            s, e = s2, e2
        if e - s > 0.05:
            out.append((round(s, 3), round(e, 3)))
    return out, fixed


def room_tone(en, words, length=1.0):
    """Début (s) de la seconde la plus calme hors mots et hors silence numérique, ou None."""
    n = int(length * 100)
    if len(en) < n + 10:
        return None
    busy = np.zeros(len(en), bool)
    for w in words:
        busy[max(0, int(w["start"] * 100) - 15):int(w["end"] * 100) + 15] = True
    best, best_v = None, 1e9
    for a in range(0, len(en) - n, 5):
        if busy[a:a + n].any():
            continue
        v = float(np.mean(en[a:a + n]))
        if -80 < v < best_v:
            best, best_v = a / 100, v
    if best is None:
        return None
    seg = en[int(best * 100):int(best * 100) + n]
    if best_v > RT_MAX_DB or float(np.std(seg)) > RT_MAX_STD:  # dehors, vent, circulation : une boucle d'1 s s'entendrait
        return None
    return best


def room_tone_wav(src, rt, total, dst, sr=48000, seed=7):
    """Fond de pièce de total s -> dst (wav mono 48 kHz) : même spectre moyen et même niveau que la seconde calme de src
    à partir de rt, phases aléatoires sur toute la durée (aucune période audible), bords adoucis. -> dst ou None."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{rt:.3f}", "-t", "1.0", "-i", str(src), "-vn", "-ac", "1", "-ar", str(sr),
                        "-f", "f32le", "-"], capture_output=True)
    ref = np.frombuffer(p.stdout, np.float32).astype(np.float64)
    if len(ref) < sr // 2:
        return None
    nf = 2048
    win = np.hanning(nf)
    frames = [ref[i:i + nf] * win for i in range(0, len(ref) - nf, nf // 2)]
    mag = np.sqrt(np.mean([np.abs(np.fft.rfft(f)) ** 2 for f in frames], axis=0))  # spectre moyen (puissance)
    n = int(round(total * sr))
    k = np.fft.rfftfreq(n, 1 / sr)
    shape = np.interp(k, np.fft.rfftfreq(nf, 1 / sr), mag)
    rng = np.random.default_rng(seed)
    y = np.fft.irfft(shape * np.exp(2j * np.pi * rng.random(len(k))), n)
    y *= np.sqrt(np.mean(ref ** 2)) / (np.sqrt(np.mean(y ** 2)) + 1e-12)  # même niveau que la vraie pièce
    ramp = min(len(y) // 4, int(0.05 * sr))
    if ramp:
        y[:ramp] *= np.linspace(0, 1, ramp)
        y[-ramp:] *= np.linspace(1, 0, ramp)
    import wave
    with wave.open(str(dst), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return dst


def audio_graph(segs, src_dur, f_in=0.01, f_out=0.03, rt=None, total=None):
    """Graphe ffmpeg -> [vx] : morceaux (+ 40 ms de son en plus pour le fondu), fondus enchaînés, fond de pièce mixé.
    rt : fond de pièce en 2e entrée ([1:a], fait par room_tone_wav) si vrai."""
    parts, n = [], len(segs)
    for k, (s, e) in enumerate(segs):
        e2 = min(src_dur, e + XF) if k + 1 < n else e
        af = f"[0:a]atrim=start={s}:end={e2:.3f},asetpts=PTS-STARTPTS"
        if k == 0:
            af += f",afade=t=in:st=0:d={f_in}"
        if k == n - 1 and e - s > f_out + 0.02:
            af += f",afade=t=out:st={e - s - f_out:.3f}:d={f_out}"
        parts.append(af + f"[a{k}]")
    if n == 1:
        parts.append("[a0]anull[xj]")
    else:
        cur = "a0"
        for k in range(1, n):
            lab = "xj" if k == n - 1 else f"x{k}"
            parts.append(f"[{cur}][a{k}]acrossfade=d={XF}:c1=qsin:c2=qsin[{lab}]")
            cur = lab
    if rt is not None and total:
        parts.append(f"[1:a]aresample=48000,aformat=channel_layouts=mono,atrim=0:{total:.3f},volume=0.5[rt]")
        parts.append("[xj]aresample=48000,aformat=channel_layouts=mono[xm]")
        parts.append("[xm][rt]amix=inputs=2:normalize=0:duration=first[vx]")
    else:
        parts.append("[xj]anull[vx]")
    return ";".join(parts)
