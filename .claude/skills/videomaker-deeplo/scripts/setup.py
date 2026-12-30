"""INSTALLATION de Deeplo Video Maker sur une nouvelle machine (Windows, macOS, Linux).

  python setup.py plan        # dit ce qui manque, ne modifie rien (à lancer en premier)
  python setup.py install     # installe ce qui manque : paquets Python, skills HyperFrames, modèle Whisper, .env
  python setup.py test        # vrai test de bout en bout : voix locale -> sous-titres -> rendu de 4 s

L'agent montre `plan` à l'utilisateur et attend son « go » avant `install`. Les outils système (ffmpeg, Node 22+,
yt-dlp) ne sont pas installés d'office : `plan` donne la commande exacte pour la machine. Un Python qui refuse pip (Mac
Homebrew, Linux récents) ou trop ancien : `install` crée un environnement à part dans `.venv/` (voir pyenv.py).
"""
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pyenv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SKILLS = Path.home() / ".claude" / "skills"
HF = "hyperframes@0.9.71"
NPX = ["cmd", "/c", "npx"] if os.name == "nt" else ["npx"]
PIP = ["requests", "numpy", "scipy", "librosa", "matplotlib", "faster-whisper", "kokoro-onnx", "soundfile", "Pillow", "opencv-python-headless"]
MODULE = {"faster-whisper": "faster_whisper", "kokoro-onnx": "kokoro_onnx", "Pillow": "PIL", "opencv-python-headless": "cv2"}
OS = platform.system()

SYS_HINT = {
    "ffmpeg": {"Windows": "winget install Gyan.FFmpeg", "Darwin": "brew install ffmpeg", "Linux": "sudo apt install ffmpeg"},
    "node": {"Windows": "winget install OpenJS.NodeJS.LTS", "Darwin": "brew install node", "Linux": "nodesource ou apt (Node 22+)"},
    "yt-dlp": {"Windows": "winget install yt-dlp.yt-dlp", "Darwin": "brew install yt-dlp", "Linux": "pipx install yt-dlp"},
    "python": {"Windows": "winget install Python.Python.3.12", "Darwin": "brew install python@3.13", "Linux": "sudo apt install python3 python3-venv"},
}


def run(cmd, **kw):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=kw.pop("timeout", 900), **kw)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def state():
    s = {"os": f"{OS} {platform.machine()}", "cpu": os.cpu_count(), "system": {}, "python": {}, "skills": {}, "models": {}, "env": {}}
    for t in ("ffmpeg", "ffprobe", "yt-dlp"):
        s["system"][t] = bool(shutil.which(t))
    code, v = run(["node", "-v"])
    m = re.search(r"v(\d+)", v)
    s["system"]["node22"] = bool(m) and int(m.group(1)) >= 22
    for p in PIP:
        s["python"][p] = importlib.util.find_spec(MODULE.get(p, p)) is not None
    for k in ("hyperframes", "hyperframes-cli", "hyperframes-registry", "media-use", "openverse-sfx"):
        s["skills"][k] = (SKILLS / k / "SKILL.md").exists()
    hub = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    # le dossier existe dès le début du téléchargement : seul model.bin prouve qu'il est complet
    s["models"]["whisper-large-v3-turbo"] = any(hub.glob("models--*faster-whisper-large-v3-turbo/snapshots/*/model.bin")) if hub.exists() else False
    env = ROOT / ".env"
    txt = env.read_text(encoding="utf-8") if env.exists() else ""
    s["env"]["fichier .env"] = env.exists()
    s["env"]["GEMINI_API_KEY (voix off)"] = bool(re.search(r"^GEMINI_API_KEY=\S+", txt, re.M))
    s["env"]["FISH_API_KEY (optionnelle)"] = bool(re.search(r"^FISH_API_KEY=\S+", txt, re.M))
    s["env"]["GROQ_API_KEY (optionnelle)"] = bool(re.search(r"^GROQ_API_KEY=\S+", txt, re.M)) or \
        (Path.home() / ".config" / "groq" / "api_key").exists()
    s["env"]["PIXABAY_API_KEY (optionnelle)"] = bool(re.search(r"^PIXABAY_API_KEY=\S+", txt, re.M))
    return s


def groq_key():
    return bool(os.environ.get("GROQ_API_KEY")) or state_env("GROQ_API_KEY") or (Path.home() / ".config" / "groq" / "api_key").exists()


