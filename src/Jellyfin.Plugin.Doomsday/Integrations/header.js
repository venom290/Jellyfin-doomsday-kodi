// Adds Doomsday buttons to the Jellyfin web app's header: the main "Doomsday" button and any
// franchise buttons an admin switched on. Injected into index.html through the File Transformation
// plugin; the server fills in IN_APP (whether Plugin Pages hosts the page) and BUTTONS.
(function () {
  'use strict';
  var IN_APP = __IN_APP__;
  // [{ pack: null | "starwars", label, accent: "#rrggbb", emblem }]
  var BUTTONS = __BUTTONS__;
  var ROUTE = '#/userpluginsettings.html?pageUrl=/Doomsday/embed';
  var PACK_KEY = 'doomsday_pack';
  // Read once by the app on its next start, so a franchise button opens that franchise.
  var OPEN_KEY = 'doomsday_open';
  var MASK =
    '<svg viewBox="0 0 64 64" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="' +
    'M32 2C17 2 8 13 7 28L6 47C10 55 20 61 32 62C44 61 54 55 58 47L57 28C56 13 47 2 32 2Z' +
    'M32 10C22 10 16 17 15.5 27L15.5 43C18 50 25 54.5 32 55.5C39 54.5 46 50 48.5 43L48.5 27C48 17 42 10 32 10Z"/>' +
    '<path fill="currentColor" fill-rule="evenodd" d="' +
    'M32 13.5C24.5 13.5 19.5 19 19.5 27L19.5 41.5C21.5 47.5 26.5 51 32 52C37.5 51 42.5 47.5 44.5 41.5L44.5 27C44.5 19 39.5 13.5 32 13.5Z' +
    'M21.5 25.5L29.5 27.5L29.5 30.5L22 29.5Z M42.5 25.5L34.5 27.5L34.5 30.5L42 29.5Z' +
    'M29 32L30.2 32L30.6 40L29.4 40Z M35 32L33.8 32L33.4 40L34.6 40Z M25 42H39V44H25Z M26.5 46H37.5V48H26.5Z"/></svg>';

  // Nothing to do without buttons, unless menu links (Plugin Pages) may need rescuing.
  if (!BUTTONS.length && !IN_APP) return;

  var css =
    '.doomsdayHeaderButtons{display:inline-flex;align-self:center;align-items:center;flex:none;gap:.4em;margin-right:.4em}' +
    '.doomsdayHeaderButton{--c:#5ce39a;display:inline-flex;align-items:center;flex:none;gap:.45em;padding:0 .8em 0 .55em;' +
    'height:2.2em;border-radius:999px;color:var(--c);text-decoration:none;font-weight:700;letter-spacing:.08em;' +
    'text-transform:uppercase;font-size:.85em;border:1px solid color-mix(in srgb,var(--c) 45%,transparent);' +
    'background:rgba(7,10,12,.55);transition:background .15s,border-color .15s}' +
    '.doomsdayHeaderButton:hover,.doomsdayHeaderButton:focus-visible,.doomsdayHeaderButton.active{' +
    'background:color-mix(in srgb,var(--c) 16%,transparent);border-color:var(--c)}' +
    '.doomsdayHeaderButton svg,.doomsdayHeaderButton i{width:1.45em;height:1.45em;flex:none;' +
    'filter:drop-shadow(0 0 4px color-mix(in srgb,var(--c) 60%,transparent))}' +
    '.doomsdayHeaderButton i{background:currentColor;-webkit-mask:var(--m) center/contain no-repeat;mask:var(--m) center/contain no-repeat}' +
    // Icon-only franchise buttons when there are several, or on narrower screens; the name stays as a tooltip.
    '.doomsdayHeaderButtons.compact .doomsdayHeaderButton[data-pack]{padding:0;width:2.2em;justify-content:center}' +
    '.doomsdayHeaderButtons.compact .doomsdayHeaderButton[data-pack] span{display:none}' +
    '@media (max-width:1100px){.doomsdayHeaderButton[data-pack]{padding:0;width:2.2em;justify-content:center}.doomsdayHeaderButton[data-pack] span{display:none}}' +
    '@media (max-width:600px){.doomsdayHeaderButton{padding:0 .45em}.doomsdayHeaderButton span{display:none}}';

  // More than two franchise buttons don't fit with their names next to Jellyfin's own icons.
  var COMPACT = BUTTONS.filter(function (b) { return b.pack; }).length > 2;

  function url(path) {
    return window.ApiClient ? window.ApiClient.getUrl(path) : '../' + path;
  }

  // Set when Jellyfin answered "Page not found" for Plugin Pages' route: Plugin Pages is installed
  // on the server, but this browser is running a cached copy of the web app from before it was.
  var NO_PAGES_KEY = 'doomsday_no_plugin_pages';

  function standalone(pack) {
    return url('Doomsday/') + (pack ? '?pack=' + encodeURIComponent(pack) : '');
  }

  function inApp() {
    if (!IN_APP) return false;
    try {
      return sessionStorage.getItem(NO_PAGES_KEY) !== '1';
    } catch (e) {
      return true;
    }
  }

  function href(b) {
    return inApp() ? ROUTE : standalone(b.pack);
  }

  // If Jellyfin shows its not-found page for a Doomsday link (ours or Plugin Pages' menu link),
  // open the standalone page instead, on the same franchise, and link there from now on.
  function rescue() {
    var m = location.hash.match(/[?&]pageUrl=\/Doomsday\/embed(?:\?pack=([a-z0-9-]+))?/);
    if (!m || !document.getElementById('fallbackPage')) return false;
    try {
      sessionStorage.setItem(NO_PAGES_KEY, '1');
    } catch (e) {
      /* the redirect still works */
    }
    location.replace(standalone(m[1] || stored(PACK_KEY)));
    return true;
  }

  function stored(key) {
    try {
      return localStorage.getItem(key);
    } catch (e) {
      return null;
    }
  }

  function open(b) {
    if (!b.pack) return;
    try {
      localStorage.setItem(PACK_KEY, b.pack);
      localStorage.setItem(OPEN_KEY, b.pack);
    } catch (e) {
      /* the app falls back to your first franchise */
    }
    // Already on the page: the app switches without a reload.
    window.dispatchEvent(new CustomEvent('doomsday:pack', { detail: b.pack }));
  }

  function make(b) {
    var a = document.createElement('a');
    a.className = 'doomsdayHeaderButton';
    a.title = b.label;
    a.style.setProperty('--c', b.accent);
    if (b.pack) {
      a.dataset.pack = b.pack;
      a.innerHTML = '<i aria-hidden="true"></i><span></span>';
      a.querySelector('i').style.setProperty('--m', 'url("' + url('Doomsday/emblems/' + encodeURIComponent(b.emblem) + '.svg') + '")');
    } else {
      a.innerHTML = MASK + '<span></span>';
    }
    a.querySelector('span').textContent = b.label;
    a.addEventListener('click', function () {
      open(b);
    });
    return a;
  }

  // Where the buttons go: before the user menu in the app bar (the default layout in 12.x), or at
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
    if (IN_APP && rescue()) return;
    if (!BUTTONS.length) return;
    var target = slot();
    if (!target) return;
    var group = document.querySelector('.doomsdayHeaderButtons');
    if (!group) {
      group = document.createElement('span');
      group.className = 'doomsdayHeaderButtons' + (COMPACT ? ' compact' : '');
      BUTTONS.forEach(function (b) {
        group.appendChild(make(b));
      });
    }
    if (group.parentElement !== target.parent) {
      target.parent.insertBefore(group, target.before);
    }
    var onPage = inApp() && location.hash.indexOf('pageUrl=/Doomsday/') !== -1;
    var current = stored(PACK_KEY);
    var packActive = false;
    Array.prototype.forEach.call(group.children, function (a, i) {
      var b = BUTTONS[i];
      a.href = href(b);
      var active = onPage && !!b.pack && b.pack === current;
      packActive = packActive || active;
      a.classList.toggle('active', active);
    });
    // The main button lights up when the page is open on a franchise without its own button.
    Array.prototype.forEach.call(group.children, function (a, i) {
      if (!BUTTONS[i].pack) a.classList.toggle('active', onPage && !packActive);
    });
  }

  var style = document.createElement('style');
  style.textContent = css;
  document.head.appendChild(style);

  // The web app renders the header after login and may rebuild it; keep the buttons there.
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
