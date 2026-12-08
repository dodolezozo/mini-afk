# mini-afk

Un petit anti-AFK pour Fortnite. Pas de détection d'image : une manette virtuelle fait
juste un petit mouvement de temps en temps (quelques pas, un coup d'œil avec la caméra),
parfois un saut ou une danse. Aucun tir, aucun bouton d'action.

## Installation

1. Installer [Python](https://www.python.org/downloads/) (cocher « Add to PATH »).
2. Installer le pilote [ViGEmBus](https://github.com/nefarius/ViGEmBus/releases) (manette virtuelle).
3. Installer les dépendances :

   ```
   pip install vgamepad keyboard numpy
   ```

## Utilisation

Double-cliquer sur `lancer.bat` : seule l'interface s'ouvre, sans invite de commande.

| Touche | Action |
| ------ | ------ |
| F9     | marche / arrêt |
| F10    | quitter |

- **Onglet Bot** : état et bouton DÉMARRER / ARRÊTER.
- **Onglet Réglages** :
  - mouvements à activer (marcher, regarder autour, danser, sauter) ;
  - rythme (pause entre deux mouvements, chances de danse et de saut) — rester appuyé
    sur − ou + fait défiler la valeur ;
  - éteindre Fortnite quand le bot a tourné un certain temps ;
  - fenêtre toujours au premier plan, manette PS4 ou Xbox (au prochain lancement).

Les réglages sont enregistrés dans `mini_config.json`.

Boutons en haut à gauche : rouge = quitter, jaune = réduire, vert = ouvrir / fermer les réglages.

Sans interface : `python mini_afk.py` (console).
