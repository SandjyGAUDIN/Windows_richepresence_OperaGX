// Prévient l'extension quand la lecture change (lecture, pause, saut, nouvelle vidéo).
for (const event of ["playing", "pause", "seeked", "loadedmetadata", "ratechange"]) {
  document.addEventListener(event, () => {
    try {
      chrome.runtime.sendMessage("media").catch(() => {});
    } catch {} // extension rechargée : cette page doit être actualisée
  }, true);
}
