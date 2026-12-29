"""Rich Presence Discord pour Opera GX (Windows, aucune dépendance)."""
import collections
import ctypes
import functools
import json
import math
import os
import re
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CONFIG_PATH = Path(__file__).with_name("config.json")
PAGES_PATH = Path(__file__).with_name("pages.json")
MANIFEST_PATH = Path(__file__).parent / "extension" / "manifest.json"
PORT = 47831  # le même que dans extension/background.js
EXTENSION_TIMEOUT = 90  # l'extension donne signe de vie toutes les 30 s
MAX_UPDATES, WINDOW = 5, 20  # limite de Discord : 5 mises à jour par 20 s
REFRESH = 60  # renvoi régulier, pour réapparaître si Discord redémarre
ICON_URL = "https://www.google.com/s2/favicons?domain={}&sz=128"
OPERA_ICON = "https://wsrv.nl/?url=cdn.simpleicons.org/operagx/white&w=512&h=512&bg=fa1e4e&output=png"
THUMBNAIL = "https://wsrv.nl/?url=i.ytimg.com/vi/{}/{}.jpg&w=512&h=512&fit=cover&output=jpg"
TITLE_SUFFIX = re.compile(r"\s[-–—]\sOpera$")  # le tiret dépend de la langue d'Opera
PLAYING, LISTENING, WATCHING = 0, 2, 3
PLAYER_PATH = re.compile(r"/(watch|play|player|videos?|live|direct|episode|lecture|learn|details?)\b")
VERBS = {PLAYING: "Joue à", LISTENING: "Écoute", WATCHING: "Regarde"}


# --- Lecture de la fenêtre Opera GX ---------------------------------------

user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32")
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EnumProc, wintypes.LPARAM]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]


