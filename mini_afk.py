"""mini-afk : un petit anti-AFK pour Fortnite.

Pas de détection d'image. La manette virtuelle fait juste un petit mouvement de temps
en temps (quelques pas, un coup d'œil avec la caméra), parfois un saut ou une danse.
Aucun tir, aucun bouton d'action.

F9 = ON/OFF   |   F10 = quitter
Interface : mini_interface.py (lancer.bat). Ce fichier marche aussi seul, en console.
"""

import json
import math
import os
import random
import subprocess
import threading
import time

import keyboard
import vgamepad as vg

DOSSIER = os.path.dirname(os.path.abspath(__file__))
FICHIER_CONFIG = os.path.join(DOSSIER, "mini_config.json")

# ---------- RÉGLAGES (modifiables dans l'interface, enregistrés dans mini_config.json) ----------

REGLAGES_DEFAUT = {
    "MARCHER": True,         # quelques pas de temps en temps
    "REGARDER": True,        # mouvements de caméra
    "DANSER": True,          # danses
    "SAUTER": True,          # sauts
    "PAUSE_MIN": 8.0,        # secondes d'immobilité entre deux mouvements (minimum)
    "PAUSE_MAX": 35.0,       # ... (maximum)
    "CHANCE_DANSE": 15.0,    # % de chances qu'un mouvement soit une danse
    "CHANCE_SAUT": 15.0,     # % de chances qu'un mouvement soit un saut
    "PREMIER_PLAN": False,   # interface : fenêtre toujours au premier plan
    "ARRET_FORTNITE": False,       # ferme Fortnite quand le bot a tourné le temps ci-dessous
    "ARRET_FORTNITE_MIN": 60.0,    # ... en minutes
    "TYPE_MANETTE": "ps4",         # manette virtuelle : "ps4" ou "xbox" (pris en compte au lancement)
}
BORNES = {"PAUSE_MIN": (1, 600), "PAUSE_MAX": (1, 600),
          "CHANCE_DANSE": (0, 100), "CHANCE_SAUT": (0, 100),
          "ARRET_FORTNITE_MIN": (5, 1440)}

# Processus fermés par l'option « éteindre Fortnite »
PROCESSUS_FORTNITE = ["FortniteClient-Win64-Shipping.exe", "FortniteClient-Win64-Shipping_EAC_EOS.exe",
                      "FortniteClient-Win64-Shipping_BE.exe", "FortniteLauncher.exe"]

DUREE_DANSE_MIN = 6.0    # après une danse, le perso reste immobile ce temps-là (bouger la coupe)
DUREE_DANSE_MAX = 14.0
STICK_DANSE = "droit"    # joystick poussé au hasard après la touche danse : "droit" ou "gauche"


def valider(brut):
    """Réglages propres à partir de valeurs brutes ; les valeurs invalides reprennent le défaut."""
    r = {}
    for cle, defaut in REGLAGES_DEFAUT.items():
        v = brut.get(cle, defaut)
        if isinstance(defaut, bool):
            r[cle] = bool(v)
        elif isinstance(defaut, str):
            v = str(v).strip().lower()
            r[cle] = v if v in ("ps4", "xbox") else defaut
        else:
            try:
                v = float(v)
            except (TypeError, ValueError):
                v = defaut
            mini, maxi = BORNES[cle]
            r[cle] = min(max(v, mini), maxi)
    if r["PAUSE_MAX"] < r["PAUSE_MIN"]:
        r["PAUSE_MAX"] = r["PAUSE_MIN"]
    return r


def lire_config():
    try:
        with open(FICHIER_CONFIG, encoding="utf-8") as f:
            donnees = json.load(f)
        return valider(donnees if isinstance(donnees, dict) else {})
    except (OSError, ValueError):
        return dict(REGLAGES_DEFAUT)


reglages = lire_config()


def changer(cle, valeur, enregistrer=True):
    """Change un réglage, l'applique tout de suite et l'enregistre. Retourne les réglages."""
    global reglages
    reglages = valider({**reglages, cle: valeur})
    if enregistrer:
        try:
            with open(FICHIER_CONFIG, "w", encoding="utf-8") as f:
                json.dump(reglages, f, indent=2, ensure_ascii=False)
        except OSError as e:
            print("Impossible d'enregistrer mini_config.json :", e)
    return reglages


