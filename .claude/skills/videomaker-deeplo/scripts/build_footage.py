"""MONTAGE D'IMAGES SANS PAROLES -> <job>/index.html : journal de chantier, ambiance de restaurant, récap d'événement,
produit sous tous les angles, voyage. Passages mesurés par footage.py, accélérés (time-lapse), étiquettes (« JOUR 12 ·
La cuisine »), avant / après en volet, titre d'ouverture, série (« Épisode 3 · Semaine 4 sur 12 »), voix off et
sous-titres facultatifs, musique, fin de marque.

  python build_footage.py <job> <slug> [--size 9:16] [--style boite] [--no-outro] [--fit cover|blur]

work/<slug>_footage.json (premier jet : footage.py plan) :
  {"title": "On rénove notre futur resto",                      (titre des premières secondes, facultatif)
   "series": {"label": "Journal de chantier", "n": 4, "of": 12, "unit": "Semaine"},   (facultatif)
   "items": [{"clip": "IMG_0412.mp4", "seg": 0, "keep": true, "dur": 2.5, "label": "JOUR 12", "caption": "La cuisine",
              "timelapse": false, "speed": 1, "word": "<mot de la voix off où ce plan commence>",
              "bubble": "On dirait que tes vidéos sont faites *par IA*"}],
   "compare": [{"before": "IMG_0101.mp4", "after": "IMG_0990.mp4", "label": "Avant / Après", "dur": 3.2, "after_item": 5}]}
seg = n° du passage mesuré (0 = le meilleur) ; timelapse = accéléré du clip entier (caméra posée) ; dur = durée à l'écran.
"from": secondes dans le clip = passage imposé (gagne sur seg) ; "fit": "cover" | "blur" par plan (sinon : une source qu'il
faudrait agrandir plus de 2,2 fois passe seule en image entière sur fond flouté, nette) ; bandes noires incrustées retirées
seules (noir pur, uniformes, symétriques). "giant": "SPORT" (ou {"text", "small": "petite ligne au-dessus", "mode": "auto|front", "y"}) = mot géant derrière
la personne détourée, placé par giant.py (détourage contrôlé, aucune lettre cachée à plus de 25 %, sinon devant) ;
"giant_avoid_top" (part de la hauteur) au niveau du plan si un habillage occupe le haut. Le mot reste dans la zone sûre
de la plateforme ("platform" du plan ou --plateforme : tous | reels | tiktok | shorts), même avec un "y" à la main
("safe": false sur le mot pour s'en affranchir).
Voix off : storyboard -> voice.py (Gemini, Fish ou --file) -> build_text.py avec le même slug : les plans changent alors sur
les débuts de phrases (ou sur "word"), la vidéo dure le temps de la voix et les sous-titres s'affichent.
Sans voix : musique (add_music.py) et durées du plan. Le son des clips n'est pas gardé (machines, vent).
Reel sans parole (musique + texte) : "bubble" (texte ou liste de textes) sur un plan -> bulles blanches qui arrivent comme
des messages, sur les temps de la musique ; *mot* en couleur d'accent. Regardable sans le son, traduisible par le seul texte.
"""
import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
from pathlib import Path

from build_composition import STYLES, bubble_ink, caption_css, caption_js, caption_spans, join_numbers
import numpy as np

from footage import camera_jitter, motion_profile, subject_x
import sound_design
from common import ROOT, block_file, brand_info, config, fail, job_dir, mount, music_beats, out, read_json, size_of, snap_beat, word_hit
from build_composition import motion_blur_attr  # flou de mouvement du moteur

esc = lambda s: html.escape(str(s), quote=True)
RAMP_SRC, RAMP_FACTOR = 0.6, 0.4  # ralenti : 0,6 s de geste joué à 40 % (1,5 s à l'écran)
JITTER_MIN = 1.0  # tremblement de la caméra (footage.camera_jitter, px sur 320) au-delà duquel on stabilise ; plans posés : < 0,3


