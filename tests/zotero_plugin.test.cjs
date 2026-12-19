// The Zotero plugin's parts that need no Zotero (portal/plugins/zotero/lib.js): node tests/zotero_plugin.test.cjs
"use strict";
const assert = require("node:assert/strict");
const test = require("node:test");
const L = require("../portal/plugins/zotero/lib.js");

test("addresses", () => {
  assert.equal(L.normaliseSuite("trellis.lab.example"), "https://trellis.lab.example");
  assert.equal(L.normaliseSuite(" https://trellis.lab.example:8443/notebook/ "), "https://trellis.lab.example:8443");
  assert.equal(L.normaliseSuite("http://localhost:8080"), "http://localhost:8080");
  for (const bad of ["", "http://trellis.lab.example", "ftp://x", "https://", "not a url ::", "https://a b.example"]) {
    assert.throws(() => L.normaliseSuite(bad), Error, bad);
  }
});

test("links: a DOI first, else a web URL", () => {
  assert.equal(L.linkFor({ DOI: "10.1/leaf", URL: "https://x.org" }), "https://doi.org/10.1/leaf");
  assert.equal(L.linkFor({ DOI: "https://doi.org/10.1/leaf" }), "https://doi.org/10.1/leaf");
  assert.equal(L.linkFor({ URL: "https://example.org/dark" }), "https://example.org/dark");
  assert.equal(L.linkFor({ URL: "javascript:alert(1)" }), "");
  assert.equal(L.linkFor({}), "");
});

const smith = { title: "Leaf growth at night", DOI: "10.1/leaf", author: [{ family: "Smith", given: "J." }], issued: { "date-parts": [[2024]] } };
const jones = { title: "Plants in the dark", author: [{ literal: "The Night Lab" }], issued: { "date-parts": [[2019, 5]] } };

test("one reference is titled by its title; several by the first and how many more", () => {
  const one = L.buildEntry([{ html: "<i>x</i>", csl: smith, note: "<p>n</p>" }], { target: { note: "p1" }, summary: "Why" });
  assert.deepEqual(one, { title: "Leaf growth at night", target: { note: "p1" }, summary: "Why",
    citations: [{ html: "<i>x</i>", csl: smith, url: "https://doi.org/10.1/leaf", note: "<p>n</p>" }] });
  const two = L.buildEntry([{ csl: smith }, { csl: jones }]);
  assert.equal(two.title, "References: Smith 2024 and 1 more");
  assert.deepEqual(two.target, {});
  assert.equal("summary" in two, false);
  assert.equal("note" in two.citations[1], false);
  assert.throws(() => L.buildEntry([]), /Choose one or more/);
  assert.throws(() => L.buildEntry(Array(51).fill({ csl: smith })), /at most 50/);
});

test("the entry goes as one multipart field the notebook reads", () => {
  const { body, contentType } = L.multipart({ title: "é" }, "B");
  assert.equal(contentType, "multipart/form-data; boundary=B");
  assert.equal(body, '--B\r\nContent-Disposition: form-data; name="entry"\r\nContent-Type: application/json; charset=utf-8\r\n\r\n{"title":"é"}\r\n--B--\r\n');
});

test("targets: today first, then pages with where they are", () => {
  const labels = L.targetLabels({ today: { date: "2026-12-19" }, pages: [{ id: "p1", title: "Growth", where: "Projects" }, { id: "p2", title: "Notes", where: "" }] });
  assert.deepEqual(labels, [{ label: "Today's page (2026-12-19)", target: {} },
    { label: "Growth  ·  Projects", target: { note: "p1" } }, { label: "Notes", target: { note: "p2" } }]);
});

test("failures in words", () => {
  assert.match(L.explain(401, {}, "https://s"), /connect again/);
  assert.match(L.explain(404, {}, "https://s"), /does not offer add-ons/);
  assert.equal(L.explain(400, { error: "That page cannot take entries" }), "That page cannot take entries");
  // Turned off for the lab: the suite's words, not "connect again".
  assert.equal(L.explain(401, { error: "Zotero is turned off for this lab by an administrator.", reconnect: false }),
    "Zotero is turned off for this lab by an administrator.");
  assert.equal(L.explain(404, { error: "No such add-on, or it is turned off" }, "https://s"), "No such add-on, or it is turned off");
});

test("the Cite button: how the text cites a paper", () => {
  const p = (family) => ({ family, given: "X" });
  const year = { issued: { "date-parts": [[2024]] } };
  assert.equal(L.citeLabel({ author: [p("Smith")], ...year }), "Smith 2024");
  assert.equal(L.citeLabel({ author: [p("Smith"), p("Bakker")], ...year }), "Smith & Bakker 2024");
  assert.equal(L.citeLabel({ author: [p("Smith"), p("Bakker"), p("Ng")], ...year }), "Smith et al. 2024");
  assert.equal(L.citeLabel({ author: [{ literal: "The Night Lab" }] }), "The Night Lab n.d.");
  assert.equal(L.citeLabel({ editor: [p("Jones")], ...year }), "Jones 2024");
  assert.equal(L.citeLabel({ title: "Plants in the dark and the light", ...year }), "“Plants in the dark…” 2024");
  assert.equal(L.citeLabel({}), "“Untitled” n.d.");
});

test("the Cite button: a line of the search's results", () => {
  const many = { title: "T", "container-title": "Nature", issued: { "date-parts": [[2007]] },
    author: ["A", "B", "C", "D"].map((family) => ({ family })) };
  assert.deepEqual(L.searchResult(many, "1-ABCD2345"),
    { key: "1-ABCD2345", label: "A et al. 2007", title: "T", authors: "A, B, C et al.", year: "2007", container: "Nature" });
  assert.equal(L.searchResult({ publisher: "UU Press" }, "1-X").container, "UU Press");
});

test("the Cite button: the keys a page asks for", () => {
  assert.deepEqual(L.parseKeys("1-ABCD2345 12-EFGH6789,"), [
    { key: "1-ABCD2345", libraryID: 1, itemKey: "ABCD2345" }, { key: "12-EFGH6789", libraryID: 12, itemKey: "EFGH6789" }]);
  assert.deepEqual(L.parseKeys(""), []);
  for (const bad of ["ABCD2345", "1-abcd2345", "1-ABCD234", "x-ABCD2345", "1-ABCD2345;DROP"]) assert.throws(() => L.parseKeys(bad), Error, bad);
  assert.throws(() => L.parseKeys(Array(51).fill("1-ABCD2345").join(" ")), /at most 50/);
});

test("the Cite button: only the connected notebook's page is answered", () => {
  const suite = "https://trellis.lab.example";
  assert.deepEqual(L.pageAllowed(suite, suite), [true, ""]);
  assert.equal(L.pageAllowed("https://evil.example", suite)[0], false);
  assert.match(L.pageAllowed("https://evil.example", suite)[1], /another Trellis notebook/);
  assert.equal(L.pageAllowed("https://trellis.lab.example:444", suite)[0], false);
  assert.equal(L.pageAllowed("http://trellis.lab.example", suite)[0], false);
  assert.match(L.pageAllowed(suite, "")[1], /not connected/);
  assert.equal(L.pageAllowed("", suite)[0], false);
  assert.equal(L.pageAllowed("null", suite)[0], false);
});