def state_env(name):
    env = ROOT / ".env"
    return bool(re.search(rf"^{name}=\S+", env.read_text(encoding="utf-8"), re.M)) if env.exists() else False


def missing(s=None):
    """Ce qui empêche vraiment de monter une vidéo (accueil : onboard.py status). Les clés ne bloquent pas."""
    s = s or state()
    res = [{"node22": "Node 22 ou plus"}.get(t, t) for t, ok in s["system"].items() if not ok and t != "yt-dlp"]
    miss = [p for p, ok in s["python"].items() if not ok]
    if miss:
        res.append(f"{len(miss)} paquets Python ({', '.join(miss[:4])}{'…' if len(miss) > 4 else ''})")
    if not all(s["skills"].values()):
        res.append("skills HyperFrames / openverse-sfx")
    if not s["models"]["whisper-large-v3-turbo"] and not groq_key():
        res.append("modèle de transcription (~1,6 Go)")
    return res


def plan():
    s = state()
    todo, manual = [], []
    if pyenv.best_python() is None:
        manual.append(SYS_HINT["python"].get(OS, "installer Python 3.12"))
    elif (pyenv.managed() or not pyenv.version_ok()) and not pyenv.venv_python():
        todo.append("environnement Python à part (.venv/, le Python du système refuse les paquets)")
    for t, ok in s["system"].items():
        if not ok:
            key = "node" if t == "node22" else ("ffmpeg" if t in ("ffmpeg", "ffprobe") else t)
            hint = SYS_HINT.get(key, {}).get(OS, "")
            if hint and hint not in manual:
                manual.append(hint)
    miss_py = [p for p, ok in s["python"].items() if not ok]
    if miss_py:
        todo.append(f"paquets Python : {' '.join(miss_py)}")
    if not all(s["skills"].values()):
        todo.append("skills HyperFrames + openverse-sfx (~/.claude/skills)")
    if not s["models"]["whisper-large-v3-turbo"]:
        todo.append("modèle de transcription Whisper large-v3-turbo (~1,6 Go, une fois)")
    if not s["env"]["fichier .env"]:
        todo.append("fichier .env (clés vides à remplir)")
    print(json.dumps({"etat": s, "a_installer_par_l_agent": todo, "a_installer_par_l_utilisateur_ou_l_agent": manual,
                      "pret": not todo and not manual,
                      "duree_estimee_min": 3 + 8 * (not s["models"]["whisper-large-v3-turbo"]) + 2 * len(miss_py) // 3},
                     ensure_ascii=False, indent=1))


def pip(*pkgs):
    return run([sys.executable, "-m", "pip", "install", "-q", *([] if pyenv.in_venv() else ["--user"]), *pkgs])


def install():
    if (pyenv.managed() or not pyenv.version_ok()) and not pyenv.in_venv():
        py = pyenv.best_python()
        code, o = run([py, "-m", "venv", str(pyenv.VENV)]) if py else (1, "aucun Python 3.10 à 3.14 trouvé")
        if code or not pyenv.venv_python():
            print(json.dumps({"ok": False, "etape": "environnement Python (.venv)", "log": o[-400:],
                              "a_faire": SYS_HINT["python"].get(OS, "installer Python 3.12")}, ensure_ascii=False))
            sys.exit(1)
        pyenv.enter()  # la suite s'exécute dans .venv
    s = state()
    steps = []
    miss_py = [p for p, ok in s["python"].items() if not ok]
    if miss_py:
        code, o = pip(*miss_py)
        bad = []
        if code:  # un seul paquet refusé bloquait tous les autres : un par un, et on dit lequel manque
            bad = [{"paquet": p, "log": log[-200:]} for p in miss_py for c_, log in [pip(p)] if c_]
        steps.append({"paquets Python": miss_py, "ok": not bad, **({"echecs": bad} if bad else {})})
    if importlib.util.find_spec("mediapipe") is None:  # facultatif (clignements aux coupes) ; --no-deps : sinon il
        # ajoute opencv-contrib par-dessus opencv-python-headless (deux paquets dans le même dossier cv2)
        code, o = pip("--no-deps", "mediapipe", "absl-py", "flatbuffers", "protobuf")
        steps.append({"mediapipe (facultatif)": "pip --no-deps", "ok": code == 0, "log": o[-300:] if code else ""})
    if not all(s["skills"][k] for k in ("hyperframes", "hyperframes-cli", "hyperframes-registry", "media-use")):
        tmp = Path(tempfile.mkdtemp())
        code, o = run(NPX + ["--yes", HF, "init", "hf-skills", "--example", "blank", "--non-interactive"], cwd=tmp)
        shutil.rmtree(tmp, ignore_errors=True)
        steps.append({"skills hyperframes": "init (installe les skills)", "ok": code == 0, "log": o[-300:] if code else ""})
    if not s["skills"]["openverse-sfx"]:
        code, o = run(NPX + ["--yes", "@opendirectory.dev/skills", "install", "openverse-sfx", "--target", "claude"])
        steps.append({"openverse-sfx": "npx @opendirectory.dev/skills", "ok": code == 0, "log": o[-300:] if code else ""})
    if not s["models"]["whisper-large-v3-turbo"]:
        code, o = run([sys.executable, "-c", "from faster_whisper import WhisperModel; WhisperModel('large-v3-turbo', device='cpu', compute_type='int8')"],
                      env={**os.environ, "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}, timeout=3600)
        steps.append({"whisper large-v3-turbo": "téléchargé", "ok": code == 0, "log": o[-300:] if code else ""})
    if not (ROOT / ".env").exists():
        (ROOT / ".env").write_text("# Deeplo Video Maker : clés (ne jamais partager ce fichier)\n"
                                   "# Gemini TTS : voix off gratuite (aistudio.google.com/apikey)\nGEMINI_API_KEY=\n"
                                   "# Fish Audio : facultatif (clonage de voix, payant)\nFISH_API_KEY=\n"
                                   "# Groq : facultatif (transcription rapide en ligne)\nGROQ_API_KEY=\n"
                                   "# Pixabay : facultatif (plans de coupe photo / vidéo)\nPIXABAY_API_KEY=\n", encoding="utf-8")
        steps.append({".env": "créé", "ok": True})
    for d in ("jobs", "brands", "library", "sounds"):
        (ROOT / d).mkdir(exist_ok=True)
    left = missing()
    print(json.dumps({"ok": not left, "etapes": steps, "manque_encore": left, "python": pyenv.command(),
                      "suite": "setup.py test" if not left else "corriger ce qui manque, puis relancer setup.py install"},
                     ensure_ascii=False, indent=1))


def test():
    """Vrai test : un job jetable, voix locale de 2 phrases, sous-titres, composition, check et rendu de 4 s."""
    env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1", "HYPERFRAMES_PYTHON": sys.executable}
    py = lambda *a: run([sys.executable, str(HERE / a[0]), *a[1:]], env=env)
    code, o = py("new_job.py", "Test", "installation")
    if code:
        return print(json.dumps({"ok": False, "etape": "new_job", "log": o[-500:]}, ensure_ascii=False))
    job = Path(json.loads(o.strip().splitlines()[-1])["job"])
    (job / "work" / "t_storyboard.json").write_text(json.dumps({"scenes": [
        {"kind": "hook", "kicker": "Test", "text": "Installation réussie", "voice": "Bonjour, l'installation fonctionne."},
        {"kind": "cta", "text": "Prêt à monter", "sub": "Deeplo Video Maker", "voice": "Tout est prêt."}]}, ensure_ascii=False),
        encoding="utf-8")
    report = {"job": str(job)}
    for step in (["voice.py", str(job), "t", "--engine", "local"], ["build_text.py", str(job), "t"],
                 ["build_scenes.py", str(job), "t", "--no-sfx"]):
        code, o = py(*step)
        report[step[0]] = "ok" if code == 0 else o[-400:]
        if code:
            return print(json.dumps({"ok": False, **report}, ensure_ascii=False, indent=1))
    code, o = run(NPX + ["--yes", HF, "check"], cwd=job)
    report["check"] = "ok" if "Check passed" in o else o[-400:]
    code, o = run(NPX + ["--yes", HF, "render", "-q", "draft", "-w", "4", "--end", "4", "-o", "renders/test.mp4"], cwd=job)
    out = job / "renders" / "test.mp4"
    report["rendu"] = f"ok ({out.stat().st_size // 1024} Ko)" if out.exists() else o[-400:]
    ok = all(v == "ok" or str(v).startswith("ok") for k, v in report.items() if k != "job")
    if ok:
        shutil.rmtree(job, ignore_errors=True)
    print(json.dumps({"ok": ok, **report, "note": "job de test supprimé" if ok else "job de test gardé pour diagnostic"},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    pyenv.enter()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    {"plan": plan, "install": install, "test": test}.get(cmd, plan)()