BT709 = ["-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]

def letterbox(src, start, length):
    """Bandes noires incrustées dans l'image (vidéo déjà montée, capture) : -> (w, h, x, y) de l'image utile, ou None.
    Mesurées par cropdetect sur le passage ; ignorées si elles font moins de 4 % de la hauteur ou de la largeur."""
    r = subprocess.run(["ffmpeg", "-v", "info", "-ss", f"{start:.3f}", "-t", f"{min(length, 3.0):.3f}", "-i", str(src),
                        "-vf", "cropdetect=24:2:0", "-f", "null", "-"], capture_output=True, text=True, errors="replace")
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", r.stderr)
    if not found:
        return None
    from collections import Counter
    w, h, x, y = (int(v) for v in Counter(found).most_common(1)[0][0])
    sw, sh = (int(v) for v in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                              "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout.strip().split(",")[:2])
    if h >= sh * 0.96 and w >= sw * 0.96:
        return None
    # une scène sombre (nuit, fond flou) n'est pas une bande : les bandes sont symétriques, noir pur et uniformes sur tout le passage
    if abs(y - (sh - y - h)) > 0.02 * sh or abs(x - (sw - x - w)) > 0.02 * sw:
        return None
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{min(length, 3.0):.3f}", "-i", str(src), "-vf", "fps=2",
                        "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    n = len(p.stdout) // (sw * sh)
    if not n:
        return None
    g = np.frombuffer(p.stdout[:n * sw * sh], np.uint8).reshape(n, sh, sw)
    bars = [g[:, :y], g[:, y + h:]] if y > 0 else [g[:, :, :x], g[:, :, x + w:]]
    if any(b.size == 0 or b.max() > 28 or b.std() > 3.5 for b in bars):
        return None
    return (w - w % 2, h - h % 2, x, y)


def render_clip(job, src, start, length, speed, W, H, fit, focus=None, stab=False, ramp=None, crop=None):
    """Extrait [start, start + length] du clip, accéléré, au format W × H (recadré, ou image entière sur fond flouté).
    focus : position du sujet de gauche (0) à droite (1), mesurée par footage.subject_x ; le recadrage le garde dans
    l'image au lieu de couper au milieu. stab : stabilisation en deux passes (vidstab) d'un passage filmé à main levée.
    crop : (w, h, x, y) de l'image utile quand la source a des bandes noires (letterbox)."""
    key = hashlib.md5(f"{src}|{start:.2f}|{length:.2f}|{speed}|{W}x{H}|{fit}|{focus}|{stab}|{ramp}|{crop}".encode()).hexdigest()[:10]
    d = job / "assets" / "footage"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{Path(src).stem[:24]}-{key}.mp4"
    mark = dst.with_suffix(".stab")  # présent si la version stabilisée a été gardée
    if dst.exists():
        return dst, mark.exists()
    inp = ["-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(src)]
    from common import hdr_to_sdr, probe as _probe
    info_ = _probe(src)
    if info_.get("hdr"):  # clip HDR (iPhone HLG, PQ) : ramené en SDR BT.709 d'abord, sinon il sort délavé
        sdr = d / f"_sdr-{key}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *inp, "-vf", hdr_to_sdr(info_), "-an", "-c:v", "libx264", "-preset", "medium",
                        "-crf", "12", *BT709, sdr.name], check=True, cwd=d)
        inp = ["-i", sdr.name]
    used = False
    if stab:  # passe 1 : mouvements de la caméra ; passe 2 : trajet lissé (les panoramiques voulus restent), léger zoom
        raw, sta = d / f"_raw-{key}.mp4", d / f"_sta-{key}.mp4"
        trf = f"_stab-{key}.trf"  # chemin relatif (dossier de travail = d) : pas de « C: » à échapper dans le filtre
        enc = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *inp, *enc, raw.name], check=True, cwd=d)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw.name, "-vf", f"vidstabdetect=shakiness=6:accuracy=10:result={trf}",
                        "-f", "null", "-"], check=True, cwd=d)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw.name, "-vf",
                        f"vidstabtransform=input={trf}:smoothing=20:optzoom=1:interpol=bicubic,cas=0.3", *enc, sta.name],
                       check=True, cwd=d)
        before, after = camera_jitter(raw), camera_jitter(sta)
        used = after < 0.6 * before  # gardée seulement si elle tremble nettement moins (sinon le sujet a trompé l'outil)
        inp = ["-i", str(sta if used else raw)]
    lb = f"crop={crop[0]}:{crop[1]}:{crop[2]}:{crop[3]}," if crop else ""  # bandes noires retirées d'abord
    sp = lb + (f"setpts=PTS/{speed}," if speed != 1 else "")
    if fit == "blur":
        vf = (f"[0:v]{sp}split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:3,eq=brightness=-0.08[bg];"
              f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,fps=30,format=yuv420p")
        args = ["-filter_complex", vf]
    else:
        fx = 0.5 if focus is None else min(1.0, max(0.0, float(focus)))
        # x du recadrage : sujet au centre de la fenêtre, sans sortir de l'image (même chose en hauteur si la source est plus haute)
        crop = f"crop={W}:{H}:x='max(0,min(iw-{W},iw*{fx:.3f}-{W}/2))':y='(ih-{H})/2'"
        args = ["-vf", f"{sp}scale={W}:{H}:force_original_aspect_ratio=increase,{crop},fps=30,format=yuv420p"]
    if ramp:  # ralenti au milieu : normal, geste à RAMP_FACTOR (images intermédiaires calculées), normal
        A, S, f = ramp
        rfc = (f"[0:v]fps=30,split=3[ra][rb][rc];[ra]trim=0:{A},setpts=PTS-STARTPTS[r1];"
               f"[rb]trim={A}:{A + S},setpts=(PTS-STARTPTS)/{f},minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1[r2];"
               f"[rc]trim={A + S},setpts=PTS-STARTPTS[r3];[r1][r2][r3]concat=n=3:v=1:a=0[rv];")
        if args[0] == "-vf":  # recadré d'abord (moins de pixels à interpoler), puis ralenti
            args = ["-filter_complex", f"[0:v]{sp}scale={W}:{H}:force_original_aspect_ratio=increase,{crop}[pre];"
                    + rfc.replace("[0:v]", "[pre]", 1) + "[rv]fps=30,format=yuv420p"]
        else:
            args = ["-filter_complex", rfc + args[1].replace("[0:v]", "[rv]", 1)]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inp, *args, "-an",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "14", *BT709, "-movflags", "+faststart", str(dst)], check=True, cwd=d)
    (d / f"_sdr-{key}.mp4").unlink(missing_ok=True)
    if stab:
        for f in (d / f"_raw-{key}.mp4", d / f"_sta-{key}.mp4", d / f"_stab-{key}.trf"):
            f.unlink(missing_ok=True)
        if used:
            mark.write_text(f"tremblement {before} -> {after}", encoding="utf-8")
    return dst, used


