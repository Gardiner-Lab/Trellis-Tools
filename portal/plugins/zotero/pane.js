/* Trellis lab notebook for Zotero: the settings pane (pane.xhtml). Runs in the settings window, in a
   scope of its own, before the pane's markup is in place: it starts when the pane is shown. */
/* global Zotero, document, window */
"use strict";

(function () {
  const T = Zotero.TrellisNotebook;
  let started = false;
  let typed = null;
  let lastError = null;
  const $ = (id) => document.getElementById(id);

  function draw(s) {
    if (!$("trellis-zotero-status")) return;
    const p = s.pairing;
    const waiting = Boolean(p && p.status === "waiting");
    $("trellis-zotero-status").textContent = s.connected
      ? `Connected as ${s.username} to ${s.suite}, from this computer (${s.device}).`
      : waiting ? `Connecting to ${p.suite}…` : "Not connected.";
    const error = lastError || (p && !waiting && p.error) || "";
    $("trellis-zotero-error").textContent = error;
    $("trellis-zotero-error").hidden = !error;
    $("trellis-zotero-form").hidden = s.connected || waiting;
    $("trellis-zotero-waiting").hidden = !waiting;
    $("trellis-zotero-connected").hidden = !s.connected;
    if (waiting) {
      $("trellis-zotero-code").textContent = p.code;
      $("trellis-zotero-url").textContent = `Or open ${p.connectURL}. This carries on by itself once you have confirmed it.`;
    }
    if (typed === null) $("trellis-zotero-suite").value = s.suite || "";
  }

  async function connect() {
    lastError = null;
    typed = $("trellis-zotero-suite").value;
    try {
      await T.connect(typed);
      typed = null;
    } catch (e) {
      lastError = e.message;
    }
    draw(T.status());
  }

  function start() {
    if (started || !$("trellis-zotero-pane")) return;
    started = true;
    $("trellis-zotero-suite").addEventListener("input", () => { typed = $("trellis-zotero-suite").value; });
    $("trellis-zotero-suite").addEventListener("keydown", (e) => { if (e.key === "Enter") connect(); });
    $("trellis-zotero-connect").addEventListener("command", connect);
    $("trellis-zotero-open").addEventListener("command", () => { if (T.pairing) Zotero.launchURL(T.pairing.connectURL); });
    $("trellis-zotero-cancel").addEventListener("command", () => { lastError = null; T.cancel(); });
    $("trellis-zotero-disconnect").addEventListener("command", () => {
      if (window.confirm("Disconnect Zotero from your notebook? You can connect again at any time. "
        + "To stop its key on Trellis Tools as well, disconnect it there too, under Add-ons.")) {
        lastError = null;
        T.disconnect();
      }
    });
    const listener = (s) => { if (s.connected) lastError = null; draw(s); };
    T.listeners.add(listener);
    window.addEventListener("unload", () => T.listeners.delete(listener));
    draw(T.status());
  }

  // The pane's top element gets 'load' once its markup is in place, and 'showing' each time it is shown.
  // Neither bubbles: listen as they go down.
  const ours = (e) => { if (e.target && e.target.id === "trellis-zotero-pane") start(); };
  window.addEventListener("load", ours, true);
  window.addEventListener("showing", ours, true);
  start();
})();