# La manette est créée une fois pour toutes : changer de type demande de relancer mini-afk.
TYPE_MANETTE = reglages["TYPE_MANETTE"]

# ---------- MANETTE ----------

if TYPE_MANETTE == "xbox":
    pad = vg.VX360Gamepad()
    BTN_SAUT = vg.XUSB_BUTTON.XUSB_GAMEPAD_A
    SENS_Y = -1          # axe Y inversé par rapport à la manette PS4
else:
    pad = vg.VDS4Gamepad()
    BTN_SAUT = vg.DS4_BUTTONS.DS4_BUTTON_CROSS
    SENS_Y = 1

running = False
derniere_action = ""     # texte affiché par l'interface
debut_session = 0.0      # moment du dernier passage sur ON (sert au délai avant de fermer Fortnite)


def rnd(a, b):
    return random.uniform(a, b)


def set_sticks(lx=0.0, ly=0.0, rx=0.0, ry=0.0):
    """lx/ly = déplacement (ly > 0 : avancer), rx/ry = caméra."""
    pad.left_joystick_float(x_value_float=lx, y_value_float=-ly * SENS_Y)
    pad.right_joystick_float(x_value_float=rx, y_value_float=ry * SENS_Y)
    pad.update()


def touche_danse(appuyee):
    """Flèche du bas de la manette."""
    if TYPE_MANETTE == "xbox":
        bouton = vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN
        if appuyee:
            pad.press_button(button=bouton)
        else:
            pad.release_button(button=bouton)
    else:
        d = vg.DS4_DPAD_DIRECTIONS
        pad.directional_pad(direction=d.DS4_BUTTON_DPAD_SOUTH if appuyee else d.DS4_BUTTON_DPAD_NONE)
    pad.update()


def relacher():
    pad.reset()
    pad.update()


def attendre(secondes):
    """Attend sans bloquer l'arrêt. Retourne False si le bot a été mis sur OFF."""
    fin = time.time() + secondes
    while time.time() < fin:
        if not running:
            return False
        time.sleep(0.05)
    return running


# ---------- MOUVEMENTS ----------

def petits_pas():
    """Quelques pas dans une direction au hasard."""
    lx, ly = random.choice([(0, 1), (0, 1), (0, -1), (-1, 0), (1, 0),
                            (0.7, 0.7), (-0.7, 0.7)])
    force = rnd(0.6, 1.0)
    fin = time.time() + rnd(0.3, 1.4)
    while time.time() < fin and running:
        set_sticks(lx=lx * force, ly=ly * force)
        time.sleep(0.05)
    set_sticks()


def coup_d_oeil():
    """Tourne un peu la caméra."""
    sens = random.choice([-1, 1])
    fin = time.time() + rnd(0.3, 1.2)
    while time.time() < fin and running:
        set_sticks(rx=sens * rnd(0.3, 0.7), ry=rnd(-0.15, 0.15))
        time.sleep(0.05)
    set_sticks()


def pas_et_regard():
    """Avance un peu en tournant la caméra."""
    sens = random.choice([-1, 1])
    fin = time.time() + rnd(0.5, 1.6)
    while time.time() < fin and running:
        set_sticks(ly=rnd(0.6, 1.0), rx=sens * rnd(0.2, 0.5))
        time.sleep(0.05)
    set_sticks()


def sauter():
    """Un saut sur place."""
    set_sticks()
    pad.press_button(button=BTN_SAUT)
    pad.update()
    time.sleep(rnd(0.08, 0.18))
    pad.release_button(button=BTN_SAUT)
    pad.update()
    attendre(rnd(0.4, 0.9))


def danser():
    """Touche danse maintenue, joystick poussé dans une direction au hasard (choix dans la
    roue des emotes), puis tout est relâché et le perso reste immobile le temps de la danse."""
    set_sticks()
    touche_danse(True)
    time.sleep(0.4)                          # laisse la roue des emotes s'ouvrir
    angle = rnd(0, 2 * math.pi)
    x, y = math.cos(angle), math.sin(angle)
    if STICK_DANSE == "gauche":
        pad.left_joystick_float(x_value_float=x, y_value_float=y)
    else:
        pad.right_joystick_float(x_value_float=x, y_value_float=y)
    pad.update()
    time.sleep(0.5)                          # direction tenue le temps d'être prise en compte
    touche_danse(False)                      # relâcher la touche valide l'emote pointée
    time.sleep(0.15)
    set_sticks()
    attendre(rnd(DUREE_DANSE_MIN, DUREE_DANSE_MAX))


