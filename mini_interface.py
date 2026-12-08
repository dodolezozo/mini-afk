"""mini-afk : petite interface dorée façon verre. Onglet Bot (état + marche/arrêt) et onglet Réglages."""

import base64
import ctypes
import os
import struct
import subprocess
import sys
import threading
import time
import zlib
import tkinter as tk
from tkinter import messagebox

try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # net sur écrans 125 %+
except Exception:
    pass

try:
    import numpy as np
    import mini_afk as bot
    import mise_a_jour
except Exception as e:      # ex. pilote ViGEmBus absent
    racine = tk.Tk()
    racine.withdraw()
    messagebox.showerror("mini-afk", f"Impossible de démarrer mini-afk :\n\n{e}")
    sys.exit(1)

# ---------- Couleurs ----------

OR = (214, 176, 78)
OR_CLAIR = (242, 214, 140)
IVOIRE = (243, 234, 215)
HEX_OR = "#d6b04e"
HEX_OR_CLAIR = "#f2d68c"
HEX_IVOIRE = "#f3ead7"
HEX_DISCRET = "#a39a86"
HEX_SOMBRE = "#1b1610"
POLICE = "Segoe UI"

L = 400                   # largeur de la fenêtre, avant mise à l'échelle de l'écran
H_BOT = 260               # hauteur de l'onglet Bot : barre + état seulement
H_REGLAGES = 868          # hauteur de l'onglet Réglages
BARRE = 40                # hauteur de la barre du haut (zone qui sert à déplacer la fenêtre)

ROUGE_MAC = (255, 95, 87)
JAUNE_MAC = (254, 188, 46)
VERT_MAC = (40, 200, 64)

user32 = ctypes.windll.user32
user32.GetParent.restype = ctypes.c_void_p
user32.GetParent.argtypes = [ctypes.c_void_p]
_GetStyle = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
_SetStyle = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
_GetStyle.restype = ctypes.c_ssize_t
_GetStyle.argtypes = [ctypes.c_void_p, ctypes.c_int]
_SetStyle.restype = ctypes.c_ssize_t
_SetStyle.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]

INTERRUPTEURS = [
    ("MARCHER", "Marcher", "quelques pas de temps en temps"),
    ("REGARDER", "Regarder autour", "petits mouvements de caméra"),
    ("DANSER", "Danser", "touche danse + direction au hasard"),
    ("SAUTER", "Sauter", "un saut sur place"),
]
# clé, libellé, unité, pas
VALEURS = [
    ("PAUSE_MIN", "Pause minimum", "s", 1),
    ("PAUSE_MAX", "Pause maximum", "s", 1),
    ("CHANCE_DANSE", "Chance de danse", "%", 5),
    ("CHANCE_SAUT", "Chance de saut", "%", 5),
]
PAS = {cle: pas for cle, _, _, pas in VALEURS}


# ---------- Dessin (numpy) ----------

def png(image):
    """Image numpy (h, w, 3) -> PhotoImage, sans dépendance autre que zlib."""
    img = np.clip(image, 0, 255).astype(np.uint8)
    h, w = img.shape[:2]
    lignes = np.zeros((h, w * 3 + 1), np.uint8)       # 1 octet de filtre (0) par ligne
    lignes[:, 1:] = img.reshape(h, w * 3)

    def bloc(nom, donnees):
        return (struct.pack(">I", len(donnees)) + nom + donnees
                + struct.pack(">I", zlib.crc32(nom + donnees) & 0xFFFFFFFF))

    fichier = (b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
               + bloc(b"IDAT", zlib.compress(lignes.tobytes(), 6)) + bloc(b"IEND", b""))
    return tk.PhotoImage(data=base64.b64encode(fichier).decode("ascii"), format="png")


def grille(w, h):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    return x + 0.5, y + 0.5


