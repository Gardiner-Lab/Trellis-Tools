/* Trellis lab notebook for Zotero: plugin entry points (Zotero 7 and later). The work is in trellis.js. */
/* global Services, Zotero, Trellis */
var Trellis;
var TrellisLib;

function install() {}

async function startup({ id, version, rootURI }) {
  Services.scriptloader.loadSubScript(rootURI + "lib.js");
  Services.scriptloader.loadSubScript(rootURI + "trellis.js");
  Trellis.init({ id, version, rootURI });
  Zotero.TrellisNotebook = Trellis;        // for the settings pane, which runs in its own scope
  await Trellis.register();
  for (const win of Zotero.getMainWindows()) Trellis.addToWindow(win);
}

function onMainWindowLoad({ window }) {
  if (Trellis) Trellis.addToWindow(window);
}

function onMainWindowUnload({ window }) {
  if (Trellis) Trellis.removeFromWindow(window);
}

function shutdown() {
  if (!Trellis) return;
  for (const win of Zotero.getMainWindows()) Trellis.removeFromWindow(win);
  Trellis.unregister();
  delete Zotero.TrellisNotebook;
  Trellis = undefined;
  TrellisLib = undefined;
}

function uninstall() {}
