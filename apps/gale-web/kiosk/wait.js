// SPDX-License-Identifier: GPL-3.0-or-later
//
// The kiosk's wait page (wait.html). It polls the core's web port, 127.0.0.1:4101 (the one port
// install_gale_kiosk.sh accepts, as gale-web's own CSP does), once a second and opens gale-web
// there the moment the port answers. A 404 or 503 there is shown as served: a no-cors fetch
// cannot read the status. It shows why the core is not
// answering when gale-kiosk-state.service (gale-kiosk-vt state) gives a reason: it rewrites
// /run/gale-kiosk/state.js every 2 s, setting window.GALE_KIOSK_STATE = {reason}, and
// this page loads it again every 2 s. The reason is one of gale-kiosk-vt's fixed sentences;
// it is shown as text, never as markup.
//
// The page's address may carry #state=file:///PATH/state.js (tests): another state file.
(function () {
  'use strict';
  var CORE = 'http://127.0.0.1:4101/';
  var STATE = 'file:///run/gale-kiosk/state.js';
  var m = /^#state=(file:\/\/\/[A-Za-z0-9._\/-]+\/state\.js)$/.exec(location.hash);
  if (m) STATE = m[1];
  var shown = null;
  var started = Date.now();
  var leaving = false;

  function show(reason) {
    var el = document.getElementById('reason');
    if (reason === shown) return;
    shown = reason;
    el.textContent = reason || '';
    el.hidden = !reason;
    console.log('gale-kiosk wait: ' + (reason || 'no reason given'));
  }

  function loadState() {
    var s = document.createElement('script');
    s.src = STATE + '?' + Date.now();
    s.onload = function () {
      var st = window.GALE_KIOSK_STATE || {};
      show(typeof st.reason === 'string' && st.reason.length <= 200 ? st.reason : '');
      s.remove();
    };
    s.onerror = function () { show(''); s.remove(); };
    document.head.appendChild(s);
  }

  function poll() {
    if (leaving) return;
    fetch(CORE, { mode: 'no-cors', cache: 'no-store' }).then(function () {
      leaving = true;
      console.log('gale-kiosk wait: the core answers; opening ' + CORE);
      location.replace(CORE);
    }, function () {
      var s = Math.round((Date.now() - started) / 1000);
      document.getElementById('since').textContent = 'Waiting ' + s + ' s.';
      setTimeout(poll, 1000);
    });
  }

  loadState();
  setInterval(loadState, 2000);
  poll();
})();