def distance_arrondi(x, y, x0, y0, x1, y1, r):
    """Distance signée à un rectangle aux coins arrondis (négative à l'intérieur)."""
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    dx = np.abs(x - cx) - ((x1 - x0) / 2 - r)
    dy = np.abs(y - cy) - ((y1 - y0) / 2 - r)
    return np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0) - r


def melanger(img, couleur, alpha):
    """Pose `couleur` sur l'image avec l'opacité `alpha` (tableau h x w, 0 à 1)."""
    a = np.clip(alpha, 0, 1)[..., None]
    img[:] = img * (1 - a) + np.array(couleur, np.float32) * a


def fond(w, h, e):
    """Fond sombre et chaud, avec deux halos dorés qui donnent de la profondeur au verre."""
    x, y = grille(w, h)
    t = (y / h)[..., None]
    img = np.array((30, 25, 18), np.float32) * (1 - t) + np.array((10, 9, 8), np.float32) * t
    for cx, cy, rayon, couleur, force in ((70 * e, 60 * e, 170 * e, OR, 0.42),
                                          (w - 40 * e, h * 0.62, 190 * e, (190, 120, 45), 0.26),
                                          (w * 0.45, h + 20 * e, 160 * e, (120, 80, 30), 0.22)):
        halo = np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * rayon ** 2)) * force
        melanger(img, couleur, halo)
    return img


def verre(img, x0, y0, x1, y1, r, e, teinte=0.075):
    """Panneau de verre : voile clair, reflet en haut, liseré lumineux."""
    h, w = img.shape[:2]
    x, y = grille(w, h)
    d = distance_arrondi(x, y, x0, y0, x1, y1, r)
    dedans = np.clip(0.5 - d, 0, 1)
    haut = np.clip(1 - (y - y0) / max(1.0, (y1 - y0)), 0, 1)
    melanger(img, (255, 248, 232), dedans * (teinte + 0.06 * haut ** 2))
    reflet = dedans * np.exp(-((y - y0) / (16 * e)) ** 2) * 0.10             # reflet sous le bord haut
    melanger(img, (255, 255, 255), reflet)
    lisere = np.clip(1 - np.abs(d + 0.6 * e) / (0.9 * e), 0, 1)
    melanger(img, (255, 232, 180), lisere * (0.16 + 0.34 * haut))


def capsule(img, x0, y0, x1, y1, e, allume):
    """Interrupteur / bouton en forme de pilule : doré s'il est allumé, verre sinon."""
    h, w = img.shape[:2]
    x, y = grille(w, h)
    r = (y1 - y0) / 2
    d = distance_arrondi(x, y, x0, y0, x1, y1, r)
    dedans = np.clip(0.5 - d, 0, 1)
    haut = np.clip(1 - (y - y0) / (y1 - y0), 0, 1)
    if allume:
        t = haut[..., None]
        couleur = np.array(OR_CLAIR, np.float32) * t + np.array((196, 152, 52), np.float32) * (1 - t)
        a = dedans[..., None] * 0.96
        img[:] = img * (1 - a) + couleur * a
        melanger(img, (255, 255, 255), dedans * np.exp(-((y - y0) / (5 * e)) ** 2) * 0.35)
    else:
        melanger(img, (255, 248, 232), dedans * (0.10 + 0.06 * haut))
        lisere = np.clip(1 - np.abs(d + 0.6 * e) / (0.9 * e), 0, 1)
        melanger(img, (255, 232, 180), lisere * (0.22 + 0.30 * haut))


def disque(img, cx, cy, r, couleur, ombre=True):
    h, w = img.shape[:2]
    x, y = grille(w, h)
    if ombre:
        melanger(img, (0, 0, 0), np.exp(-((x - cx) ** 2 + (y - cy - r * 0.18) ** 2) / (2 * (r * 0.85) ** 2)) * 0.30)
    d = np.hypot(x - cx, y - cy) - r
    melanger(img, couleur, np.clip(0.5 - d, 0, 1))
    melanger(img, (255, 255, 255), np.clip(0.5 - d, 0, 1) * np.clip(1 - (y - (cy - r)) / (r * 1.2), 0, 1) * 0.35)


