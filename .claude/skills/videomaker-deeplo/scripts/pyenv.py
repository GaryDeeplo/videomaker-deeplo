"""Environnement Python du skill (stdlib seulement).

Sur Mac (Homebrew) et les Linux récents, le Python du système refuse `pip install` (« externally-managed-environment »).
setup.py crée alors un environnement à part, `.venv/` à la racine du projet. setup, onboard et check y passent tout
seuls ; pour les autres scripts, `onboard.py status` renvoie la commande à utiliser (clé `python`).
"""
import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
VENV = ROOT / ".venv"
PY_MIN, PY_MAX = (3, 10), (3, 14)  # versions couvertes par les paquets utilisés


def venv_python():
    p = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return p if p.exists() else None


def in_venv():
    return sys.prefix != sys.base_prefix


def managed():
    """Le Python courant refuse-t-il pip ? (fichier EXTERNALLY-MANAGED, PEP 668)"""
    return not in_venv() and (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").exists()


def enter():
    """Relance le script courant dans `.venv` s'il existe et qu'on n'y est pas déjà."""
    p = venv_python()
    if p and not in_venv():
        sys.exit(subprocess.run([str(p), *sys.argv]).returncode)


def command():
    """La commande Python à écrire devant les scripts du skill (depuis la racine du projet)."""
    p = venv_python()
    if p:
        return p.relative_to(ROOT).as_posix()
    return "python" if shutil.which("python") else "python3"


def version_ok():
    return PY_MIN <= sys.version_info[:2] <= PY_MAX


def best_python():
    """Un Python compatible déjà installé sur la machine (pour créer `.venv`), sinon None."""
    if version_ok():
        return sys.executable
    for v in range(PY_MAX[1] - 1, PY_MIN[1] - 1, -1):
        p = shutil.which(f"python3.{v}")
        if p:
            return p
    return None
