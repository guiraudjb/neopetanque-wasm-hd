/*
 * Neo Pétanque HD — Gestion PWA (enregistrement Service Worker, bouton Installer,
 * détection iOS Safari et mise à jour transparente).
 */
(() => {
  'use strict';

  const btnInstall = document.getElementById('btn-install-pwa');
  const toastEl = document.getElementById('online-toast');

  const isStandalone =
    window.matchMedia('(display-mode: standalone)').matches ||
    window.matchMedia('(display-mode: fullscreen)').matches ||
    window.navigator.standalone === true;

  const ua = navigator.userAgent || '';
  const isIOS = /iPhone|iPad|iPod/i.test(ua) && !window.MSStream;

  let deferredPrompt = null;
  let toastTimer = null;

  function showPwaToast(msg, ms = 4200) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.remove('hidden');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.add('hidden'), ms);
  }

  // Sur Android / Chrome / Edge Desktop : intercepte l'invite native d'installation PWA
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredPrompt = e;
    if (btnInstall && !isStandalone) {
      btnInstall.classList.remove('hidden');
    }
  });

  window.addEventListener('appinstalled', () => {
    deferredPrompt = null;
    if (btnInstall) btnInstall.classList.add('hidden');
    showPwaToast('✓ Neo Pétanque HD installée sur ton appareil !', 3000);
  });

  // Sur iOS Safari hors mode installé : affiche aussi le bouton pour guider en 1 geste
  if (isIOS && !isStandalone && btnInstall) {
    btnInstall.classList.remove('hidden');
  }

  if (btnInstall) {
    btnInstall.addEventListener('click', async () => {
      if (deferredPrompt) {
        try {
          deferredPrompt.prompt();
          const choice = await deferredPrompt.userChoice;
          if (choice && choice.outcome === 'accepted') {
            btnInstall.classList.add('hidden');
          }
        } catch {}
        deferredPrompt = null;
      } else if (isIOS) {
        showPwaToast('📲 Sur iPhone/iPad : touche Partager (⬆) puis « Sur l’écran d’accueil ».', 6000);
      }
    });
  }

  // Enregistrement du Service Worker (hors ligne + chargement ultra-rapide)
  if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('./sw.js', { scope: './' }).then((reg) => {
        reg.addEventListener('updatefound', () => {
          const nw = reg.installing;
          if (!nw) return;
          nw.addEventListener('statechange', () => {
            if (nw.state === 'installed' && navigator.serviceWorker.controller) {
              showPwaToast('✨ Mise à jour disponible — recharge la page pour en profiter.', 5000);
            }
          });
        });
      }).catch(() => {});
    });
  }
})();