# ---------- Fenêtre ----------

def duree(minutes):
    """90 -> « 1 h 30 », 45 -> « 45 min »."""
    minutes = int(round(minutes))
    if minutes < 60:
        return f"{minutes} min"
    h, m = divmod(minutes, 60)
    return f"{h} h {m:02d}" if m else f"{h} h"


class MiniInterface(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("mini-afk")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", bot.quitter)
        self.e = max(1.0, self.winfo_fpixels("1i") / 96.0)      # échelle de l'écran
        e = self.e
        w, h = int(L * e), int(H_REGLAGES * e)
        self.largeur = w
        self.hauteurs = {"bot": int(H_BOT * e), "regl": h}
        self.onglet = "bot"
        x = max(0, (self.winfo_screenwidth() - w) // 2)          # centrée à l'ouverture
        y = max(0, (self.winfo_screenheight() - h) // 3)
        self.geometry(f"{w}x{self.hauteurs['bot']}+{x}+{y}")
        try:
            self.attributes("-alpha", 0.97)
        except tk.TclError:
            pass

        # Disposition (en pixels réels). Les deux onglets partagent le haut de la fenêtre.
        haut = 116 * e
        self.p_etat = (18 * e, haut, w - 18 * e, haut + 130 * e)
        self.p_mouv = (18 * e, haut, w - 18 * e, haut + 210 * e)
        self.p_regl = (18 * e, self.p_mouv[3] + 14 * e, w - 18 * e, self.p_mouv[3] + 14 * e + 214 * e)
        self.p_fort = (18 * e, self.p_regl[3] + 14 * e, w - 18 * e, self.p_regl[3] + 14 * e + 136 * e)
        self.p_fen = (18 * e, self.p_fort[3] + 14 * e, w - 18 * e, h - 18 * e)

        # Un fond par onglet : même décor, panneaux de verre différents
        base = fond(w, h, e)
        self.fonds_np = {"bot": base.copy(), "regl": base}
        verre(self.fonds_np["bot"], *self.p_etat, 22 * e, e)
        for p in (self.p_mouv, self.p_regl, self.p_fort, self.p_fen):
            verre(self.fonds_np["regl"], *p, 22 * e, e)

        self.canvas = tk.Canvas(self, width=w, height=h, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.images = {}                                       # garde les PhotoImage en vie
        self.fonds = {}
        for nom in ("bot", "regl"):
            self.images[f"fond_{nom}"] = png(self.fonds_np[nom])
            self.fonds[nom] = self.canvas.create_image(0, 0, image=self.images[f"fond_{nom}"],
                                                       anchor="nw", tags=(nom,))
        self.interrupteurs, self.valeurs = {}, {}
        self._repetition = None

        self.groupe = None                                     # éléments communs aux deux onglets
        self.image_fond = self.fonds_np["bot"]
        self._barre(w)
        self._entete(w)
        self.groupe, self.image_fond = "bot", self.fonds_np["bot"]
        self._bloc_etat(w)
        self.groupe, self.image_fond = "regl", self.fonds_np["regl"]
        self._bloc_mouvements(w)
        self._bloc_reglages(w)
        self._bloc_fortnite(w)
        self._bloc_fenetre(w)
        self._maj_valeurs()
        self._montrer("bot")
        self.canvas.bind("<ButtonRelease-1>", self._relache)

        self.hwnd = None
        self.update_idletasks()
        self._sans_bordure()
        self.attributes("-topmost", bool(bot.reglages["PREMIER_PLAN"]))

        bot.demarrer()
        self._rafraichir()
        threading.Thread(target=self._surveiller_maj, daemon=True).start()

    # ----- fenêtre sans la barre Windows -----
    def _sans_bordure(self):
        """Enlève le titre et le cadre Windows, en gardant l'icône dans la barre des tâches
        et la réduction. Les coins sont arrondis sous Windows 11."""
        self.overrideredirect(True)                                    # plus de barre ni de cadre
        self.update_idletasks()
        self.hwnd = user32.GetParent(self.winfo_id()) or self.winfo_id()
        ex = _GetStyle(self.hwnd, -20)                                 # GWL_EXSTYLE
        _SetStyle(self.hwnd, -20, (ex & ~0x00000080) | 0x00040000)     # outil -> appli (barre des tâches)
        style = _GetStyle(self.hwnd, -16)                              # GWL_STYLE
        _SetStyle(self.hwnd, -16, style | 0x00020000 | 0x00080000)     # réduire, menu système
        try:
            coins = ctypes.c_int(2)                                    # DWMWCP_ROUND
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(self.hwnd), 33,
                                                       ctypes.byref(coins), ctypes.sizeof(coins))
        except Exception:
            pass
        # Réaffichage : Windows ne prend en compte le style « appli » qu'à ce moment-là
        self.withdraw()
        self.after(20, self.deiconify)

    def _deplacer(self, ev):
        # Fait à la main : confier le déplacement à Windows (WM_NCLBUTTONDOWN) plante Python,
        # car tkinter est rappelé pendant que l'appel est en cours.
        if self._prise is not None:
            dx, dy = self._prise
            self.geometry(f"+{ev.x_root - dx}+{ev.y_root - dy}")

    def _reduire(self):
        user32.ShowWindow(self.hwnd, 6)                                # SW_MINIMIZE

    def _montrer(self, onglet):
        """Affiche un onglet : la fenêtre prend sa hauteur, l'autre onglet est caché."""
        self.onglet = onglet
        for nom in ("bot", "regl"):
            self.canvas.itemconfigure(nom, state="normal" if nom == onglet else "hidden")
            actif = nom == onglet
            image, texte = self.onglets[nom]
            self.canvas.itemconfigure(image, image=self.images[f"onglet_{nom}{actif}"])
            self.canvas.itemconfigure(texte, fill=HEX_SOMBRE if actif else HEX_OR_CLAIR)
        self.geometry(f"{self.largeur}x{self.hauteurs[onglet]}")

    # ----- barre du haut façon macOS : rouge, jaune, vert, sans titre -----
    def _barre(self, w):
        e = self.e
        def clic(ev):
            # Glisser la barre du haut déplace la fenêtre, sauf si on clique sur un bouton
            dessous = self.canvas.find_overlapping(ev.x, ev.y, ev.x, ev.y)
            libre = ev.y <= BARRE * e and dessous and dessous[-1] in self.fonds.values()
            self._prise = (ev.x_root - self.winfo_x(), ev.y_root - self.winfo_y()) if libre else None
        self._prise = None
        self.canvas.bind("<Button-1>", clic)
        self.canvas.bind("<B1-Motion>", self._deplacer)

        r, cy, marge = 6.5 * e, 20 * e, 3 * e
        # Le vert ouvre / referme les réglages
        vert = lambda: self._montrer("bot" if self.onglet == "regl" else "regl")
        for i, (couleur, action) in enumerate(((ROUGE_MAC, bot.quitter), (JAUNE_MAC, self._reduire),
                                               (VERT_MAC, vert))):
            cx = 22 * e + i * 21 * e
            x0, y0 = cx - r - marge, cy - r - marge
            cote = 2 * (r + marge)
            self.images[f"feu{i}"] = self.morceau(x0, y0, x0 + cote, y0 + cote, lambda z, c=couleur: disque(
                z, cx - int(x0), cy - int(y0), r, c, ombre=False))
            self.cliquable(self.pose(x0, y0, f"feu{i}"), action)

        # Bouton « Mettre à jour », à droite : caché tant que GitHub n'a rien de plus récent
        lw, lh = 104 * e, 22 * e
        x0, y0 = w - 18 * e - lw, cy - lh / 2
        self.images["maj"] = self.morceau(x0 - marge, y0 - marge, x0 + lw + marge, y0 + lh + marge,
                                          lambda z: capsule(z, marge, marge, marge + lw, marge + lh, e, True))
        self.bouton_maj = (self.pose(x0 - marge, y0 - marge, "maj"),
                           self.texte(x0 + lw / 2, cy, "Mettre à jour", 10, HEX_SOMBRE, gras=True, ancre="center"))
        for element in self.bouton_maj:
            self.canvas.itemconfigure(element, state="hidden")
            self.cliquable(element, self._mettre_a_jour)
        self.maj_disponible = False
        self.maj_en_cours = False

    # ----- mise à jour -----
    def _surveiller_maj(self):
        """Regarde version.txt sur GitHub au lancement, puis toutes les 30 minutes."""
        while not self.maj_disponible:
            self.maj_disponible = mise_a_jour.disponible()      # affiché par _rafraichir
            time.sleep(1800)

    def _mettre_a_jour(self):
        if self.maj_en_cours:
            return
        self.maj_en_cours = True
        self.canvas.itemconfigure(self.bouton_maj[1], text="Installation…")
        resultat = []

        def travail():
            try:
                mise_a_jour.mettre_a_jour()
                resultat.append(None)
            except Exception as e:
                resultat.append(e)

        def suivre():
            if not resultat:
                self.after(200, suivre)
            elif resultat[0] is None:
                # Relance mini-afk sur la nouvelle version
                subprocess.Popen([sys.executable, os.path.abspath(__file__)], cwd=mise_a_jour.DOSSIER)
                bot.quitter()
            else:
                self.maj_en_cours = False
                self.canvas.itemconfigure(self.bouton_maj[1], text="Mettre à jour")
                messagebox.showerror("mini-afk", f"La mise à jour a échoué :\n\n{resultat[0]}", parent=self)

        threading.Thread(target=travail, daemon=True).start()
        suivre()

    # ----- outils -----
    def px(self, taille):
        """Taille de police en pixels, à l'échelle de l'écran."""
        return -int(round(taille * self.e))

    def _tags(self):
        return (self.groupe,) if self.groupe else ()

    def morceau(self, x0, y0, x1, y1, dessin):
        """Copie le fond sous la zone, dessine dessus, et renvoie une PhotoImage opaque."""
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        zone = self.image_fond[y0:y1, x0:x1].copy()
        dessin(zone)
        return png(zone)

    def pose(self, x, y, nom):
        return self.canvas.create_image(int(x), int(y), anchor="nw", image=self.images[nom], tags=self._tags())

    def texte(self, x, y, contenu, taille, couleur, gras=False, ancre="w"):
        return self.canvas.create_text(x, y, text=contenu, fill=couleur, anchor=ancre, tags=self._tags(),
                                       font=(POLICE, self.px(taille), "bold" if gras else "normal"))

    def _survol(self, element):
        self.canvas.tag_bind(element, "<Enter>", lambda ev: self.canvas.configure(cursor="hand2"))
        self.canvas.tag_bind(element, "<Leave>", lambda ev: self.canvas.configure(cursor=""))

    def cliquable(self, element, action):
        self.canvas.tag_bind(element, "<Button-1>", lambda ev: action())
        self._survol(element)

    # Rester appuyé : l'action se répète, de plus en plus vite
    def maintenable(self, element, action, fin):
        def debut(ev):
            self._fin_repetition()
            self._fin = fin
            action()
            self._repetition = self.after(400, lambda: repeter(0))

        def repeter(n):
            action()
            self._repetition = self.after(35 if n > 20 else 90, lambda: repeter(n + 1))

        self.canvas.tag_bind(element, "<Button-1>", debut)
        self._survol(element)

    def _relache(self, ev):
        self._prise = None
        self._fin_repetition()

    def _fin_repetition(self):
        if self._repetition is not None:
            self.after_cancel(self._repetition)
            self._repetition = None
            self._fin()

    # ----- en-tête : titre + onglets -----
    def _entete(self, w):
        e = self.e
        self.texte(24 * e, 64 * e, "mini-afk", 30, HEX_OR_CLAIR, gras=True)
        self.texte(26 * e, 94 * e, "F9 = marche / arrêt     F10 = quitter", 11, HEX_DISCRET)
        self.onglets = {}
        lh, marge, cy = 26 * e, 3 * e, 66 * e
        x1 = w - 18 * e
        for nom, titre, lw in (("regl", "Réglages", 84 * e), ("bot", "Bot", 56 * e)):
            x0 = x1 - lw
            zone = (x0 - marge, cy - lh / 2 - marge, x1 + marge, cy + lh / 2 + marge)
            for actif in (True, False):
                self.images[f"onglet_{nom}{actif}"] = self.morceau(*zone, lambda z, a=actif, l=lw: capsule(
                    z, marge, marge, marge + l, marge + lh, e, a))
            image = self.pose(zone[0], zone[1], f"onglet_{nom}False")
            texte = self.texte((x0 + x1) / 2, cy, titre, 11, HEX_OR_CLAIR, gras=True, ancre="center")
            self.onglets[nom] = (image, texte)
            for element in (image, texte):
                self.cliquable(element, lambda n=nom: self._montrer(n))
            x1 = x0 - 8 * e

    # ----- état + bouton marche/arrêt -----
    def _bloc_etat(self, w):
        e = self.e
        x0, y0, x1, y1 = self.p_etat
        self.t_etat = self.texte(x0 + 20 * e, y0 + 30 * e, "", 17, HEX_IVOIRE, gras=True)
        self.t_action = self.texte(x0 + 20 * e, y0 + 56 * e, "", 11, HEX_DISCRET)
        self.t_suite = self.texte(x1 - 20 * e, y0 + 31 * e, "", 11, HEX_DISCRET, ancre="e")
        bx0, by0, bx1, by1 = x0 + 20 * e, y1 - 54 * e, x1 - 20 * e, y1 - 14 * e
        marge = 4 * e
        zone = (bx0 - marge, by0 - marge, bx1 + marge, by1 + marge)
        for allume in (True, False):
            self.images[f"bouton{allume}"] = self.morceau(*zone, lambda z, a=allume: capsule(
                z, marge, marge, marge + (bx1 - bx0), marge + (by1 - by0), e, a))
        self.i_bouton = self.pose(zone[0], zone[1], "boutonTrue")
        self.t_bouton = self.texte((bx0 + bx1) / 2, (by0 + by1) / 2, "", 13, HEX_SOMBRE, gras=True, ancre="center")
        for element in (self.i_bouton, self.t_bouton):
            self.cliquable(element, bot.toggle)

    # ----- briques des réglages -----
    def interrupteur(self, cle, titre, detail, x0, x1, cy):
        e = self.e
        lw, lh, marge = 46 * e, 26 * e, 5 * e
        self.texte(x0 + 20 * e, cy - 8 * e, titre, 13, HEX_IVOIRE, gras=True)
        self.texte(x0 + 20 * e, cy + 10 * e, detail, 10, HEX_DISCRET)
        ix0, iy0 = x1 - 20 * e - lw, cy - lh / 2
        zone = (ix0 - marge, iy0 - marge, ix0 + lw + marge, iy0 + lh + marge)

        def dessin(z, allume):
            capsule(z, marge, marge, marge + lw, marge + lh, e, allume)
            r = lh / 2 - 3 * e
            disque(z, marge + (lw - lh / 2 if allume else lh / 2), marge + lh / 2, r,
                   IVOIRE if allume else (196, 188, 172))

        for allume in (True, False):
            self.images[f"{cle}{allume}"] = self.morceau(*zone, lambda z, a=allume: dessin(z, a))
        allume = bot.reglages[cle] == "xbox" if cle == "TYPE_MANETTE" else bool(bot.reglages[cle])
        element = self.pose(zone[0], zone[1], f"{cle}{allume}")
        self.interrupteurs[cle] = element
        self.cliquable(element, lambda: self._basculer(cle))

    def _basculer(self, cle):
        if cle == "TYPE_MANETTE":
            r = bot.changer(cle, "ps4" if bot.reglages[cle] == "xbox" else "xbox")
            self.canvas.itemconfigure(self.interrupteurs[cle], image=self.images[f"{cle}{r[cle] == 'xbox'}"])
            return
        r = bot.changer(cle, not bot.reglages[cle])
        if cle == "PREMIER_PLAN":
            self.attributes("-topmost", bool(r[cle]))
        self.canvas.itemconfigure(self.interrupteurs[cle], image=self.images[f"{cle}{bool(r[cle])}"])

    def valeur(self, cle, titre, x0, x1, cy, affichage):
        """Ligne « titre    −  valeur  + ». Rester appuyé sur − ou + fait défiler la valeur."""
        e = self.e
        r, marge = 13 * e, 4 * e
        cote = 2 * (r + marge)
        self.texte(x0 + 20 * e, cy, titre, 12, HEX_IVOIRE)
        cx_plus, cx_moins = x1 - 20 * e - r, x1 - 20 * e - r - 104 * e
        for signe, cx, sens in (("−", cx_moins, -1), ("+", cx_plus, 1)):
            nom = f"rond{cle}{signe}"
            self.images[nom] = self.morceau(cx - r - marge, cy - r - marge, cx - r - marge + cote,
                                            cy - r - marge + cote,
                                            lambda z: capsule(z, marge, marge, marge + 2 * r, marge + 2 * r, e, False))
            rond = self.pose(cx - r - marge, cy - r - marge, nom)
            symbole = self.texte(cx, cy - 1 * e, signe, 15, HEX_OR_CLAIR, gras=True, ancre="center")
            for element in (rond, symbole):
                self.maintenable(element, lambda s=sens: self._ajuster(cle, s),
                                 lambda: bot.changer(cle, bot.reglages[cle]))      # enregistre au relâchement
        self.valeurs[cle] = (self.texte((cx_plus + cx_moins) / 2, cy, "", 12, HEX_OR_CLAIR,
                                        gras=True, ancre="center"), affichage)

    def _ajuster(self, cle, sens):
        r = bot.reglages
        if cle == "ARRET_FORTNITE_MIN":
            # 5 min par 5 min jusqu'à 1 h, puis quart d'heure par quart d'heure
            pas = 5 if (r[cle] < 60 or (r[cle] == 60 and sens < 0)) else 15
        else:
            pas = PAS[cle]
        valeur = r[cle] + sens * pas
        # Garde « minimum ≤ maximum » en poussant l'autre valeur si besoin
        if cle == "PAUSE_MIN" and valeur > r["PAUSE_MAX"]:
            bot.changer("PAUSE_MAX", valeur, enregistrer=False)
        if cle == "PAUSE_MAX" and valeur < r["PAUSE_MIN"]:
            bot.changer("PAUSE_MIN", valeur, enregistrer=False)
        bot.changer(cle, valeur, enregistrer=False)
        self._maj_valeurs()

    def _maj_valeurs(self):
        for cle, (element, affichage) in self.valeurs.items():
            self.canvas.itemconfigure(element, text=affichage(bot.reglages[cle]))

    # ----- onglet Réglages -----
    def _bloc_mouvements(self, w):
        e = self.e
        x0, y0, x1, y1 = self.p_mouv
        self.texte(x0 + 20 * e, y0 + 24 * e, "MOUVEMENTS", 10, HEX_OR, gras=True)
        for i, (cle, titre, detail) in enumerate(INTERRUPTEURS):
            self.interrupteur(cle, titre, detail, x0, x1, y0 + 62 * e + i * 40 * e)

    def _bloc_reglages(self, w):
        e = self.e
        x0, y0, x1, y1 = self.p_regl
        self.texte(x0 + 20 * e, y0 + 24 * e, "RYTHME", 10, HEX_OR, gras=True)
        for i, (cle, titre, unite, pas) in enumerate(VALEURS):
            self.valeur(cle, titre, x0, x1, y0 + 64 * e + i * 42 * e, lambda v, u=unite: f"{v:g} {u}")

    def _bloc_fortnite(self, w):
        e = self.e
        x0, y0, x1, y1 = self.p_fort
        self.texte(x0 + 20 * e, y0 + 24 * e, "FORTNITE", 10, HEX_OR, gras=True)
        self.interrupteur("ARRET_FORTNITE", "Éteindre Fortnite", "ferme le jeu quand le bot a tourné ce temps",
                          x0, x1, y0 + 62 * e)
        self.valeur("ARRET_FORTNITE_MIN", "Au bout de", x0, x1, y0 + 108 * e, duree)

    def _bloc_fenetre(self, w):
        e = self.e
        x0, y0, x1, y1 = self.p_fen
        self.texte(x0 + 20 * e, y0 + 24 * e, "FENÊTRE ET MANETTE", 10, HEX_OR, gras=True)
        self.interrupteur("PREMIER_PLAN", "Toujours au premier plan", "la fenêtre reste au-dessus du jeu",
                          x0, x1, y0 + 62 * e)
        self.interrupteur("TYPE_MANETTE", "Manette Xbox", "sinon PS4 — pris en compte au prochain lancement",
                          x0, x1, y0 + 102 * e)

    # ----- mise à jour périodique -----
    def _rafraichir(self):
        if bot.running:
            self.canvas.itemconfigure(self.t_etat, text="●  En marche", fill=HEX_OR_CLAIR)
            self.canvas.itemconfigure(self.i_bouton, image=self.images["boutonFalse"])
            self.canvas.itemconfigure(self.t_bouton, text="ARRÊTER", fill=HEX_OR_CLAIR)
        else:
            self.canvas.itemconfigure(self.t_etat, text="●  Arrêté", fill=HEX_IVOIRE)
            self.canvas.itemconfigure(self.i_bouton, image=self.images["boutonTrue"])
            self.canvas.itemconfigure(self.t_bouton, text="DÉMARRER", fill=HEX_SOMBRE)
        if self.maj_disponible and self.canvas.itemcget(self.bouton_maj[0], "state") == "hidden":
            for element in self.bouton_maj:
                self.canvas.itemconfigure(element, state="normal")
        dernier = bot.derniere_action or "aucun pour l'instant"
        reste = bot.temps_restant()
        if reste is None:
            suite = f"manette {bot.TYPE_MANETTE}"
        elif reste >= 60:
            suite = f"Fortnite fermé dans {duree(reste / 60 + 0.5)}"
        else:
            suite = f"Fortnite fermé dans {int(reste)} s"
        self.canvas.itemconfigure(self.t_action, text=f"Dernier mouvement : {dernier}")
        self.canvas.itemconfigure(self.t_suite, text=suite)
        self.after(150, self._rafraichir)


if __name__ == "__main__":
    try:
        MiniInterface().mainloop()
    except Exception as e:      # sans console (pythonw), une erreur doit quand même se voir
        import traceback
        messagebox.showerror("mini-afk", "mini-afk s'est arrêté sur une erreur :\n\n"
                             + "".join(traceback.format_exception(e))[-1500:])
        raise
