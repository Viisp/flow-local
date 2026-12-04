# Flow Local

Dictée vocale pour Windows, 100 % locale et gratuite. Un appui sur un raccourci ouvre une pastille, tu parles, elle se referme quand tu t'arrêtes et le texte s'écrit là où se trouve ton curseur, dans n'importe quelle application.

La transcription tourne sur ton PC avec [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (modèle Whisper). Aucun compte, aucun envoi : le seul accès réseau est le téléchargement du modèle au premier lancement.

## Fonctions

- Raccourci global réglable (par défaut `Ctrl + Alt`) : un appui ouvre l'écoute, ou mode « maintenir »
- Fermeture automatique au silence
- Choix du micro et de la sortie audio, vumètre en direct
- Français + anglais : français avec des mots anglais, ou phrase entière en anglais
- Commandes vocales : « virgule », « point d'interrogation », « à la ligne », « ouvre les guillemets », « tiret », « trait d'union »...
- Vocabulaire (aide le modèle) et dictionnaire de corrections (remplacement exact après transcription)
- Réglages rapides : un clic sur l'icône près de l'horloge ouvre un petit panneau (micro, langue, mode, pause, sons, commandes vocales), un double-clic ouvre la fenêtre complète
- Historique local, icône dans la zone de notification, lancement au démarrage de Windows

## Installation

Python 3.11 ou plus récent, Windows 10/11.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\pythonw main.py
```

Le premier lancement télécharge le modèle « Précis » (environ 1,6 Go). Avec une carte NVIDIA, les paquets `nvidia-*` du fichier `requirements.txt` permettent d'utiliser le GPU. Sans carte NVIDIA, l'app bascule sur le processeur ; choisis alors le modèle « Léger » dans la page Modèle.

`lancer.vbs` démarre l'app sans fenêtre de console, pratique pour un raccourci sur le bureau.

## Données

Les réglages et l'historique sont dans `%APPDATA%\FlowLocal` (`config.json`, `history.json`), hors du dépôt.

## Structure

```
main.py                 point d'entrée
flowlocal/engine.py     enregistrement, transcription, insertion du texte
flowlocal/audio.py      micro, sortie, niveau (WASAPI)
flowlocal/hotkey.py     raccourci global
flowlocal/ui/           fenêtre, pastille, composants, thème
assets/                 logo et icône (build_icon.py les génère)
tests/                  captures d'écran et test de bout en bout
```

## Raccourcis

`tools\make_shortcuts.ps1` crée les raccourcis du bureau et du menu Démarrer avec l'identité de l'app, pour que le bouton épinglé et la fenêtre en cours ne forment qu'une seule icône dans la barre des tâches.



## Installateur (pour un ami, sans Python)

`pwsh -File packaging\build.ps1` fabrique `installer\FlowLocal-Setup-1.0.0.exe` (PyInstaller puis Inno Setup, version NVIDIA, environ 1,3 Go). Le modèle est téléchargé au premier lancement, avec une barre de progression. Les sons viennent de Mixkit (voir `assets/sounds/CREDITS.md`).


