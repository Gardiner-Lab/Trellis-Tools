/* Trellis lab notebook for Zotero: the parts that do not need Zotero, so they can be tested on their own
   (tests/test_zotero_plugin.mjs). Loaded first by bootstrap.js; in Node, required as a module. */
"use strict";

var TrellisLib = {
  ADDON_ID: "zotero",
  MAX_CITATIONS: 50,

  /** https://host[:port] from what was typed; http only for this computer. Throws Error with words. */
  normaliseSuite(text) {
    text = String(text || "").trim();
    if (!text) throw new Error("Type the address of your lab's Trellis Tools, as in your browser.");
    if (!text.includes("://")) text = "https://" + text;
    let url;
    try { url = new URL(text); } catch (e) { throw new Error("That is not a web address."); }
    if (!["https:", "http:"].includes(url.protocol) || !url.hostname || /[^A-Za-z0-9.\-:\[\]]/.test(url.hostname)) {
      throw new Error("That is not a web address.");
    }
    const local = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if (url.protocol === "http:" && !local) {
      throw new Error("Use the https address: the connection carries your notebook's key.");
    }
    return `${url.protocol}//${url.host}`;
  },

  /** A multipart/form-data body with the one field the notebook needs: `entry`, as JSON. */
  multipart(entry, boundary) {
    boundary = boundary || "----trellis" + Math.random().toString(16).slice(2) + Date.now().toString(16);
    const body = `--${boundary}\r\nContent-Disposition: form-data; name="entry"\r\n`
      + `Content-Type: application/json; charset=utf-8\r\n\r\n${JSON.stringify(entry)}\r\n--${boundary}--\r\n`;
    return { body, contentType: `multipart/form-data; boundary=${boundary}` };
  },

  /** The link for a reference: its DOI, else its URL (web links only). */
  linkFor(csl) {
    const doi = String((csl && csl.DOI) || "").trim().replace(/^https?:\/\/(dx\.)?doi\.org\//i, "");
    if (/^10\.\S+$/.test(doi)) return "https://doi.org/" + doi;
    const url = String((csl && csl.URL) || "").trim();
    return /^https?:\/\/\S+$/.test(url) ? url : "";
  },

  /** "Smith 2024", for a title: the first author's family name and the year. */
  shortName(csl) {
    const a = (csl && csl.author && csl.author[0]) || {};
    const who = a.family || a.literal || "";
    const parts = csl && csl.issued && csl.issued["date-parts"];
    const year = parts && parts[0] && parts[0][0];
    return [who, year].filter(Boolean).join(" ") || (csl && csl.title) || "a reference";
  },

  /**
   * The notebook entry for references, each {html, csl, note}: titled by what it holds, a
   * paper's title for one, "Smith 2024 and 2 more" for several.
   */
  buildEntry(refs, { target, summary } = {}) {
    if (!refs.length) throw new Error("Choose one or more references (not notes or attachments).");
    if (refs.length > this.MAX_CITATIONS) {
      throw new Error(`Send at most ${this.MAX_CITATIONS} references at once.`);
    }
    const title = refs.length === 1
      ? String(refs[0].csl.title || this.shortName(refs[0].csl)).slice(0, 200)
      : `References: ${this.shortName(refs[0].csl)} and ${refs.length - 1} more`;
    const entry = {
      title,
      citations: refs.map((r) => {
        const c = { html: r.html || "", csl: r.csl || {}, url: this.linkFor(r.csl) };
        if (r.note) c.note = r.note;
        return c;
      }),
      target: target || {},
    };
    if (summary) entry.summary = String(summary).slice(0, 2000);
    return entry;
  },

  /** What to call a target in the list: today's page first, then pages, with where they are. */
  targetLabels(targets) {
    const out = [{ label: `Today's page (${targets.today.date})`, target: {} }];
    for (const p of targets.pages || []) {
      out.push({ label: p.where ? `${p.title}  ·  ${p.where}` : p.title, target: { note: p.id } });
    }
    return out;
  },

  /** Words for a failed request: what to check, then what went wrong. */
  explain(status, data, suite) {
    if (status === 401 && data && data.reconnect === false && data.error) return data.error;   // turned off for the lab
    if (status === 401) return "Zotero is not connected to your notebook any more: connect again in Zotero's settings (Trellis notebook).";
    if (status === 403) return (data && data.error) || "Your notebook refused this.";
    if (status === 404) return (data && data.error) || `${suite} does not offer add-ons: is it Trellis Tools, and up to date?`;
    return (data && data.error) || `The notebook answered ${status}.`;
  },
};

if (typeof module !== "undefined") module.exports = TrellisLib;
