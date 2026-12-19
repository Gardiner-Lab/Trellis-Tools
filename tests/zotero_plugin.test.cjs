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