def still(job, src, t, W, H):
    d = job / "assets" / "footage"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{Path(src).stem[:24]}-{round(t * 100)}.jpg"
    if not dst.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(src), "-frames:v", "1",
                        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", "-q:v", "3", str(dst)], check=True)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("slug")
    ap.add_argument("--size")
    ap.add_argument("--style", choices=STYLES, default=None, help="style des sous-titres (défaut : text.captionStyle)")
    ap.add_argument("--fit", choices=["cover", "blur"])
    ap.add_argument("--no-outro", action="store_true")
    ap.add_argument("--plateforme", choices=["tous", "reels", "tiktok", "shorts"], help="zone sûre des mots géants (défaut : plan.platform, sinon tous)")
    ap.add_argument("--lang", help="sous-titres traduits (translate.py apply) : nl, en…")
    ap.add_argument("--no-captions", action="store_true", help="sans sous-titres (couverture)")
    ap.add_argument("--accroche", help="accroche animée de 3 s en ouverture (papier, plan, neon… ; ou plan.hook)")
    a = ap.parse_args()
    job = job_dir(a.job)
    c = config(job)
    a.style = a.style or c["text"].get("captionStyle") or "boite"
    vis = c["visual"]
    W, H = size_of(a.size, vis)
    u = W / 1080
    G_ = lambda x: round(x * u)
    pj, fj = job / "work" / f"{a.slug}_footage.json", job / "work" / "footage.json"
    if not pj.exists() or not fj.exists():
        fail("footage.py scan puis footage.py plan d'abord")
    plan, scan = read_json(pj), {x["clip"]: x for x in read_json(fj)["clips"]}
    items = [it for it in plan.get("items", []) if it.get("keep", True) and it.get("clip") in scan]
    if not items:
        fail("aucun plan gardé")
    fit = a.fit or plan.get("fit") or "cover"
    fam = vis["fontFamily"]
    acc = vis.get("accentColor", "#ffcc00")

    # voix off facultative (même slug) : la vidéo dure le temps de la voix, les plans changent sur les débuts de phrases
    mj, tj = job / "work" / f"{a.slug}_map.json", job / "work" / f"{a.slug}_text.json"
    voice = read_json(mj) if mj.exists() else None
    t = read_json(tj) if (voice and tj.exists()) else {}
    words = [w for g in t.get("captions", []) for w in g["words"]]
    comps = [x for x in plan.get("compare", []) if x.get("before") in scan and x.get("after") in scan]
    seq = []  # (kind, objet)
    for k, it in enumerate(items):
        seq.append(("clip", it))
        for cp in comps:
            if int(cp.get("after_item", len(items) - 1)) == k:
                seq.append(("compare", cp))
    if voice:
        dur = float(voice["out_duration"])
        starts = [0.0]
        anchors = [float(o["start"]) for o in t.get("overlays", []) if o.get("words")] or [w["start"] for w in words[::6]]
        for i in range(1, len(seq)):
            obj = seq[i][1]
            hit = word_hit(words, obj["word"], obj.get("occurrence", 1)) if obj.get("word") else None
            if hit:
                starts.append(max(starts[-1] + 1.2, hit["start"] - 0.1))
                continue
            target = dur * i / len(seq)
            cand = [x for x in anchors if x > starts[-1] + 1.2]
            starts.append(min(cand, key=lambda x: abs(x - target)) if cand and abs(min(cand, key=lambda x: abs(x - target)) - target) < dur / len(seq)
                          else max(starts[-1] + 1.2, target))
        ends = starts[1:] + [dur]
    else:
        lens = [float(o.get("dur", 3.2 if kind == "compare" else (3.5 if o.get("timelapse") else 2.5))) for kind, o in seq]
        starts = [round(sum(lens[:i]), 3) for i in range(len(seq))]
        ends = [round(s + l, 3) for s, l in zip(starts, lens)]
        dur = ends[-1]

    # coupes calées sur les temps de la musique (la musique part de 0, le montage après l'éventuelle accroche)
    hk0 = dict(plan.get("hook") or c.get("hook") or {})
    T0e = (float(hk0.get("dur", 3.0)) - 0.45) if (hk0.get("style") or a.accroche) else 0.0
    beats = [] if plan.get("beat_sync") is False else music_beats(job, a.slug)
    snapped = 0
    if beats and len(starts) > 1:
        tol = 0.3 if voice else 0.26
        new = [starts[0]]
        for s_ in starts[1:]:
            t_ = snap_beat(s_ + T0e, beats, tol, lo=new[-1] + T0e + 1.2) - T0e
            snapped += abs(t_ - s_) > 1e-3
            new.append(round(t_, 3))
        starts = new
        ends = starts[1:] + [ends[-1]]
    vids, labels, js, rep = [], [], [], []
    n_bub = 0
    for i, ((kind, o), s0, s1) in enumerate(zip(seq, starts, ends)):
        d = round(s1 - s0, 3)
        if d < 0.3:
            continue
        if kind == "compare":
            sb, sa = scan[o["before"]], scan[o["after"]]
            tb = sum(sb["segments"][0][x] for x in ("from", "to")) / 2 if sb["segments"] else 0
            ta = sum(sa["segments"][0][x] for x in ("from", "to")) / 2 if sa["segments"] else 0
            ib = still(job, job / "inbox" / o["before"], tb, W, H)
            ia = still(job, job / "inbox" / o["after"], ta, W, H)
            cid = f"cmp{i}"
            vids.append(f'    <div class="clip cmp" id="{cid}" data-start="{round(s0, 3)}" data-duration="{d}" data-track-index="{3 + i % 2}">'
                        f'<img class="ca" src="assets/footage/{ia.name}" alt=""><div class="cbw"><img class="cb" src="assets/footage/{ib.name}" alt=""></div>'
                        f'<i class="cline"></i><span class="ctag l">AVANT</span><span class="ctag r">APRÈS</span>'
                        + (f'<div class="clab">{esc(o["label"])}</div>' if o.get("label") else "") + '</div>')
            wd = round(min(2.2, d * 0.6), 2)  # le volet découvre l'après de droite à gauche
            js.append(f'  tl.fromTo("#{cid} .cbw", {{ clipPath: "inset(0% 0% 0% 0%)" }}, {{ clipPath: "inset(0% 100% 0% 0%)", duration: {wd}, ease: "power2.inOut", immediateRender: false }}, {round(s0 + 0.5, 3)});')
            js.append(f'  tl.fromTo("#{cid} .cline", {{ x: {W} }}, {{ x: 0, duration: {wd}, ease: "power2.inOut", immediateRender: false }}, {round(s0 + 0.5, 3)});')
            rep.append({"type": "avant/après", "a": round(s0, 2), "duree": d})
            continue
        sc = scan[o["clip"]]
        src = job / "inbox" / o["clip"]
        ramp = None
        if o.get("timelapse"):
            speed = float(o.get("speed") or max(2.0, sc["duration"] / d))
            need = min(sc["duration"], d * speed)
            st = max(0.0, (sc["duration"] - need) / 2)
        else:
            speed = float(o.get("speed", 1) or 1)
            segs = sc["segments"] or [{"from": 0, "to": sc["duration"]}]
            sg = segs[min(int(o.get("seg", 0)), len(segs) - 1)]
            need = min(sc["duration"], d * speed + 0.1)
            mid = (sg["from"] + sg["to"]) / 2
            st = min(max(0.0, mid - need / 2), max(0.0, sc["duration"] - need))
            if need < d * speed:  # clip trop court pour la durée voulue : on ralentit un peu plutôt que de figer
                speed = max(0.5, need / d)
            # vitesse vivante : ralenti sur le geste fort mesuré, léger accéléré d'un passage calme
            if "speed" not in o and o.get("ralenti", plan.get("ramps", "auto")) not in (False, "off") and speed == 1:
                w0 = max(0.0, mid - 3.0)
                prof = motion_profile(src, w0, min(6.0, sc["duration"] - w0))
                if len(prof) >= 10:
                    raw_ = prof
                    prof = np.convolve(prof, np.ones(3) / 3, mode="same")  # un geste dure ; une coupe du clip = 1 image
                    pk = int(np.argmax(prof))
                    med = float(np.median(prof))
                    spike = raw_[max(0, pk - 1):pk + 2].max() > 2.2 * max(prof[pk], 0.5) or raw_.max() > 30
                    if d >= 2.2 and not spike and prof[pk] >= 3.0 and prof[pk] >= 2.2 * max(med, 0.5):
                        S, f = RAMP_SRC, RAMP_FACTOR
                        a_ = (d - S / f) / 2  # temps normal avant et après le ralenti
                        need = a_ * 2 + S
                        pt = w0 + pk / 10
                        st = min(max(0.0, pt - S / 2 - a_), max(0.0, sc["duration"] - need))
                        ramp = (round(pt - S / 2 - st, 3), S, f)
                    elif float(np.mean(prof)) < 1.2 and sc["duration"] >= d * 1.6 + 0.2:
                        speed, need = 1.6, d * 1.6 + 0.1  # rien ne bouge : légèrement accéléré
                        st = min(max(0.0, mid - need / 2), max(0.0, sc["duration"] - need))
        if "from" in o:  # passage imposé (secondes dans le clip) : gagne sur le passage mesuré
            st = min(max(0.0, float(o["from"])), max(0.0, sc["duration"] - 0.3))
            need = min(sc["duration"] - st, d * speed + 0.1)
            ramp = None
            if need < d * speed:
                speed = max(0.5, need / d)
        # bandes noires incrustées dans la vidéo (montage refait, capture) : retirées avant le recadrage, sinon elles restent à l'écran
        box = letterbox(src, st, need)
        cw, ch = (box[0], box[1]) if box else (sc["width"], sc["height"])
        # source trop petite pour remplir le cadre (plus de 2,2 fois agrandie) : image entière sur fond flouté, nette, plutôt qu'un recadrage flou
        fit_i = o.get("fit") or fit
        up = max(W / cw, H / ch)
        if fit_i == "cover" and "fit" not in o and up > 2.2 and abs(cw / max(1, ch) - W / H) > 0.15:
            fit_i = "blur"
        # main levée : stabilisé si le passage tremble (mesure du scan) ; recadrage : fenêtre posée sur le sujet mesuré
        if "stab" in o:
            stab = bool(o["stab"])
        else:
            stab = plan.get("stab", "auto") == "auto" and not o.get("timelapse") and camera_jitter(src, st, need) >= JITTER_MIN
        focus = None
        if fit_i != "blur" and abs(cw / max(1, ch) - W / H) > 0.15:
            if isinstance(o.get("focus"), (int, float)):
                focus = float(o["focus"])
            elif o.get("focus", plan.get("focus", "auto")) == "auto":
                focus = subject_x(src, st, need, frac=min(1.0, (W / H) / (cw / max(1, ch))))
        clip, stab = render_clip(job, src, st, need, round(speed, 3), W, H, fit_i, focus=focus, stab=stab, ramp=ramp, crop=box)
        rep_shot = {"stabilise": stab, "sujet_x": focus if focus not in (None, 0.5) else None, "ralenti": f"x{ramp[2]} sur le geste" if ramp else None,
                    "bandes_noires": "retirées" if box else None, "fond_flou": f"source agrandie x{up:.1f} : image entière" if fit_i == "blur" and fit != "blur" else None}
        vid = f"fv{i}"
        vids.append(f'    <video id="{vid}" class="clip shotv" src="assets/footage/{clip.name}" data-start="{round(s0, 3)}" data-duration="{d}" '
                    f'data-track-index="{5 + i % 2}" muted playsinline></video>')
        # mot géant derrière la personne (giant.py : détourage contrôlé, hauteur mesurée pour rester lisible, sinon devant)
        zoom_ids = f'"#{vid}"'
        gw = o.get("giant")
        if gw:
            import giant as gi_
            gt = gw if isinstance(gw, dict) else {"text": str(gw)}
            top_ = float(plan.get("giant_avoid_top") or (0.2 if (o.get("label") or o.get("caption") or plan.get("series")) else 0.12))
            if gt.get("small"):  # la petite ligne au-dessus du mot ne doit pas monter dans l'habillage du haut
                top_ += max(G_(40), gi_.word_box(gt["text"], W, H)[0] * 0.24) * 1.15 / H
            from face import zone_titres
            plat_ = a.plateforme or plan.get("platform") or "tous"
            st_, sb_, _ = zone_titres(plat_, H)  # zone sûre : ni sous l'en-tête de la plateforme, ni sous le pseudo et la légende
            safe_ = gt.get("safe", True) is not False
            band_ = ((0.0, max(top_, st_ / H)), (sb_ / H, 1.0)) if safe_ else ((0.0, top_), (0.86, 1.0))
            pl = gi_.place(job, f"assets/footage/{clip.name}", 0.0, d, gt["text"], W, H, mode=gt.get("mode", "auto"), avoid=band_)
            ks = max(G_(40), round(pl["fs"] * 0.24))  # petite ligne au-dessus du mot (« call avec mon » / COACH)
            if gt.get("y"):
                pl["y"] = int(float(gt["y"]) * (H if float(gt["y"]) <= 1 else 1))
                if safe_:
                    pl["y"], note_ = gi_.safe_y(pl["y"], pl["fs"], ks * 1.15 if gt.get("small") else 0, H, plat_)
                    if note_:
                        pl["raison"] += f" ; {note_}"
            gid = f"gw{i}"
            kick = (f'<span class="gk" style="font-size:{ks}px">{esc(gt["small"])}</span>' if gt.get("small") else "")
            top = round(pl["y"] - pl["fs"] * 0.4 - (ks * 1.15 if kick else 0))
            labels.append(f'    <div class="clip giant {pl["mode"]}" id="{gid}" data-start="{round(s0, 3)}" data-duration="{d}" data-track-index="{40 + i % 2}" '
                          f'data-layout-allow-occlusion style="top:{top}px; font-size:{pl["fs"]}px">{kick}<span class="gb">{esc(gt["text"])}</span></div>')
            if pl["cutout"]:
                labels.append(f'    <video id="co{i}" class="clip coc" src="{pl["cutout"]}" data-start="{round(s0, 3)}" data-duration="{d}" '
                              f'data-track-index="{44 + i % 2}" muted playsinline></video>')
                zoom_ids += f', "#co{i}"'
            js.append(f'  tl.fromTo("#{gid}", {{ opacity: 0, scale: 1.35, filter: "blur(18px)" }}, {{ opacity: 1, scale: 1, filter: "blur(0px)", '
                      f'duration: 0.34, ease: "expo.out", immediateRender: false }}, {round(s0 + 0.04, 3)});')
            js.append(f'  tl.to("#{gid}", {{ scale: 1.06, duration: {round(max(0.3, d - 0.4), 3)}, ease: "none" }}, {round(s0 + 0.38, 3)});')
            rep_shot["mot_geant"] = f'{gt["text"]} : {pl["raison"]}'
        js.append(f'  tl.fromTo([{zoom_ids}], {{ scale: 1.0 }}, {{ scale: 1.07, duration: {d}, ease: "none", immediateRender: false }}, {round(s0, 3)});')
        if i:
            js.append(f'  tl.fromTo("#flash", {{ opacity: 0.35 }}, {{ opacity: 0, duration: 0.18, ease: "power2.out", immediateRender: false }}, {round(s0, 3)});')
        if o.get("label") or o.get("caption"):
            lid = f"lb{i}"
            labels.append(f'    <div class="clip lab" id="{lid}" data-start="{round(s0, 3)}" data-duration="{d}" data-track-index="{20 + i % 2}">'
                          + (f'<b>{esc(o["label"])}</b>' if o.get("label") else "") + (f'<span>{esc(o["caption"])}</span>' if o.get("caption") else "")
                          + ('<i class="tl">ACCÉLÉRÉ ×' + f'{speed:.0f}</i>' if o.get("timelapse") else "") + '</div>')
            lt = s0 + 0.1 + (min(3.2, d) - 0.2 if i == 0 and plan.get("title") else 0)  # pas sous le titre d'ouverture
            js.append(f'  tl.set("#{lid} > *", {{ opacity: 0 }}, {round(s0, 3)});')
            js.append(f'  tl.fromTo("#{lid} > *", {{ opacity: 0, x: -24 }}, {{ opacity: 1, x: 0, duration: 0.35, stagger: 0.08, ease: "power3.out", immediateRender: false }}, {round(lt, 3)});')
        bubs = o.get("bubble") or []
        bubs = [bubs] if isinstance(bubs, str) else list(bubs)[:3]
        if bubs:  # reel sans parole : bulles posées sur les temps de la musique, empilées comme des messages
            bid = f"bb{i}"
            step = max(0.5, (d - 0.5) / len(bubs))
            html_ = []
            for j, tx in enumerate(bubs):
                parts = re.split(r"\*([^*]+)\*", esc(tx))
                html_.append(f'<div class="bub b{j}">' + "".join(f'<span class="k">{x}</span>' if m % 2 else x for m, x in enumerate(parts)) + '</div>')
                tj = s0 + 0.12 + j * step
                if beats and j:
                    tj = snap_beat(tj + T0e, beats, 0.22, lo=s0 + T0e + 0.3) - T0e
                js.append(f'  tl.fromTo("#{bid} .b{j}", {{ opacity: 0, scale: 0.55, y: {G_(24)} }}, {{ opacity: 1, scale: 1, y: 0, duration: 0.26, '
                          f'ease: "back.out(2.2)", immediateRender: false }}, {round(min(tj, s1 - 0.4), 3)});')
            labels.append(f'    <div class="clip bubs" id="{bid}" data-start="{round(s0, 3)}" data-duration="{d}" data-track-index="{22 + i % 2}">'
                          + "".join(html_) + '</div>')
            n_bub += len(bubs)
        rep.append({"type": "accéléré" if o.get("timelapse") else "plan", "clip": o["clip"], "a": round(s0, 2), "duree": d, "vitesse": round(speed, 2),
                    **{k: v for k, v in rep_shot.items() if v}, **({"bulles": len(bubs)} if bubs else {})})

    # titre d'ouverture et série
    over = []
    if plan.get("title"):
        tdur = round(min(3.2, ends[0] if len(ends) else 3.0), 3)
        over.append(f'    <div class="clip ttl" id="ttl" data-start="0" data-duration="{tdur}" data-track-index="24"><h1>{esc(plan["title"])}</h1></div>')
        js.append('  tl.fromTo("#ttl h1", { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out", immediateRender: false }, 0.1);')
        js.append(f'  tl.to("#ttl", {{ opacity: 0, duration: 0.25 }}, {round(tdur - 0.25, 3)});')
    se = plan.get("series") or {}
    if se:
        top = f'{se.get("unit", "Épisode")} {se.get("n", "")}' + (f' sur {se["of"]}' if se.get("of") else "")
        over.append(f'    <div class="clip ser" id="ser" data-start="0" data-duration="{round(dur, 3)}" data-track-index="25">'
                    f'<span class="sl">{esc(se.get("label", ""))}</span><span class="sn">{esc(top)}</span>'
                    + (f'<i class="sb"><b style="width:{round(100 * float(se["n"]) / float(se["of"]))}%"></b></i>' if se.get("of") and se.get("n") else "")
                    + '</div>')
        js.append('  tl.fromTo("#ser > *", { opacity: 0, y: -14 }, { opacity: 1, y: 0, duration: 0.4, stagger: 0.08, ease: "power2.out", immediateRender: false }, 0.2);')

    # sous-titres de la voix off
    caps, capjs = [], []
    if voice and words and not a.no_captions:
        tl_ = t
        if a.lang and (job / "work" / f"{a.slug}_text_{a.lang}.json").exists():
            tl_ = read_json(job / "work" / f"{a.slug}_text_{a.lang}.json")
        groups = tl_.get("captions", [])
        for gi, g in enumerate(groups):
            stc = round(max(0.05, g["words"][0]["start"] - 0.05), 3)
            nxt = groups[gi + 1]["words"][0]["start"] - 0.05 if gi + 1 < len(groups) else dur
            en = round(min(dur, max(g["end"] + 0.25, stc + 0.4), nxt), 3)
            if en - stc <= 0.1:
                continue
            ws_ = join_numbers(g["words"])  # « 335 000 » jamais coupé
            spans, _, _ = caption_spans(ws_, a.style, False, stc, -99)
            caps.append(f'    <div class="clip cap" id="cap-{g["id"]}" data-start="{stc}" data-duration="{round(en - stc, 3)}" data-track-index="30">'
                        f'<div class="in">{spans}</div></div>')
            capjs.append(f'  cap("cap-{g["id"]}", {stc}, {en}, {json.dumps([[round(max(stc, w["start"]), 3), round(w["end"], 3)] for w in ws_])});')

    # blocs de motion (work/<slug>_motions.json) et temps forts en cartes (work/<slug>_panels.json : chiffres, carte, chrono…),
    # posés sur des mots de la voix off, comme sur un rush
    motion_rep, panel_rep, panel_css = [], [], ""
    mj_ = job / "work" / f"{a.slug}_motions.json"
    if mj_.exists() and words:
        from common import motion_nodes
        mn, motion_rep = motion_nodes(job, read_json(mj_), words, W, H, base_vals={"accent": acc, "font": fam, "top": 22})
        over += mn
        fin_ = [r_["a"] for r_ in motion_rep if r_.get("pose") and str(r_.get("block", "")).startswith("fin")]
        if fin_:  # la carte de fin couvre le cadre : plus de sous-titres dessous
            kept = [(c_, j_) for c_, j_ in zip(caps, capjs) if float(c_.split('data-start="')[1].split('"')[0]) < min(fin_) - 0.1]
            caps, capjs = [c_ for c_, _ in kept], [j_ for _, j_ in kept]
    pj_ = job / "work" / f"{a.slug}_panels.json"
    if pj_.exists() and words:
        import panel as pn_
        PH, off = round(H * 0.44), round(H * 0.15)  # cartes au milieu du cadre
        ph_html, pjs_, panel_rep, layers_ = pn_.nodes(job, read_json(pj_), words, dur, 0.0, W, PH, vis, theme="cards", origin=(0, off))
        over += [ph_html] + layers_
        js += pjs_
        for r_ in sorted((r_ for r_ in panel_rep if r_.get("a") is not None), key=lambda r_: r_["a"]):  # « face » = rien par-dessus
            js.append(f'  tl.set("#panel", {{ autoAlpha: {0 if r_["type"] == "face" else 1} }}, {r_["a"]});')
        panel_css = pn_.css_light(W, PH, fam, vis, cards=True) + f" #panel.paper.light.cards {{ top: {off}px; z-index: 30; }}"

    audio = []
    if voice:
        audio.append(f'    <audio id="voice" class="clip" src="assets/{esc(Path(voice["cut"]).name)}" data-start="0" data-duration="{round(dur, 3)}" '
                     f'data-track-index="8" data-volume="1"></audio>')
    mu = job / "work" / f"{a.slug}_music.json"
    if mu.exists():
        audio.append(f'    <audio id="music" class="clip" src="{read_json(mu)["file"]}" data-start="0" data-duration="{round(dur, 3)}" '
                     f'data-track-index="9" data-volume="{0.35 if voice else 1}"></audio>')

    # accroche animée par style en ouverture : tout le montage est décalé, il démarre sous son volet de sortie
    hk = dict(plan.get("hook") or c.get("hook") or {})
    if a.accroche:
        hk["style"] = a.accroche
    hook_html, T0 = "", 0.0
    if hk.get("style"):
        hname = f"accroche-{hk['style']}"
        block_file(job, hname)
        hdur = float(hk.get("dur", 3.0))
        hv = {"text": hk.get("text") or plan.get("title", ""), "sub": hk.get("sub", ""), "accent": hk.get("accent") or acc,
              "font": (vis.get("titleFont") or {}).get("family") or fam}  # titre de la paire choisie (polices.py)
        hv.update({k: hk[k] for k in ("bg", "ink") if hk.get(k)})
        if hk.get("art") and (job / hk["art"]).exists():  # dessin du sujet (SVG) : references/accroches-dessin.md
            hv["art"] = (job / hk["art"]).read_text(encoding="utf-8")
        hook_html = mount(hname, "hook-anim", 0, hdur, W, H, 26, hv, z=200)
        T0 = round(hdur - 0.45, 3)
        if hk.get("text"):  # le titre est dans l'accroche : pas deux fois
            over = [o_ for o_ in over if 'id="ttl"' not in o_]
            js = [j for j in js if '"#ttl' not in j]
        import re as _re
        sh = lambda n: _re.sub(r'data-start="([\d.]+)"', lambda mm: f'data-start="{round(float(mm.group(1)) + T0, 3)}"', n)
        vids, labels, over, caps, audio = ([sh(n) for n in grp] for grp in (vids, labels, over, caps, audio))
    total, outro = round(dur + T0, 3), ""
    br = c.get("branding", {})
    if br.get("outro") and not a.no_outro:
        block_file(job, br["outro"])
        od = float(br.get("outroDuration", 3.4))
        brand = brand_info(job)
        logo = ""
        if vis.get("logo"):
            lp = ROOT / vis["logo"]
            (job / "assets" / "img").mkdir(parents=True, exist_ok=True)
            shutil.copy2(lp, job / "assets" / "img" / lp.name)
            logo = f"assets/img/{lp.name}"
        outro = mount(br["outro"], "brand-outro", dur + T0, od, W, H, 22,
                      {"logo": logo, "bg": vis.get("bgColor", "#f6f4f0"), "ink": vis.get("inkColor", "#1a1a1a"), "accent": acc,
                       "font": fam, "blend": vis.get("logoBlend", "normal"), "tagline": brand.get("tagline", ""),
                       "info": (brand.get("contact") or {}).get("site", "")}, z=200)
        total = round(dur + T0 + od, 3)

    content_js = "\n".join([caption_js(a.style)] + capjs + js)
    if T0:  # le contenu dans sa propre timeline, décalée de la durée de l'accroche
        content_js = "  const ct = gsap.timeline();\n" + content_js.replace("tl.", "ct.") + f"\n  tl.add(ct, {T0});"
    import panel as pn
    from fonts import brand_faces
    faces = [brand_faces(job, vis), pn.fonts(job)]  # fonts + fontFile + titleFont
    if a.style == "editorial" or (c.get("mots") or {}).get("police") == "serif":
        from common import serif_fonts
        faces.append(serif_fonts(job))
    pbar = vis.get("progressBar")
    cap_size = round((84 if a.style not in ("minimal", "mono") else 56) * u)
    G = lambda x: round(x * u)
    on_acc = "#111" if pn._lum(acc) > 150 else "#fff"
    doc = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={W}, height={H}" />