def process_name(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
        return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(handle)


def opera_page_title():
    """Titre de l'onglet actif de la fenêtre Opera la plus en avant, ou None."""
    found = []

    def callback(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(1024)
            user32.GetWindowTextW(hwnd, buf, 1024)
            if TITLE_SUFFIX.search(buf.value) and process_name(hwnd) == "opera.exe":
                found.append(TITLE_SUFFIX.sub("", buf.value).strip())
                return False
        return True

    user32.EnumWindows(EnumProc(callback), 0)
    return found[0] if found else None


# --- Réception des onglets envoyés par l'extension -------------------------

def parse_media(raw):
    """Lecture en cours envoyée par l'extension, avec ses heures de début et de fin."""
    if not isinstance(raw, dict):
        return None
    media = {k: str(raw.get(k) or "").strip() for k in ("title", "artist", "art")}
    media["paused"] = bool(raw.get("paused"))
    position, duration, rate = (float(raw.get(k) or 0) for k in ("position", "duration", "rate"))
    media["start"] = media["end"] = None
    if all(map(math.isfinite, (position, duration, rate))) and duration > 0 and rate > 0:
        media["start"] = time.time() - position / rate
        media["end"] = media["start"] + duration / rate
    return media


class TabServer(ThreadingHTTPServer):
    allow_reuse_address = False  # empêche de lancer le script deux fois
    daemon_threads = True

    def __init__(self):
        self.tab = None
        self.seen = float("-inf")
        self.changed = threading.Event()
        super().__init__(("127.0.0.1", PORT), TabHandler)

    def current(self):
        """Dernier onglet reçu, ou None si l'extension n'est pas active."""
        return self.tab if time.monotonic() - self.seen < EXTENSION_TIMEOUT else None


class TabHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        # Un site web ne peut pas falsifier Origin : seules les extensions passent.
        if not self.headers.get("Origin", "").startswith("chrome-extension://"):
            return self.reply(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 20000:
                return self.reply(400)
            data = json.loads(self.rfile.read(size))
            tab = {k: str(data.get(k, "")) for k in ("host", "section", "title")}
            tab["open"] = bool(data.get("open"))
            tab["version"] = str(data.get("version") or "")
            tab["blocked"] = bool(data.get("blocked"))
            tab["path"] = str(data.get("path") or "")
            fields = data.get("fields")
            tab["fields"] = {str(k): " ".join(str(v or "").split()) for k, v in fields.items()
                             } if isinstance(fields, dict) else {}
            tab["video"] = str(data.get("video") or "")
            tab["media"] = parse_media(data.get("media"))
        except (ValueError, AttributeError, TypeError):
            return self.reply(400)
        self.server.tab = tab
        self.server.seen = time.monotonic()
        self.server.changed.set()
        self.reply(204)

    def reply(self, code):
        self.send_response(code)
        self.end_headers()

    def log_message(self, *args):
        pass


# --- Construction de l'activité -------------------------------------------

def match_host(host, section, sites):
    """Site dont le domaine correspond le plus précisément à l'adresse."""
    host = host.lower().removeprefix("www.")
    best, best_score = None, (0, 0)
    for site in sites:
        for entry in [site["domain"], *site.get("domains", [])]:
            domain, _, folder = entry.removeprefix("www.").partition("/")
            if folder and folder != section:
                continue
            pattern = re.escape(domain).replace(r"\.\*", r"(?:\.[a-z]{2,3}){1,2}")
            if not site.get("exact"):
                pattern = r"(?:.+\.)?" + pattern
            score = (len(domain), len(folder))
            if score > best_score and re.fullmatch(pattern, host):
                best, best_score = site, score
    return best


def clean_title(title, site):
    """Enlève le compteur "(3)" et le nom du site."""
    matched, page = match_site(title, [site])
    return page if matched else re.sub(r"^\(\d+\+?\)\s*", "", title).strip()


def match_site(title, sites):
    """Renvoie (site, titre de la page sans le nom du site), ou (None, "")."""
    title = re.sub(r"^\(\d+\+?\)\s*", "", title)  # "(3) Vidéo - YouTube"
    for site in sites:  # nom du site à la fin : "Vidéo - YouTube"
        pattern = r"(?:^|\s*[-–—|•·/:]+\s+)(?:" + site["match"] + r")$"
        if "end" in site:
            pattern += "|(?:" + site["end"] + ")$"
        m = re.search(pattern, title, re.I)
        if m:
            return site, title[:m.start()].strip()
    for site in sites:  # nom du site au début : "Discord | #général"
        if site.get("start") and re.match(
                r"(?:" + site["match"] + r")\s*[-–—|•·/:]+\s", title, re.I):
            return site, ""  # titre jamais affiché dans ce cas
    return None, ""


def load_pages():
    """Règles d'affichage par page : {nom du site: [[adresse, ligne 1, ligne 2], ...]}."""
    pages = {}
    for group in json.loads(PAGES_PATH.read_text(encoding="utf-8-sig")):
        for name in group["sites"]:
            pages.setdefault(name, []).extend(group["pages"])
    return pages


def describe_page(rules, tab, title):
    """Lignes 1 et 2 de la première règle qui correspond à l'adresse, puis True si
    elles montrent le contenu de la page. Une ligne incomplète vaut "".
    """
    path = tab["path"] or "/"
    if tab["host"] not in ("github.com", "gitlab.com"):  # là, /fr/... serait un pseudo
        path = re.sub(r"^/[a-z]{2}(?:[-_][A-Za-z]{2})?(?=/|$)", "", path) or "/"
    for pattern, *lines in rules:
        target = path if pattern.startswith("/") else tab["host"] + path
        m = re.match(pattern, target)
        if m:
            break
    else:
        return "", "", False

    def value(keys):  # "show|title" : la première information disponible
        return next(filter(None, map(lookup, keys.split("|"))), "")

    def lookup(key):
        if key.lstrip("=").isdigit():
            raw = urllib.parse.unquote(m[int(key.lstrip("="))] or "")
            if key.startswith("="):
                return raw
            text = re.sub(r"[-_+]+", " ", raw).strip()
            return "" if text.isdigit() else text[:1].upper() + text[1:]
        return title if key == "title" else tab["fields"].get(key, "")

    def fill(line):
        keys = re.findall(r"\{([=\w|]+)\}", line)
        if not all(value(k) for k in keys):
            return ""
        return shorten(re.sub(r"\{([=\w|]+)\}", lambda k: value(k[1]), line))

    details, state = (fill(line) for line in (lines + [""])[:2])
    return details, state, "{" in "".join(lines) and bool(details or state)


# Premiers dossiers de github.com qui ne sont pas des comptes.
GITHUB_PAGES = {"about", "apps", "collections", "customer-stories", "enterprise", "explore", "features",
                "issues", "login", "marketplace", "new", "notifications", "organizations", "orgs",
                "pulls", "resources", "search", "security", "sessions", "settings", "solutions",
                "sponsors", "stars", "topics", "trending", "users"}


@functools.lru_cache(maxsize=200)
def is_public_repo(repo, _period):
    """Un dépôt privé répond 404 à une requête sans compte."""
    request = urllib.request.Request(f"https://github.com/{repo}", method="HEAD")
    try:
        urllib.request.urlopen(request, timeout=3).close()
        return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise  # réponse incertaine : on ne la garde pas en mémoire


def public_repo(path):
    """"compte/dépôt" si la page est celle d'un dépôt public, sinon ""."""
    m = re.match(r"/([\w-]+)/([\w.-]+)", path)
    if not m or m[1].lower() in GITHUB_PAGES:
        return ""
    repo = f"{m[1]}/{m[2]}"
    try:  # revérifié toutes les 10 minutes, au cas où il devienne privé
        return repo if is_public_repo(repo, int(time.time() // 600)) else ""
    except OSError:
        return ""  # dans le doute, on cache le nom


def page_cover(site, tab):
    """Image qui illustre la page, ou ""."""
    media = tab["media"] or {}
    if tab["fields"].get("repo"):
        return f"https://github.com/{tab['fields']['repo'].split('/')[0]}.png?size=256"
    channel = re.fullmatch(r"/(\w+)", tab["path"])
    if site["name"] == "Twitch" and channel and media and not media["paused"]:
        return f"https://static-cdn.jtvnw.net/previews-ttv/live_user_{channel[1].lower()}-512x512.jpg"
    image = tab["fields"].get("image", "")
    if image.startswith("https://") and len(image) <= 256 and not image.lower().endswith(".svg"):
        return image
    return ""


def set_cover(activity, site, cover):
    """Met l'image en grand et le logo du site en petit."""
    assets = activity["assets"]
    icon = assets["small_image"] if assets.get("small_text") == site["name"] else assets["large_image"]
    activity["assets"] = {
        "large_image": cover,
        "large_text": "sur Opera GX",
        "small_image": icon,
        "small_text": site["name"],
    }


def shorten(text):
    return text if len(text) <= 100 else text[:99] + "…"


@functools.lru_cache(maxsize=200)
def youtube_cover(video):
    """Miniature carrée ; les vieilles vidéos n'existent pas en haute définition."""
    request = urllib.request.Request(f"https://i.ytimg.com/vi/{video}/hq720.jpg", method="HEAD")
    try:
        urllib.request.urlopen(request, timeout=2).close()
        size = "hq720"
    except OSError:
        size = "mqdefault"
    return THUMBNAIL.format(video, size)


def add_media(activity, site, tab):
    """Ajoute miniature, chaîne ou artiste, et barre de progression."""
    media = tab["media"] or {}
    cover = ""
    if site["name"] in ("YouTube", "YouTube Music"):
        if not re.fullmatch(r"[\w-]{11}", tab["video"]):
            return  # accueil, recherche... : pas de vidéo en cours
        cover = youtube_cover(tab["video"])
        if media.get("title") and media["title"] not in tab["title"] and site["name"] == "YouTube":
            media = {}  # infos de la vidéo précédente
    elif not media.get("title") and not (media.get("end") and media["end"] - media["start"] > 60
                                         and PLAYER_PATH.search(tab["path"])):
        return  # bande-annonce ou vidéo de fond
    if site["name"] != "YouTube" and len(media.get("title", "")) >= 2:
        activity["details"] = shorten(media["title"])
    if site["name"] != "YouTube" and media.get("art") and len(media["art"]) <= 256:
        cover = media["art"]
    if len(media.get("artist", "")) >= 2:
        activity["state"] = shorten(media["artist"])
    if cover:
        set_cover(activity, site, cover)
    if media.get("paused"):
        activity.pop("timestamps")
        activity["state"] = "⏸ En pause" + (" • " + activity["state"] if media["artist"] else "")
    elif media.get("end"):
        activity["timestamps"] = {"start": round(media["start"]), "end": round(media["end"])}


def same_activity(a, b):
    """Égalité, en tolérant 2 s d'écart sur la barre de progression."""
    if not isinstance(a, dict) or not isinstance(b, dict):
        return a is b
    ta, tb = a.get("timestamps", {}), b.get("timestamps", {})
    return ({**a, "timestamps": 0} == {**b, "timestamps": 0} and ta.keys() == tb.keys()
            and all(abs(ta[k] - tb[k]) <= 2 for k in ta))


def build_activity(site, page, unknown_host, config, start, tab=None):
    activity = {
        "name": "Opera GX",
        "type": WATCHING,
        "details": "Navigue sur le web",
        "timestamps": {"start": start},
        "assets": {"large_image": OPERA_ICON, "large_text": "Opera GX"},
    }
    if site:
        text = site["text"]
        kind = WATCHING
        if text.startswith("Écoute"):
            kind = LISTENING
        elif text.startswith("Joue"):
            kind = PLAYING
        if site.get("type") == "play":
            kind = PLAYING
        activity.update(name=site["name"], type=kind, state="sur Opera GX")
        activity["assets"] = {
            "large_image": site.get("icon") or ICON_URL.format(site["domain"].split("/")[0]),
            "small_image": OPERA_ICON,
            "small_text": "Opera GX",
        }
        if config["show_titles"] and site.get("show_title") and len(page) >= 2:
            activity["details"] = shorten(page)
        elif text == f"{VERBS[kind]} {site['name']}":
            del activity["details"]  # déjà écrit dans l'en-tête
        else:
            activity["details"] = text
        if tab and config["show_titles"]:
            if site["name"] == "GitHub":
                tab = {**tab, "fields": {**tab["fields"], "repo": public_repo(tab["path"])}}
            details, state, shown = describe_page(config["pages"].get(site["name"], []), tab, page)
            if details:
                activity["details"] = details
            if state:
                activity["state"] = state
            cover = page_cover(site, tab) if shown else ""
            if cover:
                set_cover(activity, site, cover)
            if site.get("media"):
                add_media(activity, site, tab)
    elif unknown_host and config.get("show_unknown_sites"):
        activity["details"] = "Sur " + unknown_host
    return activity


# --- Connexion à Discord (IPC local) --------------------------------------

class DiscordRefused(Exception):
    pass


class Discord:
    def __init__(self, client_id):
        self.pipe = None
        for i in range(10):
            try:
                self.pipe = open(rf"\\.\pipe\discord-ipc-{i}", "r+b", buffering=0)
                break
            except OSError:
                continue
        if self.pipe is None:
            raise ConnectionError("Discord n'est pas lancé")
        try:
            self.send(0, {"v": 1, "client_id": client_id})
            self.receive()
        except BaseException:
            self.close()
            raise

    def send(self, op, payload):
        data = json.dumps(payload).encode()
        self.pipe.write(struct.pack("<II", op, len(data)) + data)

    def read_exact(self, size):
        data = b""
        while len(data) < size:
            chunk = self.pipe.read(size - len(data))
            if not chunk:
                raise ConnectionError("Connexion fermée par Discord")
            data += chunk
        return data

    def receive(self):
        while True:
            op, size = struct.unpack("<II", self.read_exact(8))
            payload = json.loads(self.read_exact(size))
            if op == 3:  # ping
                self.send(4, payload)
            elif op == 2:  # fermeture
                if payload.get("code") == 4000:
                    raise DiscordRefused(payload.get("message"))
                raise ConnectionError(payload.get("message"))
            else:
                return payload

    def set_activity(self, activity):
        self.send(1, {
            "cmd": "SET_ACTIVITY",
            "args": {"pid": os.getpid(), "activity": activity},
            "nonce": str(uuid.uuid4()),
        })
        reply = self.receive()
        if reply.get("evt") == "ERROR":
            print("Discord a refusé l'activité :", reply["data"].get("message"))

    def close(self):
        try:
            self.pipe.close()
        except OSError:
            pass


# --- Boucle principale ----------------------------------------------------

def read_page(server, sites):
    """(site, titre de la page, domaine inconnu), ou None si rien à afficher."""
    window_title = opera_page_title()
    if window_title is None:  # Opera est fermé
        return None
    tab = server.current()
    if tab is None:  # sans extension : on devine d'après le titre de la fenêtre
        site, page = match_site(window_title, sites)
        return site, page, ""
    if not tab["open"]:
        return None
    site = match_host(tab["host"], tab["section"], sites)
    if site:
        return site, clean_title(tab["title"], site), ""
    return None, "", tab["host"].removeprefix("www.")


def main():
    if sys.stdout:
        sys.stdout.reconfigure(errors="replace")
    if not CONFIG_PATH.exists():
        sys.exit("config.json est absent : copie config.example.json et renomme la copie config.json.")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    config["pages"] = load_pages()
    version = json.loads(MANIFEST_PATH.read_text(encoding="utf-8-sig"))["version"]
    client_id = str(config["client_id"]).strip()
    if not client_id.isdigit():
        sys.exit("Mets l'Application ID de ton appli Discord dans config.json (voir README.md).")
    try:
        server = TabServer()
    except OSError:
        sys.exit("Le script tourne déjà (peut-être en arrière-plan). Ferme-le d'abord.")
    threading.Thread(target=server.serve_forever, daemon=True).start()

    discord = last_error = None
    last_sent = never = object()
    current, start = None, int(time.time())
    sent_times = collections.deque(maxlen=MAX_UPDATES)
    extension_ok, launched = None, time.monotonic()
    warned = ""
    print("Rich Presence Opera GX lancé. Ctrl+C pour arrêter.")
    try:
        while True:
            if server.changed.wait(1):
                time.sleep(0.4)  # laisse la page finir de changer : évite les affichages incomplets
            server.changed.clear()
            if extension_ok != (server.current() is not None):
                connected = server.current() is not None
                # Au démarrage, on laisse à l'extension le temps de se manifester.
                if connected or extension_ok or time.monotonic() - launched > 35:
                    extension_ok = connected
                    print("Extension connectée." if extension_ok else
                          "Extension absente : reconnaissance limitée au titre (voir README.md).")
            tab = server.current()
            warning = ""
            if tab and tab["version"] != version:
                warning = "/!\\ Extension pas à jour : clique sur recharger dans opera://extensions."
            elif tab and tab["blocked"]:
                warning = f"/!\\ L'extension n'a pas accès à {tab['host']} : autorise-la dans opera://extensions."
            if warning and warning != warned:
                print(warning)
            warned = warning or warned
            try:
                if discord is None:
                    discord = Discord(client_id)
                    last_sent = never
                    last_error = None
                    print("Connecté à Discord.")
                page = read_page(server, config["sites"])
                activity = None
                if page is None:
                    current = None
                else:
                    site, title, unknown = page
                    key = site["name"] if site else unknown or "web"
                    if key != current:  # le chrono repart à chaque changement de site
                        current, start = key, int(time.time())
                        print("->", site["name"] if site else f"site non reconnu {unknown}")
                    activity = build_activity(site, title, unknown, config, start, server.current())
                now = time.monotonic()
                full = len(sent_times) == MAX_UPDATES and now - sent_times[0] < WINDOW
                stale = not sent_times or now - sent_times[-1] > REFRESH
                if (not same_activity(activity, last_sent) or stale) and not full:
                    sent_times.append(now)
                    discord.set_activity(activity)
                    last_sent = activity
            except DiscordRefused as e:
                sys.exit(f"Application ID refusé par Discord : {e}")
            except OSError as e:
                if discord:
                    discord.close()
                discord = None
                if str(e) != last_error:  # une seule fois par problème
                    last_error = str(e)
                    print("Pas de connexion à Discord, nouvel essai...", e)
                time.sleep(4)
    except KeyboardInterrupt:
        print("Arrêt.")
    finally:
        if discord:
            discord.close()  # Discord efface l'activité à la déconnexion


if __name__ == "__main__":
    main()
