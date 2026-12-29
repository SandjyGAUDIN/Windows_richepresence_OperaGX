# Opera GX Rich Presence

Affiche sur ton profil Discord ce que tu fais dans Opera GX : vidéo en cours, jeu consulté, dépôt GitHub, module Hack The Box…

*Show what you are doing in Opera GX on your Discord profile: current video, game page, GitHub repository, Hack The Box module…*

**[Français](#français)** · **[English](#english)**

```
Regarde YouTube
┌───────────┐  Titre de la vidéo
│ miniature │  Nom de la chaîne
└───────────┘  1:24 ━━━━●────────── 12:30
```

---

## Français

### Fonctionnalités

- Plus de 200 sites reconnus, avec un texte adapté à la page ouverte
- Miniature, chaîne ou artiste, barre de progression et pause sur les sites de vidéo et de musique
- Image de la page en grand quand le site en fournit une (jeu, film, article…)
- Mails, messages, documents et recherches : seule l'activité est affichée, jamais le contenu
- Aucune bibliothèque Python à installer

### Prérequis

- Windows et l'application Discord pour ordinateur
- Opera GX
- [Python](https://www.python.org/downloads/) 3.9 ou plus récent, avec l'option **Add Python to PATH** cochée à l'installation

### Installation

**1. Créer l'application Discord**

1. Sur le [portail développeur de Discord](https://discord.com/developers/applications), clique sur **New Application** et nomme-la `Opera GX`.
2. Dans **General Information**, copie l'**Application ID**. Aucun token n'est nécessaire.
3. Télécharge ce projet, copie `config.example.json` et renomme la copie `config.json`.
4. Dans `config.json`, remplace `COLLE_TON_APPLICATION_ID_ICI` par ton Application ID, en gardant les guillemets.

**2. Installer l'extension**

1. Ouvre `opera://extensions` et active le **Mode développeur**.
2. Clique sur **Charger l'extension non empaquetée** et choisis le dossier `extension`.
3. Actualise les onglets déjà ouverts.

**3. Lancer le script**

Double-clique sur `lancer.bat`. Le message « Extension connectée. » doit apparaître en moins de 30 secondes.

Le partage d'activité doit être activé dans les paramètres de Discord.

### Lancement automatique

`lancer_en_fond.bat` lance le script sans fenêtre. Pour le démarrer avec Windows, fais `Win + R`, tape `shell:startup` et place dans ce dossier un **raccourci** vers `lancer_en_fond.bat`.

Pour l'arrêter, termine `pythonw.exe` dans le Gestionnaire des tâches.

### Réglages

Dans `config.json` (relance le script après une modification) :

| Option | Défaut | Effet |
|---|---|---|
| `show_titles` | `true` | `false` masque les titres, les images et les détails de la page |
| `show_unknown_sites` | `false` | `true` affiche le domaine des sites hors de la liste, **quels qu'ils soient** |

### Vie privée

- L'extension envoie l'adresse et le titre de l'onglet actif uniquement au script, sur ton PC (`127.0.0.1`). Le script transmet à Discord ce qui s'affiche sur ton profil.
- Elle ne lit le contenu des pages que sur les sites listés dans `extension/manifest.json`.
- Un site hors de la liste s'affiche « Navigue sur le web ».
- Le nom d'un dépôt GitHub n'est affiché que s'il est public. Le script le vérifie auprès de GitHub, sans ton compte.
- L'extension ne voit pas les fenêtres privées : le dernier onglet normal reste affiché. **Sans l'extension, la navigation privée n'est pas détectée.**

### Ajouter un site

Ajoute une ligne dans `sites`, dans `config.json` :

```json
{"name": "Exemple", "match": "Exemple", "domain": "exemple.fr", "text": "Visite Exemple"}
```

| Clé | Rôle |
|---|---|
| `name`, `text` | Nom et texte affichés. Un texte qui commence par « Écoute » ou « Joue » change le type d'activité |
| `domain` | Domaine du site, sous-domaines inclus |
| `match` | Nom du site dans le titre de l'onglet (expression régulière), utilisé sans l'extension |
| `domains` | Autres domaines, comme `["amazon.*"]` (facultatif) |
| `icon` | Adresse d'une image carrée (facultatif) |
| `show_title` | `true` affiche le titre de la page (facultatif) |
| `media` | `true` suit le lecteur vidéo ou audio. Ajoute aussi le domaine dans `host_permissions` et `matches` de `extension/manifest.json` (facultatif) |

### Personnaliser une page

Dans `pages.json`, chaque règle a la forme `["adresse", "ligne 1", "ligne 2"]`, et la première qui correspond est utilisée :

```json
["/machines/([^/]+)", "Machine : {1}", "S'entraîne au hacking"]
```

L'adresse est une expression régulière. `{1}` reprend le premier groupe entre parenthèses, `{=1}` le reprend sans mise en forme et `{title}` donne le titre de la page.

### Dépannage

| Message ou problème | Solution |
|---|---|
| « Extension absente » | Vérifie que l'extension est installée et activée dans `opera://extensions` |
| « Extension pas à jour » | Recharge l'extension (↻), puis actualise tes onglets |
| « Le script tourne déjà » | Ferme l'autre fenêtre, ou termine `pythonw.exe` |
| Rien sur le profil | Vérifie que Discord est lancé et que le partage d'activité est activé |
| Un site s'affiche mal | Ouvre une issue avec son adresse et une capture d'écran |

---

## English

### Features

- 200+ recognized sites, with text that matches the page you are on
- Thumbnail, channel or artist, progress bar and paused state on video and music sites
- Large page image when the site provides one (game, movie, article…)
- Emails, messages, documents and searches: only the activity is shown, never the content
- No Python packages to install

The text shown on Discord and the script messages are in French. You can translate the Discord text in `config.json` and `pages.json`; a few default strings are in `opera_presence.py`.

### Requirements

- Windows and the Discord desktop app
- Opera GX
- [Python](https://www.python.org/downloads/) 3.9 or later, installed with **Add Python to PATH** checked

### Installation

**1. Create the Discord application**

1. In the [Discord Developer Portal](https://discord.com/developers/applications), click **New Application** and name it `Opera GX`.
2. Under **General Information**, copy the **Application ID**. No token is needed.
3. Download this project, copy `config.example.json` and rename the copy to `config.json`.
4. In `config.json`, replace `COLLE_TON_APPLICATION_ID_ICI` with your Application ID, keeping the quotes.

**2. Install the extension**

1. Open `opera://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and select the `extension` folder.
3. Refresh any tabs that were already open.

**3. Start the script**

Double-click `lancer.bat`. « Extension connectée. » (extension connected) should appear within 30 seconds.

Activity sharing must be enabled in your Discord settings.

### Start automatically

`lancer_en_fond.bat` runs the script without a window. To start it with Windows, press `Win + R`, type `shell:startup` and put a **shortcut** to `lancer_en_fond.bat` in that folder.

To stop it, end `pythonw.exe` in Task Manager.

### Settings

In `config.json` (restart the script after any change):

| Option | Default | Effect |
|---|---|---|
| `show_titles` | `true` | `false` hides page titles, images and details |
| `show_unknown_sites` | `false` | `true` shows the domain of unlisted sites, **whatever they are** |

### Privacy

- The extension sends the active tab's address and title only to the script, on your PC (`127.0.0.1`). The script sends Discord what appears on your profile.
- It reads page content only on the sites listed in `extension/manifest.json`.
- Unlisted sites appear as « Navigue sur le web » (browsing the web).
- A GitHub repository name is shown only if the repository is public. The script checks this with GitHub, without using your account.
- The extension cannot see private windows: your last regular tab stays displayed. **Without the extension, private browsing is not detected.**

### Add a site

Add a line to `sites` in `config.json`:

```json
{"name": "Example", "match": "Example", "domain": "example.com", "text": "Visite Example"}
```

| Key | Purpose |
|---|---|
| `name`, `text` | Displayed name and text. Text starting with "Écoute" (listening) or "Joue" (playing) changes the activity type |
| `domain` | Site domain, including subdomains |
| `match` | Site name in the tab title (regular expression), used without the extension |
| `domains` | Other domains, such as `["amazon.*"]` (optional) |
| `icon` | URL of a square image (optional) |
| `show_title` | `true` shows the page title (optional) |
| `media` | `true` tracks the video or audio player. Also add the domain to `host_permissions` and `matches` in `extension/manifest.json` (optional) |

### Customize a page

In `pages.json`, each rule looks like `["address", "line 1", "line 2"]`, and the first match is used:

```json
["/machines/([^/]+)", "Machine : {1}", "S'entraîne au hacking"]
```

The address is a regular expression. `{1}` inserts the first capture group, `{=1}` inserts it without formatting, and `{title}` inserts the page title.

### Troubleshooting

| Message or problem | Solution |
|---|---|
| « Extension absente » (extension missing) | Check that the extension is installed and enabled in `opera://extensions` |
| « Extension pas à jour » (extension outdated) | Reload the extension (↻), then refresh your tabs |
| « Le script tourne déjà » (already running) | Close the other window, or end `pythonw.exe` |
| Nothing on your profile | Check that Discord is running and activity sharing is enabled |
| A site is displayed incorrectly | Open an issue with its address and a screenshot |

---

Projet non officiel, sans lien avec Opera ni Discord. · *Unofficial project, not affiliated with Opera or Discord.*
