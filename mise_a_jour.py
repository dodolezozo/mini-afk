"""Vérifie et installe les mises à jour de mini-afk depuis GitHub.

La version est le contenu de version.txt. Pour publier une mise à jour : augmenter le
numéro dans version.txt et pousser sur GitHub."""

import io
import os
import re
import shutil
import subprocess
import time
import urllib.request
import zipfile

DEPOT = "dodolezozo/mini-afk"      # compte/dépôt GitHub où mini-afk est publié
BRANCHE = "main"
URL_VERSION = f"https://raw.githubusercontent.com/{DEPOT}/{BRANCHE}/version.txt"
URL_ZIP = f"https://codeload.github.com/{DEPOT}/zip/refs/heads/{BRANCHE}"

DOSSIER = os.path.dirname(os.path.abspath(__file__))
FICHIER_VERSION = os.path.join(DOSSIER, "version.txt")

# Jamais écrasés par une mise à jour : réglages et fichiers propres à ce PC.
FICHIERS_PROTEGES = {"mini_config.json"}
DOSSIERS_PROTEGES = {".git", "__pycache__"}


def version_locale():
    try:
        with open(FICHIER_VERSION, encoding="utf-8") as f:
            return f.read().strip() or "0.0.0"
    except OSError:
        return "0.0.0"


def _decouper(version):
    return tuple(int(n) for n in re.findall(r"\d+", version)) or (0,)


def _telecharger(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "mini-afk", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def disponible():
    """True si GitHub a une version plus récente que celle de ce dossier.
    False aussi quand GitHub est injoignable : on ne propose alors rien."""
    try:
        distante = _telecharger(f"{URL_VERSION}?t={int(time.time())}").decode("utf-8").strip()
    except Exception:
        return False
    if not re.fullmatch(r"\d+(\.\d+)*", distante):
        return False
    return _decouper(distante) > _decouper(version_locale())


def mettre_a_jour():
    """Installe la dernière version. Lève une exception en cas d'échec.
    - Dossier cloné avec git : `git pull --ff-only` (refuse plutôt que d'écraser du travail local).
    - Sinon : télécharge le zip de GitHub et remplace les fichiers du programme."""
    if os.path.isdir(os.path.join(DOSSIER, ".git")) and shutil.which("git"):
        r = subprocess.run(["git", "pull", "--ff-only", "origin", BRANCHE], cwd=DOSSIER,
                           capture_output=True, text=True, timeout=120,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            raise RuntimeError("git pull a échoué :\n" + (r.stderr or r.stdout).strip())
        return

    archive = zipfile.ZipFile(io.BytesIO(_telecharger(URL_ZIP, timeout=60)))
    dossier_reel = os.path.realpath(DOSSIER)
    for info in archive.infolist():
        if info.is_dir():
            continue
        # Le zip contient un dossier racine "mini-afk-main/" : on l'enlève.
        morceaux = info.filename.split("/", 1)
        if len(morceaux) < 2 or not morceaux[1]:
            continue
        relatif = morceaux[1]
        if relatif.split("/", 1)[0] in DOSSIERS_PROTEGES or relatif in FICHIERS_PROTEGES:
            continue
        cible = os.path.realpath(os.path.join(DOSSIER, *relatif.split("/")))
        if os.path.commonpath([cible, dossier_reel]) != dossier_reel:
            continue  # chemin suspect qui sortirait du dossier
        os.makedirs(os.path.dirname(cible), exist_ok=True)
        temporaire = cible + ".maj"
        with open(temporaire, "wb") as f:
            f.write(archive.read(info))
        os.replace(temporaire, cible)