NOMS = {petits_pas: "quelques pas", coup_d_oeil: "coup d'œil", pas_et_regard: "pas + regard",
        sauter: "saut", danser: "danse"}


def choisir():
    """Prochain mouvement selon les réglages activés, ou None si tout est désactivé."""
    r = reglages
    tirage = random.random() * 100
    if r["DANSER"] and tirage < r["CHANCE_DANSE"]:
        return danser
    tirage -= r["CHANCE_DANSE"] if r["DANSER"] else 0
    if r["SAUTER"] and tirage < r["CHANCE_SAUT"]:
        return sauter
    choix = []
    if r["MARCHER"]:
        choix += [(petits_pas, 5)]
    if r["REGARDER"]:
        choix += [(coup_d_oeil, 3)]
    if r["MARCHER"] and r["REGARDER"]:
        choix += [(pas_et_regard, 3)]
    if not choix:
        # Ni marche ni caméra : on retombe sur ce qui reste d'activé
        restants = [a for a, actif in ((danser, r["DANSER"]), (sauter, r["SAUTER"])) if actif]
        return random.choice(restants) if restants else None
    return random.choices([a for a, _ in choix], weights=[p for _, p in choix], k=1)[0]


def boucle():
    global derniere_action
    while True:
        if not running:
            time.sleep(0.1)
            continue
        if not attendre(rnd(reglages["PAUSE_MIN"], reglages["PAUSE_MAX"])):
            continue
        action = choisir()
        if action is None:
            continue
        derniere_action = f"{time.strftime('%H:%M:%S')}  {NOMS[action]}"
        print(derniere_action)
        action()
        if running:
            set_sticks()


# ---------- ÉTEINDRE FORTNITE ----------

def temps_restant():
    """Secondes avant la fermeture de Fortnite, ou None si l'option est coupée ou le bot arrêté."""
    if not (running and reglages["ARRET_FORTNITE"]):
        return None
    return max(0.0, debut_session + reglages["ARRET_FORTNITE_MIN"] * 60 - time.time())


def fermer_fortnite():
    """Tue les processus de Fortnite. Retourne True si au moins un a été fermé."""
    ferme = False
    for nom in PROCESSUS_FORTNITE:
        try:
            r = subprocess.run(["taskkill", "/F", "/T", "/IM", nom], capture_output=True, timeout=20,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ferme = ferme or r.returncode == 0
        except (OSError, subprocess.SubprocessError) as e:
            print("Fermeture de", nom, "impossible :", e)
    return ferme


def minuterie_fortnite():
    global running, derniere_action
    while True:
        time.sleep(1)
        if temps_restant() == 0:
            running = False              # le bot s'arrête avec le jeu
            relacher()
            ferme = fermer_fortnite()
            derniere_action = (f"{time.strftime('%H:%M:%S')}  "
                               + ("Fortnite fermé" if ferme else "Fortnite introuvable (déjà fermé ?)"))
            print(derniere_action)


# ---------- LANCEMENT ----------

def toggle():
    global running, debut_session
    running = not running
    print("ON" if running else "OFF")
    if running:
        debut_session = time.time()
    else:
        relacher()


def quitter():
    try:
        relacher()
    except Exception:
        pass
    os._exit(0)


_demarre = False


def demarrer():
    global _demarre
    if _demarre:
        return
    _demarre = True
    keyboard.add_hotkey("f9", toggle)
    keyboard.add_hotkey("f10", quitter)
    threading.Thread(target=boucle, daemon=True).start()
    threading.Thread(target=minuterie_fortnite, daemon=True).start()
    print(f"mini-afk prêt (manette {TYPE_MANETTE}) : F9 = ON/OFF | F10 = quitter")


if __name__ == "__main__":
    demarrer()
    keyboard.wait()
