// Envoie uniquement à 127.0.0.1 : le domaine, le chemin de l'adresse, le titre
// et, sur les sites de vidéo et de musique, ce qui est en cours de lecture.
const SERVER = "http://127.0.0.1:47831/tab";
let timer, followUps = [];

// Exécutée dans la page : lit le lecteur et les infos que le site donne au navigateur.
function readMedia() {
  const players = [...document.querySelectorAll("video, audio")].filter((p) => p.duration > 0);
  const player = players.find((p) => !p.paused) || players[0];
  const meta = navigator.mediaSession?.metadata;
  if (!player && !meta) return null;
  const ad = !!document.querySelector(".ad-showing"); // pub YouTube
  const art = [...(meta?.artwork || [])].map((a) => a.src).filter((s) => s.startsWith("https://"));
  return {
    title: meta?.title || "",
    artist: meta?.artist || "",
    art: art.at(-1) || "",
    paused: player ? player.paused : navigator.mediaSession.playbackState === "paused",
    position: player && !ad ? player.currentTime : 0,
    duration: player && !ad && Number.isFinite(player.duration) ? player.duration : 0,
    rate: player?.playbackRate || 1,
  };
}

// Exécutée dans la page : infos précises absentes de l'adresse et du titre.
function readFields() {
  const text = (selector) => document.querySelector(selector)?.textContent.trim() || "";
  if (location.hostname === "github.com") {
    // Le nom du dépôt n'est envoyé que si GitHub l'indique comme public.
    const meta = (name) => document.querySelector(`meta[name="octolytics-dimension-repository_${name}"]`)?.content;
    return meta("public") === "true" ? { repo: meta("nwo") || "" } : {};
  }
  if (location.hostname === "academy.hackthebox.com") {
    // On lit le texte visible plutôt que des classes CSS, qui changent souvent.
    const lines = document.body.innerText.split("\n").map((l) => l.trim()).filter(Boolean);
    const at = lines.findIndex((l) => /^section\s+\d+\s*\/\s*\d+/i.test(l)); // "Section 10 / 21"
    if (at < 0) {
      return { module: location.pathname.includes("/module/") ? text(".module-header-title") || text("h1") : "" };
    }
    const [, number, total] = /(\d+)\s*\/\s*(\d+)/.exec(lines[at]);
    const section = lines.slice(at + 1).find((l) => !/^(go to questions|[^\p{L}\d]+$)/iu.test(l)) || "";
    // Le nom du module est juste avant sa progression : "Introduction to Networking", "42.86%".
    let module = "";
    for (let k = 0; k < at && !module; k++) {
      const m = /^(.*?)\s*\d+(?:[.,]\d+)?\s*%$/.exec(lines[k]);
      if (m) module = m[1] || lines[k - 1] || "";
    }
    return { module, section, number: `${number}/${total}` };
  }
  const fields = {};
  // Image et titre de partage, ignorés s'ils datent de la page précédente.
  const og = (name) => document.querySelector(`meta[property="og:${name}"], meta[name="og:${name}"]`)?.content?.trim() || "";
  const absolute = (value) => { try { return new URL(value, location.href); } catch { return null; } };
  const sameUrl = og("url") && absolute(og("url"))?.pathname === location.pathname;
  const sameTitle = og("title") && document.title.includes(og("title").slice(0, 20));
  if (og("image") && (sameUrl || sameTitle)) fields.image = absolute(og("image"))?.href || "";
  // Netflix et Prime Video n'affichent le titre qu'avec les commandes du lecteur : on le retient.
  const title = document.querySelector('[data-uia="video-title"], .atvwebplayersdk-title-text');
  const parts = title?.children.length ? [...title.children] : title ? [title] : [];
  const show = parts.map((p) => p.textContent.trim()).filter(Boolean).join(" · ");
  if (show) globalThis.lastShow = { path: location.pathname, show };
  if (globalThis.lastShow?.path === location.pathname) fields.show = globalThis.lastShow.show;
  return fields;
}

async function run(tab, world, func) {
  try {
    const [res] = await chrome.scripting.executeScript({
      target: { tabId: tab.id }, world, func,
    });
    return res?.result || null;
  } catch {
    return null; // site sans autorisation : on se contente de l'adresse et du titre
  }
}

async function activeTab() {
  try {
    const win = await chrome.windows.getLastFocused({ windowTypes: ["normal"] });
    const [tab] = await chrome.tabs.query({ active: true, windowId: win.id });
    return tab && !tab.incognito ? tab : null;
  } catch {
    return null; // aucune fenêtre normale ouverte
  }
}

async function push() {
  const tab = await activeTab();
  const version = chrome.runtime.getManifest().version;
  let data = { open: false, version };
  if (tab) {
    data = { open: true, version, host: "", section: "", title: "" };
    try {
      const url = new URL(tab.url);
      if (url.protocol.startsWith("http")) {
        data.host = url.hostname;
        if (/(^|\.)youtube\.com$/.test(url.hostname)) {
          data.video = url.searchParams.get("v") ||
            (/^\/(shorts|live)\/([\w-]+)/.exec(url.pathname) || [])[2] || "";
        }
        data.path = url.pathname;
        data.media = await run(tab, "MAIN", readMedia);
        data.fields = await run(tab, "ISOLATED", readFields);
        data.blocked = data.fields === null &&
          ["github.com", "academy.hackthebox.com"].includes(url.hostname);
        data.section = url.pathname.split("/")[1] || "";
        // Pendant le chargement, le titre est l'adresse : on l'ignore.
        const title = tab.title || "";
        data.title = title.includes(url.hostname.replace(/^www\./, "") + "/") ? "" : title;
      }
    } catch {}
  }
  try {
    await fetch(SERVER, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  } catch {} // script non lancé
}

function schedule() {
  clearTimeout(timer);
  timer = setTimeout(push, 150);
  // Le contenu de la page arrive parfois après le titre : on relit un peu plus tard.
  followUps.forEach(clearTimeout);
  followUps = [2000, 5000].map((ms) => setTimeout(push, ms));
}

chrome.tabs.onActivated.addListener(schedule);
chrome.tabs.onUpdated.addListener((id, change, tab) => {
  if (tab.active && (change.url || change.title || change.status === "complete")) schedule();
});
chrome.tabs.onRemoved.addListener(schedule);
chrome.windows.onFocusChanged.addListener(schedule);
chrome.runtime.onMessage.addListener(schedule);
chrome.runtime.onStartup.addListener(schedule);
chrome.runtime.onInstalled.addListener(schedule);
chrome.alarms.onAlarm.addListener(push);
chrome.alarms.create("heartbeat", { periodInMinutes: 0.5 });
