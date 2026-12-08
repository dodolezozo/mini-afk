# mini-afk

![motivation](motivation.gif)

Un petit anti-AFK pour Fortnite : une manette virtuelle fait un petit mouvement de temps
en temps (quelques pas, un coup d'œil, parfois un saut ou une danse). Pas de tir.

## Utilisation

1. Installer [Python](https://www.python.org/downloads/) (cocher « Add to PATH ») et le pilote
   [ViGEmBus](https://github.com/nefarius/ViGEmBus/releases).
2. Installer les dépendances :

   ```
   pip install vgamepad keyboard numpy
   ```

3. Double-cliquer sur `lancer.bat`, puis **DÉMARRER** (ou **F9**). **F10** pour quitter.

L'onglet **Réglages** permet de choisir les mouvements, leur rythme, d'éteindre Fortnite
au bout d'un certain temps, de garder la fenêtre au premier plan et de passer en manette Xbox.

Quand une nouvelle version est publiée (numéro de `version.txt` plus grand sur GitHub),
un bouton **Mettre à jour** apparaît en haut à droite.
