// Adds a "Doomsday" button to the Jellyfin web app's header. Injected into index.html through the
// File Transformation plugin; the server fills in IN_APP (whether Plugin Pages hosts the page).
(function () {
  'use strict';
  var IN_APP = __IN_APP__;
  var ROUTE = '#/userpluginsettings.html?pageUrl=/Doomsday/embed';
  var MASK =
    '<svg viewBox="0 0 64 64" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="' +
    'M32 2C17 2 8 13 7 28L6 47C10 55 20 61 32 62C44 61 54 55 58 47L57 28C56 13 47 2 32 2Z' +
    'M32 10C22 10 16 17 15.5 27L15.5 43C18 50 25 54.5 32 55.5C39 54.5 46 50 48.5 43L48.5 27C48 17 42 10 32 10Z"/>' +
    '<path fill="currentColor" fill-rule="evenodd" d="' +
    'M32 13.5C24.5 13.5 19.5 19 19.5 27L19.5 41.5C21.5 47.5 26.5 51 32 52C37.5 51 42.5 47.5 44.5 41.5L44.5 27C44.5 19 39.5 13.5 32 13.5Z' +
    'M21.5 25.5L29.5 27.5L29.5 30.5L22 29.5Z M42.5 25.5L34.5 27.5L34.5 30.5L42 29.5Z' +
    'M29 32L30.2 32L30.6 40L29.4 40Z M35 32L33.8 32L33.4 40L34.6 40Z M25 42H39V44H25Z M26.5 46H37.5V48H26.5Z"/></svg>';

  var css =
    '.doomsdayHeaderButton{display:inline-flex;align-self:center;align-items:center;flex:none;gap:.45em;padding:0 .8em 0 .55em;margin-right:.4em;' +
    'height:2.2em;border-radius:999px;color:#5ce39a;text-decoration:none;font-weight:700;letter-spacing:.08em;' +
    'text-transform:uppercase;font-size:.85em;border:1px solid rgba(92,227,154,.45);background:rgba(7,19,13,.55);' +
    'transition:background .15s,border-color .15s}' +
    '.doomsdayHeaderButton:hover,.doomsdayHeaderButton:focus-visible,.doomsdayHeaderButton.active{background:rgba(92,227,154,.16);border-color:#5ce39a}' +
    '.doomsdayHeaderButton svg{width:1.45em;height:1.45em;filter:drop-shadow(0 0 4px rgba(92,227,154,.6))}' +
    '@media (max-width:600px){.doomsdayHeaderButton{padding:0 .45em}.doomsdayHeaderButton span{display:none}}';

  function href() {
    if (IN_APP) return ROUTE;
    return window.ApiClient ? window.ApiClient.getUrl('Doomsday/') : '../Doomsday/';
  }

  // Where the button goes: before the user menu in the app bar (the default layout in 12.x), or at
  // the start of the classic header's right side (legacy layout).
  function slot() {
    var user = document.querySelector('.MuiAppBar-root [aria-controls="app-user-menu"]');
    if (user && user.parentElement && user.parentElement.parentElement) {
      return { parent: user.parentElement.parentElement, before: user.parentElement };
    }
    var right = document.querySelector('.skinHeader .headerRight');
    return right && right.offsetParent !== null ? { parent: right, before: right.firstChild } : null;
  }

  function ensure() {
    var target = slot();
    if (!target) return;
    var btn = document.querySelector('.doomsdayHeaderButton');
    if (!btn) {
      btn = document.createElement('a');
      btn.className = 'doomsdayHeaderButton';
      btn.title = 'Doomsday';
      btn.innerHTML = MASK + '<span>Doomsday</span>';
    }
    if (btn.parentElement !== target.parent) {
      target.parent.insertBefore(btn, target.before);
    }
    btn.href = href();
    btn.classList.toggle('active', IN_APP && location.hash.indexOf('pageUrl=/Doomsday/') !== -1);
  }

  var style = document.createElement('style');
  style.textContent = css;
  document.head.appendChild(style);

  // The web app renders the header after login and may rebuild it; keep the button there.
  var queued = false;
  new MutationObserver(function () {
    if (queued) return;
    queued = true;
    // setTimeout, not requestAnimationFrame: rAF doesn't run in background tabs.
    setTimeout(function () {
      queued = false;
      ensure();
    }, 50);
  }).observe(document.body, { childList: true, subtree: true });
  window.addEventListener('hashchange', ensure);
  ensure();
})();
