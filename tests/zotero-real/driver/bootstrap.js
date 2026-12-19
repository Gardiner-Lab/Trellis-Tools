/* Drives the Trellis plugin inside a real Zotero (throwaway profile and data folder), then quits. */
var results = [], OUT, SUITE, launched = [], alerts = [];
const env = Cc["@mozilla.org/process/environment;1"].getService(Ci.nsIEnvironment);
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
function note(name, ok, detail) { results.push({ name, ok, detail: detail === undefined ? null : detail }); }
async function until(fn, ms = 20000, step = 200) {
  const end = Date.now() + ms;
  while (Date.now() < end) { try { const v = await fn(); if (v) return v; } catch (e) {} await delay(step); }
  return null;
}
async function snap(w, name) {
  try {
    const bmp = await w.browsingContext.currentWindowGlobal.drawSnapshot(null, 1, "white");
    const c = w.document.createElementNS("http://www.w3.org/1999/xhtml", "canvas");
    c.width = bmp.width; c.height = bmp.height;
    c.getContext("2d").drawImage(bmp, 0, 0);
    const blob = await new Promise((r) => c.toBlob(r, "image/png"));
    await IOUtils.write(PathUtils.join(OUT, name + ".png"), new Uint8Array(await blob.arrayBuffer()));
  } catch (e) { note("screenshot " + name, false, String(e)); }
}
async function http(method, path, json) {
  const xhr = await Zotero.HTTP.request(method, SUITE + path, { body: json ? JSON.stringify(json) : undefined,
    headers: json ? { "Content-Type": "application/json" } : {}, successCodes: false, responseType: "json", errorDelayMax: 0 });
  return { status: xhr.status, data: xhr.response };
}

function startup() {
  OUT = env.get("TRELLIS_TEST_OUT");
  SUITE = env.get("TRELLIS_TEST_SUITE");
  run().catch((e) => note("FATAL", false, String(e) + "\n" + (e && e.stack))).finally(finish);
}
async function finish() {
  await IOUtils.writeUTF8(PathUtils.join(OUT, "results.json"), JSON.stringify({ results, launched, alerts }, null, 2));
  await delay(500);
  Services.startup.quit(Ci.nsIAppStartup.eForceQuit);
}
function shutdown() {}
function install() {}
function uninstall() {}

