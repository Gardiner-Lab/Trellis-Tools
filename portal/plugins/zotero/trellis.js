/* Trellis lab notebook for Zotero: connect Zotero to a person's notebook in Trellis Tools, and send
   references to it (right-click items: "Send to Trellis notebook…").

   Connecting pairs this computer with the person's account (the suite's portal/addons.py): Zotero
   shows a code, the person confirms it in their browser, signed in, and Zotero is given a key
   that can only add entries to their notebook. The key is kept in Zotero's password store,
   encrypted with the computer's key store when it has one, as Zotero keeps its own sync key.

   A reference goes as the person's Quick Copy style formats it (Zotero settings: Export), with its
   data as CSL-JSON, its DOI or URL, and, if asked, their notes on it. Nothing is sent but what the
   person chose; Zotero talks to no address but their suite.

   The notebook's Cite button searches the library from the page, as Word's Zotero button does: the
   page asks Zotero's own web server on this computer (127.0.0.1:23119, the one Zotero's browser
   connector uses) at /trellis/…. Those answer only the notebook Zotero is connected to, and only
   read: search, and format the papers chosen. The library never goes to the suite; what is cited does. */
"use strict";

var Trellis = {
  PREF: "extensions.trellis-zotero.",
  LOGIN_HOST: "chrome://trellis-zotero",
  DEFAULT_STYLE: "http://www.zotero.org/styles/apa",

  id: null,
  version: null,
  rootURI: null,
  menuID: null,
  paneID: null,
  pairing: null,          // {suite, code, connectURL, secret, status, error, expires, interval}
  listeners: new Set(),   // the settings pane, redrawn when the connection changes
  _prompts: null,         // tests answer the dialogs; otherwise Zotero's own

  get prompts() { return this._prompts || Services.prompt; },

  init({ id, version, rootURI }) {
    this.id = id;
    this.version = version;
    this.rootURI = rootURI;
  },

  async register() {
    this.paneID = await Zotero.PreferencePanes.register({
      pluginID: this.id, src: this.rootURI + "pane.xhtml", scripts: [this.rootURI + "pane.js"],
      label: "Trellis notebook", image: this.rootURI + "icon.svg",
    });
    if (Zotero.MenuManager) {
      this.menuID = Zotero.MenuManager.registerMenu({
        menuID: "trellis-zotero-items", pluginID: this.id, target: "main/library/item",
        // Zotero groups plugins' items itself, under a separator of its own: none here.
        menus: [
          { menuType: "menuitem", l10nID: "trellis-zotero-send", icon: this.rootURI + "icon.svg",
            onShowing: (ev, ctx) => ctx.setVisible(this.references(ctx.items).length > 0),
            onCommand: (ev, ctx) => this.send(ev.target.ownerGlobal, ctx.items, false) },
          { menuType: "menuitem", l10nID: "trellis-zotero-send-with-notes", icon: this.rootURI + "icon.svg",
            onShowing: (ev, ctx) => ctx.setVisible(this.references(ctx.items).some((i) => i.numNotes() > 0)),
            onCommand: (ev, ctx) => this.send(ev.target.ownerGlobal, ctx.items, true) },
        ],
      });
    }
    this.openEndpoints();
  },

  /* --- the Cite button: answering the notebook's page ------------------------------------- */

  ENDPOINTS: { "/trellis/hello": "hello", "/trellis/search": "search", "/trellis/cite": "cite" },

  openEndpoints() {
    if (!Zotero.Server || !Zotero.Server.Endpoints) return;
    for (const [path, name] of Object.entries(this.ENDPOINTS)) {
      const self = this;
      const Endpoint = function () {};
      Endpoint.prototype = {
        supportedMethods: ["GET"],
        // Zotero refuses web pages unless an endpoint lets them in; this one checks which page it is itself.
        allowRequestsFromUnsafeWebContent: true,
        init(req) { return self.answerPage(name, req); },
      };
      Zotero.Server.Endpoints[path] = Endpoint;
    }
  },

  closeEndpoints() {
    if (!Zotero.Server || !Zotero.Server.Endpoints) return;
    for (const path of Object.keys(this.ENDPOINTS)) delete Zotero.Server.Endpoints[path];
  },

  /** A page's request: [status, headers, JSON]. Only the connected notebook's page is answered. */
  async answerPage(name, req) {
    const origin = String((req.headers && req.headers.origin) || "");
    const [ok, why] = TrellisLib.pageAllowed(origin, this.pref("suite") || "");
    const reply = (status, body) => [status, {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
      Vary: "Origin",
      // The page may read the answer, so it can say what is wrong; only its own notebook gets anything else.
      ...(origin ? { "Access-Control-Allow-Origin": origin } : {}),
    }, JSON.stringify(body)];
    if (!ok) return reply(403, { error: why });
    try {
      if (name === "hello") return reply(200, { username: this.pref("username") || "", zotero: Zotero.version, plugin: this.version });
      if (name === "search") return reply(200, await this.search(req.searchParams.get("q") || ""));
      return reply(200, { refs: await this.cite(req.searchParams.get("keys") || "") });
    } catch (e) {
      Zotero.logError(e);
      return reply(400, { error: e.message || String(e) });
    }
  },

  /** The papers (not notes or attachments) matching what was typed, in every library: newest first. */
  async search(text) {
    text = String(text).trim().slice(0, 200);
    let ids = [];
    for (const lib of Zotero.Libraries.getAll()) {
      if (!["user", "group"].includes(lib.libraryType)) continue;
      const s = new Zotero.Search({ libraryID: lib.libraryID });
      if (text) s.addCondition("quicksearch-titleCreatorYear", "contains", text);
      for (const type of ["attachment", "note", "annotation"]) s.addCondition("itemType", "isNot", type);
      ids = ids.concat(await s.search());
    }
    const items = (await Zotero.Items.getAsync(ids)).filter((i) => i && i.isRegularItem() && !i.deleted);
    // Newest first; added in the same second, the one made later (the higher id) first.
    items.sort((a, b) => String(b.dateAdded).localeCompare(String(a.dateAdded)) || b.id - a.id);
    return {
      results: items.slice(0, TrellisLib.MAX_RESULTS).map((item) => TrellisLib.searchResult(
        Zotero.Utilities.Item.itemToCSLJSON(item), `${item.libraryID}-${item.key}`)),
      more: Math.max(0, items.length - TrellisLib.MAX_RESULTS),
    };
  },

  /** The papers chosen, each in the person's style, with its data, link and how the text cites it. */
  async cite(keys) {
    const wanted = TrellisLib.parseKeys(keys);
    const items = [];
    for (const k of wanted) {
      const item = await Zotero.Items.getByLibraryAndKeyAsync(k.libraryID, k.itemKey);
      if (!item || !item.isRegularItem()) throw new Error("That paper is no longer in your Zotero library.");
      items.push(item);
    }
    return this._refs(items, false).map((ref, n) => ({
      key: wanted[n].key, label: TrellisLib.citeLabel(ref.csl), html: ref.html, csl: ref.csl, url: TrellisLib.linkFor(ref.csl),
    }));
  },

  unregister() {
    this.closeEndpoints();
    if (this.menuID && Zotero.MenuManager) Zotero.MenuManager.unregisterMenu(this.menuID);
    if (this.pairing) this.pairing.status = "cancelled";
  },

  /** Each main window: the menu's words, and (on a Zotero without MenuManager) the menu items. */
  addToWindow(win) {
    win.MozXULElement.insertFTLIfNeeded("trellis-zotero.ftl");
    if (Zotero.MenuManager) return;
    const doc = win.document;
    const menu = doc.getElementById("zotero-itemmenu");
    if (!menu || doc.getElementById("trellis-zotero-send")) return;
    const make = (id, l10n, withNotes) => {
      const item = doc.createXULElement("menuitem");
      item.id = id;
      item.setAttribute("data-l10n-id", l10n);
      item.addEventListener("command", () => this.send(win, win.ZoteroPane.getSelectedItems(), withNotes));
      return item;
    };
    const sep = doc.createXULElement("menuseparator");
    sep.id = "trellis-zotero-separator";
    menu.append(sep, make("trellis-zotero-send", "trellis-zotero-send", false),
      make("trellis-zotero-send-notes", "trellis-zotero-send-with-notes", true));
  },

  removeFromWindow(win) {
    for (const id of ["trellis-zotero-separator", "trellis-zotero-send", "trellis-zotero-send-notes"]) {
      win.document.getElementById(id)?.remove();
    }
    win.document.querySelector('[href="trellis-zotero.ftl"]')?.remove();
  },

  /* --- the connection ------------------------------------------------------------------- */

  pref(name, value) {
    if (value === undefined) return Zotero.Prefs.get(this.PREF + name, true);
    if (value === null) return Zotero.Prefs.clear(this.PREF + name, true);
    return Zotero.Prefs.set(this.PREF + name, value, true);
  },

  status() {
    const suite = this.pref("suite");
    return {
      connected: Boolean(suite && this.pref("username")),
      suite: suite || this.pref("lastSuite") || "",
      username: this.pref("username") || "",
      device: this.pref("device") || this.computerName(),
      pairing: this.pairing && { suite: this.pairing.suite, code: this.pairing.code, connectURL: this.pairing.connectURL,
        status: this.pairing.status, error: this.pairing.error },
    };
  },

  changed() {
    for (const fn of this.listeners) {
      try { fn(this.status()); } catch (e) { this.listeners.delete(fn); }
    }
  },

  computerName() {
    try {
      return (Services.dns.myHostName || "").replace(/\.local$/i, "") || "this computer";
    } catch (e) {
      return "this computer";
    }
  },

  _login() {
    try { return Services.logins.findLogins(this.LOGIN_HOST, null, "Trellis Tools")[0] || null; } catch (e) { return null; }
  },

  async _saveToken(token) {
    let stored = token;
    try { stored = await Zotero.OSKeyStore.encrypt(token); } catch (e) { /* no key store here: the password store alone */ }
    const LoginInfo = Components.Constructor("@mozilla.org/login-manager/loginInfo;1", Ci.nsILoginInfo, "init");
    const info = new LoginInfo(this.LOGIN_HOST, null, "Trellis Tools", "token", stored, "", "");
    const old = this._login();
    if (old) Services.logins.modifyLogin(old, info);
    else await Services.logins.addLoginAsync(info);
  },

  async _token() {
    const login = this._login();
    if (!login) return null;
    try { return await Zotero.OSKeyStore.decrypt(login.password); } catch (e) { return null; }
  },

  async request(suite, method, path, { json, body, contentType, token } = {}) {
    const headers = { Accept: "application/json" };
    if (json !== undefined) {
      body = JSON.stringify(json);
      headers["Content-Type"] = "application/json";
    } else if (contentType) {
      headers["Content-Type"] = contentType;
    }
    if (token) headers.Authorization = "Bearer " + token;
    const untrusted = () => new Error(`Zotero does not trust ${suite}'s certificate. Install your lab's certificate on this `
      + `computer (${suite}/lab-suite-ca.crt), restart Zotero, and connect again.`);
    const unreachable = (why) => new Error(`Could not reach ${suite}: check the address, and that you are on the lab's network.`
      + (why ? ` (${why})` : ""));
    let xhr;
    try {
      xhr = await Zotero.HTTP.request(method, suite + path, {
        body, headers, successCodes: false, responseType: "json", timeout: 60000, errorDelayMax: 0,
      });
    } catch (e) {
      const text = String((e && (e.message || e.name)) || e);
      if (e instanceof Zotero.HTTP.SecurityException || /certificate|SEC_ERROR|SSL_ERROR/i.test(text)) throw untrusted();
      throw unreachable(text);
    }
    if (xhr.status === 0) {
      // No answer at all. Taking every status, Zotero hands that back rather than throwing:
      // its own check says whether the certificate was the reason.
      try {
        Zotero.HTTP.checkSecurity(xhr.channel);
      } catch (e) {
        throw untrusted();
      }
      throw unreachable("no answer");
    }
    return { status: xhr.status, data: xhr.response && typeof xhr.response === "object" ? xhr.response : {} };
  },

  /** Ask the suite for a code, and wait for the person to confirm it in their browser. */
  async connect(address) {
    const suite = TrellisLib.normaliseSuite(address);
    const device = this.computerName();
    const { status, data } = await this.request(suite, "POST", "/account/api/addons/pair/start",
      { json: { addon: TrellisLib.ADDON_ID, device } });     // the suite says "Zotero on <computer>" itself
    if (status !== 201) throw new Error(TrellisLib.explain(status, data, suite));
    this.pref("lastSuite", suite);
    const pairing = { suite, code: data.code, connectURL: suite + data.connect_url, secret: data.pairing,
      status: "waiting", error: null, expires: Date.now() + 1000 * (data.expires_in || 600),
      interval: 1000 * Math.max(1, data.interval || 3), device };
    if (this.pairing) this.pairing.status = "cancelled";
    this.pairing = pairing;
    this.changed();
    this._wait(pairing);
    return pairing;
  },

  async _wait(pairing) {
    const end = (status, error) => {
      pairing.status = status;
      pairing.error = error;
      delete pairing.secret;
      this.changed();
    };
    while (pairing.status === "waiting") {
      if (Date.now() > pairing.expires) return end("expired", "The code expired before it was confirmed. Connect again.");
      let answer;
      try {
        answer = await this.request(pairing.suite, "POST", "/account/api/addons/pair/poll", { json: { pairing: pairing.secret } });
      } catch (e) {
        return end("failed", e.message);
      }
      if (pairing.status !== "waiting") return;
      if (answer.status === 202) {
        await Zotero.Promise.delay(pairing.interval);
        continue;
      }
      if (answer.status === 200 && answer.data.token) {
        await this._saveToken(answer.data.token);
        this.pref("suite", pairing.suite);
        this.pref("username", answer.data.username || "");
        this.pref("device", pairing.device);
        return end("connected", null);
      }
      return end("failed", { 403: "It was refused in the browser.", 410: "The code expired. Connect again.",
        404: "The suite no longer knows this code. Connect again." }[answer.status] || `The suite answered ${answer.status}.`);
    }
  },

  cancel() {
    if (this.pairing) this.pairing.status = "cancelled";
    this.pairing = null;
    this.changed();
  },

  /** Forget the key here. (Disconnecting Zotero on the suite's Add-ons page stops it there too.) */
  disconnect() {
    const login = this._login();
    if (login) Services.logins.removeLogin(login);
    for (const name of ["suite", "username", "device"]) this.pref(name, null);
    this.pairing = null;
    this.changed();
  },

  async _connected() {
    const suite = this.pref("suite");
    const token = suite ? await this._token() : null;
    return suite && token ? { suite, token } : null;
  },

  /* --- sending ---------------------------------------------------------------------------- */

  /** The regular items among those chosen: papers, books... not notes or attachments. */
  references(items) {
    return (items || []).filter((i) => i && i.isRegularItem && i.isRegularItem());
  },

  /** The person's Quick Copy style (Zotero settings: Export), as a citeproc engine for HTML. */
  _citeproc() {
    let style = null;
    let locale = null;
    try {
      const setting = Zotero.QuickCopy.unserializeSetting(Zotero.Prefs.get("export.quickCopy.setting"));
      if (setting && setting.mode === "bibliography") {
        style = Zotero.Styles.get(setting.id);
        locale = setting.locale;
      }
    } catch (e) { /* the default below */ }
    style = style || Zotero.Styles.get(this.DEFAULT_STYLE);
    if (!style) return null;
    return style.getCiteProc(locale || Zotero.Prefs.get("export.quickCopy.locale") || Zotero.locale || "en-US", "html");
  },

  /** Each item formatted in the person's style: Map item id -> HTML of its bibliography entry. */
  _formatted(items) {
    const out = new Map();
    try {
      const cp = this._citeproc();
      if (!cp) return out;
      cp.setOutputFormat("html");
      cp.updateItems(items.map((i) => i.id));
      const bib = cp.makeBibliography();
      if (bib && bib[0] && bib[0].entry_ids) {
        bib[0].entry_ids.forEach((ids, n) => out.set(Number([].concat(ids)[0]), bib[1][n]));
        return out;
      }
      for (const item of items) {         // a style without a bibliography: each as a citation
        out.set(item.id, Zotero.Cite.makeFormattedBibliographyOrCitationList(cp, [item], "html", true));
      }
    } catch (e) {
      Zotero.logError(e);                 // the notebook makes a plain reference from the CSL-JSON
    }
    return out;
  },

  _refs(items, withNotes) {
    const formatted = this._formatted(items);
    return items.map((item) => {
      const csl = Zotero.Utilities.Item.itemToCSLJSON(item);
      csl.id = item.key;
      const ref = { html: formatted.get(item.id) || "", csl };
      if (withNotes) {
        const notes = Zotero.Items.get(item.getNotes()).map((n) => n.getNote()).filter(Boolean);
        if (notes.length) ref.note = notes.join("<hr>");
      }
      return ref;
    });
  },

  /** Right-click: send the chosen references to a page the person picks. */
  async send(win, items, withNotes) {
    const prompts = this.prompts;
    const title = "Send to Trellis notebook";
    try {
      const chosen = this.references(items);
      if (!chosen.length) throw new Error("Choose one or more references (not notes or attachments).");
      const conn = await this._connected();
      if (!conn) {
        prompts.alert(win, title, "Connect Zotero to your notebook first: Zotero settings, Trellis notebook.");
        Zotero.Utilities.Internal.openPreferences(this.paneID);
        return;
      }
      const targets = await this.request(conn.suite, "GET", "/notebook/api/addons/targets", { token: conn.token });
      if (targets.status !== 200) throw new Error(TrellisLib.explain(targets.status, targets.data, conn.suite));
      const places = TrellisLib.targetLabels(targets.data);
      const picked = {};
      const what = chosen.length === 1 ? "this reference" : `these ${chosen.length} references`;
      if (!prompts.select(win, title, `Where in your notebook should ${what} go?`, places.map((p) => p.label), picked)) return;
      const summary = { value: "" };
      if (!prompts.prompt(win, title, "A line about why they matter (optional):", summary, null, {})) return;

      const entry = TrellisLib.buildEntry(this._refs(chosen, withNotes),
        { target: places[picked.value].target, summary: summary.value.trim() });
      const { body, contentType } = TrellisLib.multipart(entry);
      const sent = await this.request(conn.suite, "POST", "/notebook/api/addons/entries", { body, contentType, token: conn.token });
      if (sent.status !== 201) throw new Error(TrellisLib.explain(sent.status, sent.data, conn.suite));
      const open = prompts.confirmEx(win, title,
        `Sent ${chosen.length === 1 ? "1 reference" : `${chosen.length} references`} to ${places[picked.value].label}.`,
        prompts.BUTTON_POS_0 * prompts.BUTTON_TITLE_IS_STRING + prompts.BUTTON_POS_1 * prompts.BUTTON_TITLE_IS_STRING,
        "Open it in the notebook", "Close", null, null, {});
      if (open === 0) Zotero.launchURL(`${conn.suite}/notebook/#note=${encodeURIComponent(sent.data.page)}`);
    } catch (e) {
      Zotero.logError(e);
      prompts.alert(win, title, e.message || String(e));
    }
  },
};