<title>{esc(a.slug)}</title>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>
  {' '.join(faces)}
  html, body {{ margin: 0; padding: 0; width: {W}px; height: {H}px; overflow: hidden; background: #000; }}
  #root {{ position: relative; width: {W}px; height: {H}px; overflow: hidden; font-family: '{fam}', 'Inter', sans-serif; color: #fff; background: #000; }}
  .shot {{ position: absolute; inset: 0; }}
  .shotv {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; z-index: 2; }}
  #flash {{ position: absolute; inset: 0; background: #fff; opacity: 0; z-index: 15; pointer-events: none; }}
  .shade {{ position: absolute; left: 0; right: 0; top: 0; height: 30%; background: linear-gradient(rgba(0,0,0,.45), transparent); z-index: 10; }}
  .shadeb {{ position: absolute; left: 0; right: 0; bottom: 0; height: 40%; background: linear-gradient(transparent, rgba(0,0,0,.55)); z-index: 10; }}
  .giant {{ position: absolute; left: 0; right: 0; z-index: 3; text-align: center; font-family: {fam}, sans-serif; font-weight: 900; letter-spacing: -.04em;
            line-height: .8; color: #fff; text-shadow: 0 {G(14)}px {G(60)}px rgba(0,0,0,.45); white-space: nowrap; }}
  .giant.front {{ z-index: 12; }}
  .giant .gk {{ display: block; font-weight: 700; letter-spacing: 0; line-height: 1.15; margin-bottom: .05em; }}
  .giant .gb {{ display: block; }}
  .coc {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; z-index: 4; }}
  .lab {{ position: absolute; left: {G(56)}px; top: {G(210)}px; z-index: 20; display: flex; flex-direction: column; align-items: flex-start; gap: {G(12)}px; }}
  .lab b {{ font: 600 {G(34)}px 'IBM Plex Mono', monospace; letter-spacing: .08em; padding: {G(8)}px {G(18)}px; background: {acc}; color: {on_acc}; border-radius: {G(8)}px; }}
  .lab span {{ font-size: {G(64)}px; font-weight: 800; line-height: 1.05; text-shadow: 0 {G(4)}px {G(18)}px rgba(0,0,0,.6); max-width: {G(900)}px; }}
  .lab .tl {{ font: 500 {G(24)}px 'IBM Plex Mono', monospace; font-style: normal; letter-spacing: .1em; padding: {G(6)}px {G(14)}px; border: 2px solid #fff;
             border-radius: 99px; }}
  .ttl {{ position: absolute; inset: 0; z-index: 24; display: flex; align-items: center; justify-content: center; background: rgba(0,0,0,.25); }}
  .ttl h1 {{ margin: 0 {G(70)}px; font-size: {G(110)}px; font-weight: 900; line-height: 1.02; text-align: center; letter-spacing: -.02em;
            text-shadow: 0 {G(6)}px {G(30)}px rgba(0,0,0,.6); text-wrap: balance; }}
  .ser {{ position: absolute; left: {G(56)}px; right: {G(56)}px; top: {G(70)}px; z-index: 25; display: flex; flex-wrap: wrap; align-items: center; gap: {G(16)}px; }}
  .ser .sl {{ font: 600 {G(28)}px 'IBM Plex Mono', monospace; letter-spacing: .12em; text-transform: uppercase; opacity: .9; }}
  .ser .sn {{ font-weight: 800; font-size: {G(30)}px; padding: {G(4)}px {G(14)}px; border-radius: {G(8)}px; background: rgba(0,0,0,.45); }}
  .ser .sb {{ flex-basis: 100%; height: {G(8)}px; border-radius: 99px; background: rgba(255,255,255,.3); overflow: hidden; }}
  .ser .sb b {{ display: block; height: 100%; background: {acc}; }}
  .cmp {{ position: absolute; inset: 0; z-index: 4; overflow: hidden; }}
  .cmp img {{ position: absolute; left: 0; top: 0; width: {W}px; height: {H}px; object-fit: cover; }}
  .cbw {{ position: absolute; left: 0; top: 0; bottom: 0; width: 100%; overflow: hidden; z-index: 2; }}
  .cline {{ position: absolute; left: 0; top: 0; bottom: 0; width: {G(6)}px; margin-left: -{G(3)}px; background: #fff; z-index: 3; box-shadow: 0 0 {G(20)}px rgba(0,0,0,.5); }}
  .ctag {{ position: absolute; top: {G(330)}px; z-index: 4; font: 700 {G(30)}px 'IBM Plex Mono', monospace; letter-spacing: .1em; padding: {G(8)}px {G(16)}px;
          border-radius: {G(8)}px; background: rgba(0,0,0,.6); }}
  .ctag.l {{ left: {G(40)}px; }}
  .ctag.r {{ right: {G(40)}px; background: {acc}; color: {on_acc}; }}
  .clab {{ position: absolute; left: 0; right: 0; top: {round(H * 0.5)}px; z-index: 4; text-align: center; font-size: {G(70)}px; font-weight: 900;
          text-shadow: 0 {G(6)}px {G(24)}px rgba(0,0,0,.7); }}
  .bubs {{ position: absolute; left: {G(70)}px; right: {G(70)}px; top: {round(H * 0.2)}px; z-index: 22; display: flex; flex-direction: column;
          align-items: flex-start; gap: {G(26)}px; }}
  .bub {{ position: relative; max-width: 86%; padding: {G(24)}px {G(34)}px {G(26)}px; border-radius: {G(40)}px; background: #fff; color: #111;
         font-size: {G(58)}px; font-weight: 800; line-height: 1.15; letter-spacing: -.01em; box-shadow: 0 {G(10)}px {G(36)}px rgba(0,0,0,.35);
         transform-origin: 12% 100%; opacity: 0; }}
  .bub::after {{ content: ""; position: absolute; left: {G(34)}px; bottom: -{G(14)}px; width: {G(34)}px; height: {G(34)}px; background: #fff;
                border-radius: 0 0 {G(26)}px 0; transform: skewX(-28deg); z-index: -1; }}
  .bub:nth-child(2) {{ align-self: flex-end; transform-origin: 88% 100%; }}
  .bub:nth-child(2)::after {{ left: auto; right: {G(34)}px; transform: skewX(28deg); border-radius: 0 0 0 {G(26)}px; }}
  .bub .k {{ color: {bubble_ink(acc)}; }}
  .cap {{ position: absolute; left: 0; right: 0; top: {round(H * 0.72)}px; text-align: center; z-index: 40; }}
  .cap .in {{ display: inline-block; max-width: 86%; font-weight: 800; font-size: {cap_size}px; line-height: 1.12; color: #fff;
             text-shadow: 0 {G(4)}px {G(16)}px rgba(0,0,0,.7); }}
  .cap .w {{ display: inline-block; margin: 0 0.07em; {"opacity: 0;" if a.style in ("pop", "duo", "seam", "mono") else ""} }}
{caption_css(a.style, acc)}
{panel_css}
  #pbar {{ position: absolute; left: 6%; right: 6%; bottom: {round(H * 0.035)}px; height: {max(4, round(H * 0.0032))}px; border-radius: 99px;
          background: rgba(255,255,255,.42); overflow: hidden; z-index: 400; }}
  #pbar i {{ display: block; height: 100%; background: {acc}; transform-origin: 0 50%; transform: scaleX(0); }}
</style>
</head>
<body>
  <div id="root" data-composition-id="footage" data-start="0" data-width="{W}" data-height="{H}" data-duration="{total}"{motion_blur_attr(vis)}>
{chr(10).join(vids)}
    <div class="shade"></div><div class="shadeb"></div><div id="flash"></div>
{chr(10).join(labels)}
{chr(10).join(over)}
{chr(10).join(caps)}
{chr(10).join(audio)}
{outro}
{hook_html}
{'    <div id="pbar"><i></i></div>' if pbar else ""}
  </div>
<script>
  window.__timelines = window.__timelines || {{}};
  const tl = gsap.timeline({{ paused: true }});
  const ACCENT = {json.dumps(acc)}, INK = "#ffffff", BOXINK = {json.dumps(on_acc)};
{content_js}
{"  tl.fromTo('#pbar i', { scaleX: 0 }, { scaleX: 1, duration: " + str(total) + ", ease: 'none' }, 0);" if pbar else ""}
  window.__timelines["footage"] = tl;
</script>
</body>
</html>
"""
    import motion
    doc = motion.apply(doc, vis)  # courbes de la marque (punchy / doux), partagées par toute la vidéo
    (job / "index.html").write_text(doc, encoding="utf-8")
    from build_composition import cli_args
    from common import write_json as _wj
    _wj(job / "work" / f"{a.slug}_build.json", {"script": "build_footage.py", "args": cli_args(ap, a)})  # deliver.py rejoue ces options
    if not getattr(a, "no_sfx", False):  # bruitages sur ce qui apparaît (sound_design.py ; "sfx": {"design": false} pour s'en passer)
        sound_design.auto(job)
    out(ok=True, format=f"{W}x{H}", duree=total, plans=rep, voix=bool(voice), sous_titres=len(caps), bulles=n_bub,
        motions=motion_rep or None, panneau=panel_rep or None,
        coupes_sur_la_musique=f"{snapped}/{max(0, len(starts) - 1)}" if beats else "pas de musique analysée",
        suite="npx hyperframes check, puis snapshot pendant quelques plans")


if __name__ == "__main__":
    main()