async function run() {
  await Zotero.initializationPromise;
  await Zotero.uiReadyPromise;
  const win = await until(() => Zotero.getMainWindow() && Zotero.getMainWindow().ZoteroPane && Zotero.getMainWindow());
  await delay(2000);
  const T = Zotero.TrellisNotebook;
  note("plugin loaded", Boolean(T), T && { version: T.version, paneID: T.paneID, menuID: T.menuID, zotero: Zotero.version });
  if (!T) return;
  Zotero.launchURL = (u) => launched.push(u);      // never the real browser

  // Two references and a note, in the empty library.
  const art = new Zotero.Item("journalArticle");
  art.setField("title", "Leaf growth at night"); art.setField("publicationTitle", "Plant Journal");
  art.setField("date", "2024"); art.setField("volume", "118"); art.setField("pages", "100-110");
  art.setField("DOI", "10.1111/tpj.12345");
  art.setCreators([{ firstName: "Jane", lastName: "Smith", creatorType: "author" }, { firstName: "Ali", lastName: "Bakker", creatorType: "author" }]);
  await art.saveTx();
  const book = new Zotero.Item("book");
  book.setField("title", "Plants in the dark"); book.setField("publisher", "Utrecht University Press"); book.setField("date", "2019");
  book.setCreators([{ firstName: "Anna", lastName: "Jones", creatorType: "author" }]);
  await book.saveTx();
  const nt = new Zotero.Item("note");
  nt.setNote("<p>Uses <b>the same</b> LED lights as ours.</p>"); nt.parentID = art.id;
  await nt.saveTx();
  await delay(1000);
  await snap(win, "01-library");

  // The right-click menu, with references chosen, and with only a note.
  async function menuWith(ids) {
    await win.ZoteroPane.selectItems(ids);
    await delay(800);
    const menu = win.document.getElementById("zotero-itemmenu");
    const shown = new Promise((r) => menu.addEventListener("popupshown", r, { once: true }));
    await win.ZoteroPane.onItemsContextMenuOpen({ target: win.document.documentElement }, win.screenX + 400, win.screenY + 300);
    await Promise.race([shown, delay(3000)]);
    await delay(800);
    const ours = [...menu.querySelectorAll(".zotero-custom-menu-item, [id^=trellis-zotero]")].filter((m) => m.localName === "menuitem")
      .map((m) => ({ label: m.label || m.getAttribute("label"), l10n: m.getAttribute("data-l10n-id"), hidden: m.hidden || m.getAttribute("hidden") === "true",
        icon: getComputedStyle(m).getPropertyValue("--custom-menu-icon-light") || null }));
    menu.hidePopup();
    await delay(300);
    return ours;
  }
  const getComputedStyle = (el) => win.getComputedStyle(el);
  const both = await menuWith([art.id, book.id]);
  note("menu with references: both items, with words", both.length === 2 && both.every((m) => m.label && m.label.startsWith("Send to Trellis notebook") && !m.hidden), both);
  const noteOnly = await menuWith([nt.id]);
  note("menu with only a note: ours hidden", noteOnly.every((m) => m.hidden), noteOnly);
  const bookOnly = await menuWith([book.id]);
  note("menu with a book without notes: no 'with my notes'", bookOnly.length === 2 && !bookOnly[0].hidden && bookOnly[1].hidden, bookOnly);
  // Choose "Send to Trellis notebook…" from the real menu, not connected yet: it says to connect and opens the settings.
  T._prompts = { alert: (w, t, m) => alerts.push(m) };
  await win.ZoteroPane.selectItems([book.id]); await delay(500);
  const menu2 = win.document.getElementById("zotero-itemmenu");
  const shown2 = new Promise((r) => menu2.addEventListener("popupshown", r, { once: true }));
  await win.ZoteroPane.onItemsContextMenuOpen({ target: win.document.documentElement }, win.screenX + 400, win.screenY + 300);
  await Promise.race([shown2, delay(3000)]); await delay(500);
  const item = [...menu2.querySelectorAll("menuitem")].find((m) => (m.label || "").startsWith("Send to Trellis notebook…"));
  const state = { found: Boolean(item), open: menu2.state, hidden: item && item.hidden, disabled: item && item.disabled };
  if (item) { item.click(); }
  await delay(300);
  if (menu2.state === "open") menu2.hidePopup();
  const said = await until(() => alerts.find((a) => /Connect Zotero to your notebook first/.test(a)), 10000);
  const prefs = await until(() => Services.wm.getMostRecentWindow("zotero:pref"), 5000);
  note("the menu item, not connected: says to connect and opens the settings", Boolean(item && said && prefs), { state, said, prefsOpened: Boolean(prefs) });
  if (prefs) { prefs.close(); await delay(500); }
  T._prompts = null;

  // The settings pane.
  Zotero.Utilities.Internal.openPreferences(T.paneID);
  const pw = await until(() => { const w = Services.wm.getMostRecentWindow("zotero:pref"); return w && w.document.getElementById("trellis-zotero-pane") && w; });
  note("settings pane opens", Boolean(pw));
  if (!pw) return;
  const $ = (id) => pw.document.getElementById(id);
  await until(() => $("trellis-zotero-status").textContent);
  note("pane before connecting", $("trellis-zotero-status").textContent === "Not connected.", $("trellis-zotero-status").textContent);
  await snap(pw, "02-pane-not-connected");

  const press = (id) => $(id).doCommand ? $(id).doCommand() : $(id).dispatchEvent(new pw.Event("command"));
  const shown = (id) => !$(id).hidden && !$(id).closest("[hidden=true]");
  $("trellis-zotero-suite").value = "not a url ::";
  press("trellis-zotero-connect");
  const bad = await until(() => !$("trellis-zotero-error").hidden && $("trellis-zotero-error").textContent);
  note("a wrong address says so and keeps what was typed", bad === "That is not a web address." && $("trellis-zotero-suite").value === "not a url ::", { error: bad, field: $("trellis-zotero-suite").value });
  await snap(pw, "03-pane-wrong-address");

  $("trellis-zotero-suite").value = SUITE;
  press("trellis-zotero-connect");
  const untrusted = await until(() => !$("trellis-zotero-error").hidden && $("trellis-zotero-error").textContent !== bad && $("trellis-zotero-error").textContent, 30000);
  note("a lab certificate not installed: says what to do", /does not trust/.test(untrusted || ""), untrusted);
  await snap(pw, "04-pane-untrusted");

  // Install the lab's certificate in this throwaway profile, as installing it on the computer would.
  const certdb = Cc["@mozilla.org/security/x509certdb;1"].getService(Ci.nsIX509CertDB);
  certdb.addCertFromBase64(env.get("TRELLIS_TEST_CA"), "C,,");
  press("trellis-zotero-connect");
  const code = await until(() => shown("trellis-zotero-waiting") && $("trellis-zotero-code").textContent, 30000);
  note("connecting shows a code", /^[A-Z2-9]{4}-[A-Z2-9]{4}$/.test(code || ""), { code, url: $("trellis-zotero-url").textContent });
  await snap(pw, "05-pane-code");
  press("trellis-zotero-open");
  note("'Open the page to confirm it' opens the connect page", launched.at(-1) === `${SUITE}/account/addons/connect?code=${code}`, launched.at(-1));

  // The person confirms it, signed in (here, through Zotero's own HTTP, with this profile's cookies).
  const login = await http("POST", "/account/api/login", { username: "ana", password: "ana-password-1" });
  const asked = await http("GET", `/account/api/addons/pairings/${code}`);
  const ok = await http("POST", `/account/api/addons/pairings/${code}`, { connect: true });
  note("confirmed on the suite", login.status === 200 && ok.status === 200, { login: login.status, asked: asked.data, confirm: ok.status });
  const connected = await until(() => shown("trellis-zotero-connected") && $("trellis-zotero-status").textContent, 30000);
  note("the pane shows it connected by itself", /^Connected as ana to /.test(connected || ""), connected);
  await snap(pw, "06-pane-connected");
  const login2 = Services.logins.findLogins("chrome://trellis-zotero", null, "Trellis Tools");
  note("the key is in the password store, encrypted", login2.length === 1 && !login2[0].password.startsWith("trl_"), { stored: login2.length, prefix: login2[0] && login2[0].password.slice(0, 6) });

  // Formatting in the Quick Copy style, with real citeproc.
  const refs = T._refs([art, book], true);
  note("references formatted by Zotero", refs.every((r) => r.html), { style: Zotero.Prefs.get("export.quickCopy.setting"), refs: refs.map((r) => ({ html: r.html, note: r.note || null, key: r.csl.id, doi: r.csl.DOI || null })) });

  // A page to send to, then send: references and the note chosen (the note is left out).
  const me = await http("GET", "/notebook/api/me");
  const page = await http("POST", "/notebook/api/notes", { parent_id: me.data.notebook, title: "Night growth reading" });
  const pageID = page.data.note.id;
  let labels = null;
  T._prompts = {
    BUTTON_POS_0: Services.prompt.BUTTON_POS_0, BUTTON_POS_1: Services.prompt.BUTTON_POS_1, BUTTON_TITLE_IS_STRING: Services.prompt.BUTTON_TITLE_IS_STRING,
    alert: (w, t, m) => alerts.push(m),
    select: (w, t, text, list, picked) => { labels = { text, list }; picked.value = list.findIndex((l) => l.startsWith("Night growth reading")); return picked.value >= 0; },
    prompt: (w, t, text, value) => { value.value = "Background for the night-growth experiment"; return true; },
    confirmEx: (w, t, text) => { alerts.push("CONFIRM " + text); return 0; },
  };
  await T.send(win, [art, nt, book], true);
  note("send: where-to list", Boolean(labels), labels);
  note("send: told it was sent, and opens the page", alerts.some((a) => a.startsWith("CONFIRM Sent 2 references to Night growth reading")) && launched.at(-1) === `${SUITE}/notebook/#note=${pageID}`, { alerts: alerts.slice(), launched: launched.at(-1) });
  const stored = await http("GET", `/notebook/api/notes/${pageID}`);
  const section = stored.data.note.content.at(-1);
  note("the notebook holds the entry", section && section.source && section.source.id === "zotero", { title: section.title, source: section.source, html: section.blocks[0].html });

  T._prompts.select = (w, t, text, list, picked) => { picked.value = 0; return true; };
  await T.send(win, [book], false);
  note("a single reference to today's page", alerts.at(-1).startsWith("CONFIRM Sent 1 reference to Today's page"), alerts.at(-1));
  await T.send(win, [nt], false);
  note("only a note chosen: says to choose references", /Choose one or more references/.test(alerts.at(-1)), alerts.at(-1));

  // The Cite button's side: Zotero's web server, answering the connected notebook's page only.
  const port = Zotero.Prefs.get("httpServer.port");
  const ask = async (path, origin) => {
    // As a page would: through the real server, with an Origin (set on a raw socket: chrome code cannot fake it).
    const answer = await new Promise((resolve, reject) => {
      const sts = Cc["@mozilla.org/network/socket-transport-service;1"].getService(Ci.nsISocketTransportService);
      const t = sts.createTransport([], "127.0.0.1", port, null, null);
      const out = t.openOutputStream(Ci.nsITransport.OPEN_BLOCKING, 0, 0);
      const req = `GET ${path} HTTP/1.0\r\nHost: 127.0.0.1:${port}\r\nUser-Agent: Mozilla/5.0 test\r\n`
        + (origin ? `Origin: ${origin}\r\n` : "") + "\r\n";
      out.write(req, req.length);
      const input = t.openInputStream(0, 0, 0);
      const pump = Cc["@mozilla.org/network/input-stream-pump;1"].createInstance(Ci.nsIInputStreamPump);
      pump.init(input, 0, 0, true);
      let bytes = "";
      pump.asyncRead({
        onStartRequest() {},
        onDataAvailable(r, stream, off, count) {
          const bin = Cc["@mozilla.org/binaryinputstream;1"].createInstance(Ci.nsIBinaryInputStream);
          bin.setInputStream(stream); bytes += bin.readBytes(count);
        },
        onStopRequest() { out.close(); resolve(bytes); },
      });
      setTimeout(() => reject(new Error("no answer")), 10000);
    });
    const text = new TextDecoder().decode(Uint8Array.from(answer, (c) => c.charCodeAt(0)));
    const [head, body] = [text.slice(0, text.indexOf("\r\n\r\n")), text.slice(text.indexOf("\r\n\r\n") + 4)];
    let data = null; try { data = JSON.parse(body); } catch (e) {}
    return { status: Number(head.split(" ")[1]), cors: (/Access-Control-Allow-Origin: (.*)/i.exec(head) || [])[1] || null, data, body: data ? null : body.slice(0, 200) };
  };
  const hello = await ask("/trellis/hello", SUITE);
  note("Cite: Zotero answers the notebook's page", hello.status === 200 && hello.cors === SUITE && hello.data.username === "ana", hello);
  const found = await ask("/trellis/search?q=leaf", SUITE);
  note("Cite: search finds the paper, not the note", found.status === 200 && found.data.results.length === 1
    && found.data.results[0].label === "Smith & Bakker 2024" && found.data.results[0].key === `${art.libraryID}-${art.key}`, found.data);
  const all = await ask("/trellis/search?q=", SUITE);
  note("Cite: an empty search lists the papers, newest first", all.status === 200 && all.data.results.map((r) => r.title).join("|") === "Plants in the dark|Leaf growth at night", all.data);
  const cited = await ask(`/trellis/cite?keys=${art.libraryID}-${art.key}%20${book.libraryID}-${book.key}`, SUITE);
  note("Cite: the chosen papers come formatted, with their links", cited.status === 200 && cited.data.refs.length === 2
    && /Leaf growth at night/i.test(cited.data.refs[0].html) && cited.data.refs[0].url === "https://doi.org/10.1111/tpj.12345"
    && cited.data.refs[1].label === "Jones 2019", cited.data);
  const evil = await ask("/trellis/search?q=leaf", "https://evil.example");
  note("Cite: another site's page gets nothing from the library", evil.status === 403 && !JSON.stringify(evil.data).includes("Leaf"), evil);
  const bare = await ask("/trellis/search?q=leaf", null);
  note("Cite: a request without a page gets nothing", bare.status === 403, bare);
  const wrong = await ask("/trellis/cite?keys=nonsense", SUITE);
  note("Cite: a bad key is refused in words", wrong.status === 400 && /Not a Zotero item/.test(wrong.data.error), wrong);

  if (env.get("TRELLIS_TEST_BROWSER")) {
    // A browser uses the Cite button now (the test outside writes cite-done when it has finished).
    await IOUtils.writeUTF8(PathUtils.join(OUT, "cite-ready"), JSON.stringify({ port, page: pageID }));
    const done = await until(() => IOUtils.exists(PathUtils.join(OUT, "cite-done")), 300000, 1000);
    note("the browser test finished while Zotero waited", Boolean(done));
  }

  // Disconnect in the pane.
  pw.confirm = () => true;
  press("trellis-zotero-disconnect");
  const after = await until(() => $("trellis-zotero-status").textContent === "Not connected." && "ok");
  note("disconnect", after === "ok" && Services.logins.findLogins("chrome://trellis-zotero", null, "Trellis Tools").length === 0 && $("trellis-zotero-suite").value === SUITE,
    { status: $("trellis-zotero-status").textContent, field: $("trellis-zotero-suite").value });
  await snap(pw, "07-pane-disconnected");
  await T.send(win, [book], false);
  note("sending when disconnected asks to connect", /Connect Zotero to your notebook first/.test(alerts.at(-1)), alerts.at(-1));
  await snap(win, "08-library-end");
}
