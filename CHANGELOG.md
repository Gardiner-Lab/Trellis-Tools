# Changelog

Releases of the Gardiner Lab tool suite. Each one pins versions of the tools
that were tested together; see `docker-compose.yml`.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [semantic versioning](https://semver.org/).

## [Unreleased]
### Added
- **Zotero plugin** (portal/plugins/zotero): right-click references in Zotero and send them to your notebook,
  formatted in your citation style, with their DOI, your notes on them if you choose, and their data as
  CSL-JSON. The suite hands the plugin out on the Add-ons tab (`/account/addons/zotero/download`) with the
  steps to install and connect it; Zotero connects with a code as the Trellis Cam app does. Zotero is no
  longer "coming". Needs Lab Notebook with citations in add-on entries.
- **Cite while you write** (Zotero plugin 0.2.0): the notebook's Cite button searches the Zotero library on the
  person's own computer, as Word's Zotero button does. The plugin answers on Zotero's own web server
  (127.0.0.1:23119, `/trellis/hello`, `/trellis/search`, `/trellis/cite`), read only, and only to the page of
  the notebook it is connected to; the library never goes to the suite. Help: "Cite while you write". Works in
  Chrome, Edge and Firefox; Safari refuses a secure page reaching the computer, and says so.
- **Add-ons**: programs on people's own computers (first, the Trellis Cam desktop app) can be connected to
  their account and send work into their notebook. A new *Add-ons* tab on the dashboard lists the add-ons the
  lab may use, each person's connected computers (each can be disconnected), and, for administrators,
  whether the lab may use each add-on at all. Connecting works like signing in a television: the program
  shows a code, the person confirms it at `/account/addons/connect`, and the program is given a token for
  that computer alone (portal/addons.py; the list is portal/addons.json). The proxy lets a token through
  only to the exact notebook paths its scope names (`/notebook/api/addons/…`), passing the method to the
  check (`X-Original-Method`) and naming the add-on to the tool (`X-Suite-Addon`). A token stops working
  when the computer is disconnected, the add-on is turned off, the person's password changes, or their
  account is archived or removed. Connecting and disconnecting are in the access log. Asking for a code and
  confirming one are limited per address as signing in is. Needs Lab Notebook with add-on entries.
- **ORCID iDs for people and a ROR id for the institution**, so that exports, repository deposits and sample
  identifiers can name people and institutions the way the rest of the world does. Everyone gives their own
  ORCID iD under My account, and an administrator can set or remove anyone's on the Accounts tab; no two accounts
  hold the same one. An administrator sets the institution's ROR id on the Hosting tab, and a lab that belongs to
  another institution gets its own on the Labs tab, from its lab admin or an administrator, which counts for that
  lab instead. All of them are typed in and checked for their form and check digits only: nobody signs in at
  ORCID and the suite looks nothing up outside. They are kept in `suite.db` for the tools to read (a new `people`
  table, a `labs.ror` column and the `hosting.ror` setting; the README says how), and an existing `suite.db` gets
  them when the sign-in service starts. No tool uses them yet.
- **Settings for RSpace**, ahead of the tool releases that keep Trellis in step with it. `docker-compose.yml`
  passes `RSPACE_URL`, `RSPACE_API_KEY`, `RSPACE_LABS`, `RSPACE_KINDS`, `RSPACE_INTERVAL` and `RSPACE_HOSTS` to Lab
  Stocks and the Seed Bank, and `RSPACE_INTERVAL`, `RSPACE_HOSTS` and Lab Stocks' address to the Lab Notebook;
  `.env.example` says what each is for. All are empty by default, and nothing is sent anywhere until a lab admin
  connects a lab, or a person their own notebook. Connections are accepted only for the hosts in `RSPACE_HOSTS`
  (researchspace.com unless set), so an institution's own RSpace must be added there. The tool versions pinned
  here do not sync yet: that comes with the releases of Lab Stocks, the Seed Bank and the Lab Notebook that do.

### Changed
- The **Lab Stocks, Seed Bank and Lab Notebook cards** on the landing page, and the Lab Stocks card on the About
  page, now name RSpace: Lab Stocks is kept in step with RSpace or copied to eLabJournal, the Seed Bank is kept in
  step with RSpace's inventory when the lab is connected, and the Lab Notebook with your notebook in RSpace when
  you connect it.

### Fixed
- **A mistyped ROR id or ORCID iD stays in its field.** It was refused, rightly, but the field on the Labs tab
  closed and what was typed was gone. The field now stays open as typed, with the reason beside it, until it is
  put right. The same holds for the institution's ROR id on the Hosting tab, an ORCID iD an administrator sets on
  the Accounts tab, and your own under My account.
- `scripts/make-certs.sh` (`make certs`) **works on macOS without `SUITE_HOSTNAMES`**: with no `.env`, or none
  set in it, the bash that macOS has (3.2) stopped at `extra[@]: unbound variable` before making anything.
- `scripts/check.sh` (`make check`) **asks its routes on macOS too**: for the same reason every request it made
  there failed before it was sent, unless the lab's own certificate authority was in use.

## [2.95.0] - 2026-12-16
### Changed
- Pins MoClo Library Tool 1.30.1, which fixes the **enzyme named in the assembly protocol**: a Level 2
  build on the Plasmid Assembly page said *BsaI* and *Level 0 → Level 1* in the enzyme tile, the reagent
  table and the notes beside them, when the reaction is a BpiI one. Every Level 2 assembly in every
  library read that way, and the wrong enzyme was saved with the reaction, so re-opening it from the
  dashboard set the calculator up at the wrong level too. The page now shows the enzyme and level the
  server worked out from the backbone, matching the plasmid's own page. Volumes and masses were right
  before and are unchanged; a reaction saved before this fix still holds the old label.

## [2.94.0] - 2026-12-16
### Changed
- Pins MoClo Library Tool 1.30.0, which fixes the **reaction calculator for dummies and end-linkers**: they
  were dosed on the 23 bp or 34 bp piece the enzyme releases instead of the whole plasmid you pipette, so a
  reaction got about a hundred and ninetieth of the DNA it needed and the mix came out as volumes too small
  to pipette. The fillers now carry their real sizes, measured from the Addgene sequences of the MoClo
  toolkit, and libraries that already hold them have those sizes written in on startup. Where a part's
  plasmid size is not on record the calculator says so and asks rather than filling in a guess, and plasmids
  assembled before the fix are sized again when they are read.

## [2.93.0] - 2026-12-15
### Changed
- Pins Lab Notebook 0.53.0, with two fixes for **protocols on a page**: a relation to a protocol added under
  + label now also puts the protocol on the page, as Add: Protocol… does, and Add something below this block,
  beside a box inside a protocol on a page, now adds the new box inside the protocol instead of outside it.

## [2.92.0] - 2026-12-14
### Changed
- Pins Lab Notebook 0.52.0, Seed Bank 0.22.0 and Lab Stocks 0.33.0, which open **LibreOffice and RTF
  files** in the browser: an OpenDocument text, spreadsheet or presentation (.odt, .ods, .odp) or an RTF
  file is shown as a PDF by the suite's converter, as Word, PowerPoint and Excel files are, instead of only
  downloading. Ones attached before open too.

## [2.91.0] - 2026-12-14
### Changed
- Pins Seed Bank 0.21.0 and Lab Stocks 0.32.0, which can **mark up a PDF** as the lab notebook does: draw,
  highlight, point with arrows, frame and write on a PDF attached to a record, a page at a time. The marks
  are drawn into a copy of the PDF as shapes and text, so its own text stays sharp and searchable; the copy
  keeps its marks to change later, and the original is kept as it was.

## [2.90.0] - 2026-12-14
### Changed
- Pins Lab Notebook 0.51.0, which can **mark up a PDF**: draw, highlight, point with arrows, frame and write on
  an attached PDF, a page at a time. The marks are drawn into a copy of the PDF as shapes and text, so its own
  text stays sharp and searchable; the copy keeps its marks to change later, and the original is kept as it was.

## [2.89.0] - 2026-12-13
### Changed
- Pins HPC Terminal 0.3.0, which has the keyboard shortcuts to move between the tools (Ctrl+Shift+1 to 9, and
  Ctrl+Shift+0 for the front page), so they now work from every tool. `design/sync.sh` keeps it in step with the
  suite's look and tool links, as it does the other tools.

## [2.88.0] - 2026-12-13
### Changed
- Pins Lab Notebook 0.50.0, Sequence Editor 0.34.0, MoClo Library Tool 1.29.0, Seed Bank 0.20.0, Lab Stocks
  0.31.0, Booking 0.9.0, Lab Map 0.7.0 and Genome Browser 0.20.0, each with the keyboard shortcuts below. The
  notebook can **copy any block** (text, steps, a protocol, a gel photo) into another page, its photos coming
  with it. The Sequence Editor shows **designed primer pairs as cards**, starts each design window as wide as the
  longest primer allowed, and no longer shows "null" where an optional part is left out.

### Added
- **Keyboard shortcuts to move between the tools**, for a macropad or the keyboard: Ctrl+Shift+1 to Ctrl+Shift+9
  open the tools in the order of the icons in the top bar, Ctrl+Shift+0 the suite's front page (Control+Shift on
  a Mac). They work on every tool's pages, the dashboard and the front page, also while typing; each icon's tip
  shows its shortcut. The dashboard's top bar now has the tools' icons too. HPC Terminal
  does not have them yet: the shortcuts lead to it, but not from it.

### Fixed
- The dashboard's My account showed "[object HTMLHeadingElement],[object HTMLFormElement]" in place of the
  form to set the name you are shown by.

## [2.87.0] - 2026-12-12
### Changed
- Pins Lab Notebook 0.48.0. **Charts work things out, in R:** repeats combined into their mean with SD or SE,
  error bars from another column, a fitted straight line with its equation and R², and log axes. Repeats can
  be told apart by a column, such as genotype, each value its own line. Each chart's R code and what it printed
  is on a page of its own under its page, and For R downloads the table as a CSV and the code as chart.R, to
  run in RStudio. SLOPE, INTERCEPT, RSQ and FORECAST work in tables. The notebook's image now includes R,
  which makes it about 300 MB larger.

## [2.86.0] - 2026-12-12
### Changed
- Pins Lab Map 0.6.0 and Genome Browser 0.19.0. **The suite's icons in place of typed symbols:** their buttons
  and marks (drawing a box, closing a panel, adding a map; adding genomes and tracks, the reference track's tick,
  leaving a file out of an upload) show Trellis Tools' own drawn icons, as every other tool's now do.

## [2.85.0] - 2026-12-12
### Changed
- Pins MoClo Library Tool 1.28.0 and Sequence Editor 0.33.0. **The suite's icons in place of typed symbols:**
  their buttons and marks that showed ×, ✓, ★, ↗, ⤓, ✎ and the like show Trellis Tools' own drawn icons, as the
  other tools' do now. Arrows for strand and reading direction, overhang notation and formulas stay text.

## [2.84.0] - 2026-12-12
### Changed
- Pins Seed Bank 0.19.0, Lab Stocks 0.30.0 and Booking 0.8.0. **The suite's icons in place of typed symbols:**
  their buttons and marks that showed ＋, ✕, ✎, ✓, ↗ and the like show Trellis Tools' own drawn icons, as the
  Lab Notebook's do, and their help pages show the same ones. What is printed on labels is unchanged.

## [2.83.0] - 2026-12-12
### Changed
- Pins Lab Notebook 0.46.0. **The suite's icons in place of typed symbols:** every button and mark in the
  notebook that showed a typed symbol (✕, ＋, ⤓, ★, ⋯ and the like) shows Trellis Tools' own drawn icon, and
  its help page shows the same ones.
### Added
- 33 more glyphs among the suite's icons, drawn as the others are: close, arrows and chevrons, star, grip, more,
  copy, move, check, undo and redo, play, stop and record, and tools for drawing on photos, among others. The Lab
  Notebook uses them in place of typed symbols; `design/sync.sh` brings them to the other modules.

## [2.82.0] - 2026-12-12
### Changed
- Pins Lab Notebook 0.45.1. **Charts of a table:** "Chart" under a table draws a line, scatter or bar chart
  from its columns that changes with the table, saved as a PNG or an SVG and printed under the table in PDF
  and Word exports. Each column's colour can be chosen, or a colour set taken: ColorBrewer's (distinct, light
  to dark, or either side of a middle), sets of your own, or those shared in your lab, which everyone in it
  can use and only their maker changes. The notebook keeps people's own sets in a new table of its database,
  made when it starts; nothing to set up.
### Added
- A chart glyph among the suite's icons, drawn as the others are. The modules' copies of the icons were
  brought up to date (`design/sync.sh`); they go out with each module's next release.

## [2.81.0] - 2026-12-12
### Changed
- Pins Lab Notebook 0.44.0. **Protocols come over from eLabJournal:** "Import protocols from eLabJournal…" in
  the protocol library lists the lab's eLab protocols to tick and import into its library, updating any
  imported before. It uses the connection the lab already made in Lab Stocks, and only reads from eLab.
  **Notes come over from other programs:** "Import notes here…" on a page takes Markdown, HTML, text and
  Evernote exports (from Apple Notes, Obsidian, Bear, Joplin and the like), loose, zipped or as a whole
  folder, with their folders, pictures and tables kept. The "Add:" bar under a page now adds straight after
  the box being worked in.
- The Lab Notebook reads Lab Stocks' eLabJournal connection (its volume, mounted read-only), for the import above.

## [2.80.0] - 2026-12-11
### Changed
- **An administrator manages accounts and access, not the labs' work.** Being an
  administrator no longer opens anyone's notebook, sequences, parts, stocks, seeds,
  genomes, bookings or maps, in any tool, nor the report of someone's work, which
  is for their labs' leads and lab admins. Inside the tools an administrator has
  the role they hold in the labs they are in, like anyone else; the settings that
  were theirs in a tool are a lab admin's. Pins Lab Notebook 0.43.0, Lab Stocks 0.29.0,
  Seed Bank 0.18.0, Sequence Editor 0.32.0, MoClo 1.27.0, Genome Browser 0.18.0,
  Lab Booking 0.7.0 and Lab Map 0.5.0, which do this.
- A password someone else chose for you (an administrator's reset, or the account
  a lab admin made for you) signs you in once, to choose your own.
- An administrator no longer adds themselves to a lab that has people in it, or
  raises their own role in one: its lab admin does.
- The backup console no longer downloads archives or changes where backups go
  unless the server's operator sets `BACKUP_OPERATOR=1` in `.env`.
- A tool's tabs on the dashboard follow your role in your labs.
- **A lab admin runs their own lab:** they give it a new registration code or
  close it to new members, and set the role of its members and lab leads
  (member, lab lead, lab admin), as well as adding people and taking them out.

### Added
- **Access log** tab: who set whose password, made or removed an account, or
  changed who is in a lab or their role, and when. The people concerned see what
  concerns them, a lab admin what concerns their labs, an administrator all of it.

## [2.79.0] - 2026-12-10

### Changed
- Pins Lab Notebook 0.42.1: tables take Excel's formulas (`=SUM(A1:D1)` for a row's cells, `A:C` whole
  columns, `$A$1`, and Excel's functions such as COUNT, STDEV, ROUNDUP, IF, IFERROR, SUMIF and COUNTIF);
  cells are picked out by dragging, or by a column's letter or a row's number, and copied with Ctrl+C;
  **Copy table** copies a whole table to paste into another day or experiment, formulas and all; and
  columns move with ◀ ▶ under Columns, their formulas following. A column's formula fills down as in
  Excel, so `=SUM(A1:B1)` adds up each row's own cells.

## [2.78.1] - 2026-12-08

### Changed
- Pins MoClo Library Tool 1.26.2: Assembled Plasmids, Backbones and My Cassettes keep themselves current
  (reloading when the tab is shown again, keeping the search) instead of offering a Refresh button; a
  renamed plasmid's card shows the new name at once; an edited backbone no longer makes the next upload
  go twice.

## [2.78.0] - 2026-12-08

### Changed
- Pins Sequence Editor 0.31.1, Lab Stocks 0.28.0, Seed Bank 0.17.0 and Genome Browser 0.17.0.
- **Primer melting temperatures follow OligoCalc's nearest-neighbour method** by default, in the Sequence
  Editor and in Lab Stocks alike (50 nM primer, 50 mM Na⁺, whole degrees), so a primer shows the same
  Tm in both and on oligocalc.eu. The editor can switch to Primer-BLAST / primer3 or its previous method,
  and every result names the method, the package and version behind it, and the conditions.
- **Pages remember where this tab was**: the Genome Browser reopens the genome it had open, Lab Stocks and
  the Seed Bank open on the section last used.

### Added (in Sequence Editor 0.31.0 and 0.31.1)
- Primers designed within ranges for where each starts and ends, with a GC range and a choice of 3′ end;
  the best five pairs offered; a partner designed for a primer you already have, pasted or from Lab Stocks.
- Double-click inside a selection: Add feature, Primer from selection (one primer, no pair, its sequence
  editable), Design primers.
- Primer analysis in a window of its own: pasted primers compared with each other, and placed on one of My
  sequences if chosen.
- A selection dragged to the edge of the pane scrolls it.

### Added
- **`scripts/check.sh` looks inside every container.** Each container of this install must be
  running and able to list its own files. If Docker's storage is moved or remounted while
  containers run, they can lose their files yet keep answering healthy from what they had already
  loaded, failing only when they next open a file. A container without its files is now a FAIL,
  with the fix: `docker compose up -d --force-recreate`, which keeps the data volumes.

### Fixed
- **`scripts/check.sh` works on a server with a university certificate.** That certificate names
  the server, not localhost, so every https check failed with `000`. With `certs/.provided` and no
  `BASE` given, the check now uses the name on the certificate, still connecting to this machine.

## [2.77.0] - 2026-12-04

### Changed
- Pins Seed Bank 0.16.0, Lab Stocks 0.27.0 and Lab Notebook 0.41.0.

### Added (in Seed Bank 0.16.0 and Lab Stocks 0.27.0)
- **Sort a listing by clicking its column headers**, in both tools. Click to order by that column,
  click again to reverse; the rows reorder in the table already on screen, so nothing refetches and
  the ticks in the first column stay put. Ordering is natural, which is the point for codes —
  DEMO-S-0002 before DEMO-S-0010 — and numbers carry their units. Dates needed the care: both tools
  show DD-MM-YYYY, which orders by day before year, so a date is turned back into YYYY-MM-DD before
  comparing. Without that, sorting for the latest thing added would have been quietly wrong.
- **An "Added by" column**: on lines, seed lots and plants in Seed Bank; on glycerol stocks and
  primers in Lab Stocks. Your own name is marked, and one click on the header groups your records
  together — which is the point of asking for both of these at once.

### Added (in Lab Notebook 0.41.0)
- **Add a block where you are, not only at the foot of the page.** Every block's gutter gains a ＋
  that opens "Add below this block". Until now the Add bar only appended, so a paragraph wanted
  between two tables of a protocol started at the bottom and had to be walked up a click at a time.
  It is the same bar with a position to insert at, so everything is available at every point, not
  just text.

### Note
`sorting.js` is byte-identical in Seed Bank and Lab Stocks, the way `dymo.js` is: one behaviour,
two tools, no room to drift. Its tests are shared too and run in both CI workflows.


## [2.76.1] - 2026-12-04

### Changed
- Pins MoClo Library Tool 1.26.1.

### Fixed (in MoClo 1.26.1)
Three defects in the pre-mRNA screens added in 2.76.0, all found by running them over the real
library and by looking at the pages rather than by the test suite.

- **They warned about every ordinary construct.** The leader was read from the start of the
  promoter *part* — 517 bp of the demo 35S, where a plant 5'UTR is 50-150 — so every working unit
  reported 6 to 13 "upstream ATGs" that sit in promoter DNA and are never transcribed. Capped at
  200 bp; the demo units now report 2. The splice screen paired every donor with every acceptor
  in range, turning 21 donors into 121 "pairs" on a Level 2 cassette; each donor now keeps one
  acceptor and the report is capped at ten, saying how many it found.
- **The caveat said there was no promoter when one was on the same page.** Adjacent MoClo parts
  share their 4 bp scar, so a promoter handing over an `AATG` overhang ends four bases past the
  ATG — asking which part ends before the CDS found no promoter at all. The caveat now names the
  part and its length.
- **A part's plasmid size named a record id**, not a plasmid: "the plasmid you pipette —
  b4652738-3e3a-4637-9457-924038b21830". Resolved to the plasmid's name, and an id that names
  nothing to a reader is no longer shown.


## [2.76.0] - 2026-12-04

### Changed
- Pins MoClo Library Tool 1.26.0.

### Added (in MoClo 1.26.0)
- **An assembled transcription unit is screened for what the ribosome will actually meet.** Three
  checks run on every assembly: upstream ATGs, cryptic splice pairs, and the start codon's own
  context scored against real plant starts. All three belong to assembly rather than to a part,
  because a 4 bp fusion scar can create each hazard — a codon or splice site spanning a join
  exists in neither part alone.

  The one worth knowing about at the bench: a cryptic splice pair that removes a multiple of
  three leaves a protein in frame and near the right size, so it is antibody-positive while
  quietly missing a piece. A western does not catch that.

  Each screen says what it cannot do. The splice scan is consensus-based and says so, since a
  clean result means "nothing obvious" rather than "nothing". The context score gives no
  initiation rate and refuses to score an ATG with too little sequence upstream rather than
  returning a number that would read as neutral. The library has no 5'UTR or TSS part type, so
  the leader is taken from the last non-coding part before the CDS and every result names that
  assumption.

### Attribution
The plant initiation matrix is vendored from
[SpliceCraft](https://github.com/Binomica-Labs/SpliceCraft) (Sebastian Cocioba, Binomica Labs),
MIT licensed, keeping its own copyright and permission notice. MIT is GPL-compatible, so the
suite still ships under its own terms. See the MoClo tool's `NOTICE` and `LICENSES/`.


## [2.75.3] - 2026-12-04

### Changed
- Pins MoClo Library Tool 1.25.4.

### Fixed (in MoClo 1.25.4)
- **A downloaded record is its own sequence.** The GenBank export wrapped every part and cassette
  in synthetic Type IIS sites, so the file length never matched the size the library reported: a
  142 bp Level 0 guide module downloaded as a 156 bp file, and those sites existed nowhere. The
  two sizes a record has are now named in the annotations instead, `/part_size` and
  `/plasmid_size`. Re-uploading still works, via the overhang qualifiers the files already carried.
- **A site that runs through a plasmid's origin is found.** Site finding read the sequence as a
  line, so a recognition site straddling position 0 was invisible. Measured across every rotation
  of two fixtures: a Level 1 construct released nothing at 22 of 284 rotations, and a Level 1
  acceptor offered no slot at 81 of 154 — which could refuse a real pICH47742 as "not an acceptor"
  for no reason but how its file was rotated. Both now pass at every rotation.
- **A digest's vector half is told from its insert by what it carries, not by which is shorter.**
  The old rule breaks as soon as an insert outgrows its carrier, which is how a Level 1 unit in a
  binary vector came to be filed as a 5,811 bp "part". Where a digest has more than one reading
  and the annotations do not settle it, the tool now refuses by name and lists every candidate
  rather than picking one.
- **The plasmid-size approximation lives in one place** and reports whether it is a recorded size
  or a guess, so the number and the caveat cannot be separated.

### Added
- **A write that empties the library leaves a trace.** Every MoClo write passes through one
  connection manager, which now counts rows on the way in and, on the way out, spills any watched
  table that lost half of itself to `lost_entries/` before the commit lands. It does not block the
  write; nightly backups stay the recovery path, and this makes a silent loss visible on the day.
- **An upstream-ATG screen on every assembly.** A fusion scar can create an ATG that exists in
  neither part, so a scanning ribosome meets a start codon that appears in no part record. The
  screen reports those separately from ordinary upstream ATGs, says which open a reading frame
  that closes before the CDS, and subtracts the ones spliced out of the mature message.

### Attribution
Three of the rules above are taken from [SpliceCraft](https://github.com/Binomica-Labs/SpliceCraft)
by Sebastian Cocioba (Binomica Labs), MIT licensed. No SpliceCraft code is used or derived from;
see the MoClo tool's `NOTICE` and its About page.


## [2.75.2] - 2026-12-03

### Changed
- Pins MoClo Library Tool 1.25.3.

### Fixed (in MoClo 1.25.3)
- **One splice, instead of four.** Joining an insert to a digested backbone is one operation and
  the tool had written it out four times; the copies disagreed, which is how the CRISPR
  designer's Level 1 guide plasmids came to carry each 4 bp fusion scar twice and run 8 bp long.
  2.75.1 fixed that path in place and left the duplicates standing. There is now a single
  `splice_into_slot()`, a single `released_level1_insert()`, and a test that fails if a fifth
  copy appears.
- **Guide plasmids named cassettes that did not exist**, so a guide unit from the designer could
  never be picked on the Plasmid Assembly page. The array is registered as a real cassette now.
  Multigene plasmids built by hand had the same defect, from a different cause, and are fixed
  too.
- **The Level 1 guide unit** is `<base>_L1_unit` rather than `<base>_L1_L1`, and is filed as
  non-coding: a tRNA-sgRNA array transcribes guide RNA and has no reading frame.
- **The Plasmid Assembly page showed a size that disagreed with its own simulation**, because the
  browser computed a second figure that counted the discarded stuffer and double-counted the
  fusion scars. It shows the simulated figure, and runs the simulation on selection rather than
  waiting to be asked.
- **Cassette orientation could not be set on that page at all**: a `slot_count` /
  `cassette_slots` name mismatch left the value undefined, so the slot list drew nothing and took
  the Forward/Reverse controls with it, and the guard against overfilling a one-slot acceptor
  never fired.

### Note for existing libraries
Three Level 1 guide plasmids made before 1.25.2 still carry the doubled scars and remain 8 bp
too long; `scripts/repair-moclo-parts.sh` repairs parts, not assemblies. Rebuild them through the
designer, or ask for a targeted repair.


## [2.75.1] - 2026-12-03
Pins MoClo 1.25.2, and tells people which of their parts the repair changed.

### Read this if you use the CRISPR designer or have run the parts repair

- **A repaired part now says so, on its own page.** The repair rewrites a part that held a whole
  plasmid so it holds the fragment its enzyme releases. Afterwards the record looks perfectly
  ordinary — but **anything assembled from that part beforehand was built from the old sequence and
  is not corrected**. Cassettes, constructs and plasmids keep the sequence they were assembled with.
  So each repaired part now carries a dated `PART REPAIRED` notice in its comments, shown as a
  banner at the top of the part in the tool, saying what changed and what to re-check. The repair
  prints the same list when it runs, and `./scripts/list_affected_constructs.py` says what was built
  from each one. **The DNA in your freezer is unchanged — it is the records that were wrong.**
- **`repair-moclo-parts.sh --skip NAME` leaves a named part alone.** A part whose `level` column is
  empty is digested with BpiI by default, which is the wrong enzyme for a Level 0 part and reads a
  fragment out of it that is not the part. One real part in a library here was flagged this way, and
  "repairing" it would have cut 5,811 bp down to 1,463 bp and overwritten overhangs its sequence
  genuinely carried. Hold such a part back by name and read it by hand; the rest still get repaired.
  A dry run lists what it would change and writes nothing, as before.

### Fixed
- **MoClo: a Level 1 guide plasmid from the CRISPR designer was 8 bp too long.** Each 4 bp fusion
  scar was written twice — the retained acceptor backbone carries both, and the guide array carries
  its own copies, and the array was spliced in whole. Junctions read `GGAGGGAG` and `CGCTCGCT`, and
  the Level 1 plasmid disagreed with the Level 1 unit part built from the same assembly by exactly
  8 bp. Only this path was affected; every other assembly already dropped the duplicate scar.
- **MoClo: a part states its two sizes separately.** A 141 bp guide module is supplied in a 1,979 bp
  vector, and one unlabelled "Length" was read as whichever size the reader expected. The part page
  now shows `Part size` ("the fragment its enzyme releases") and `Plasmid size` ("the plasmid you
  pipette"), and an estimated plasmid size says that it is estimated.

## [2.74.1] - 2026-11-30

### Fixed
- **An update keeps the port the suite is served on.** `install.sh` learned the port from `--port`,
  then from an old standalone MoClo's published port, then fell back to 8080 — and it writes what it
  settles on into `.env`. So updating an installation served on any other port moved it to 8080 and
  the site stopped answering where people reach it. An existing `.env` is read first now.
- **The parts repair runs on an older Docker Compose.** Its check for a running MoClo used
  `docker compose ps --status running --services`, which needs a newer Compose than some hosts have;
  on an older one it printed nothing and the script refused to run on a suite that was up. It asks
  Docker about the container by name instead.

## [2.74.0] - 2026-11-30
Pins MoClo 1.25.1, and adds a repair for parts already in a library.

- **MoClo: a Level 1 unit is the fragment BpiI releases, not the whole Level 1 plasmid.** A finished
  plasmid is registered as a part so it can be used at the next level, and that part was given the
  plasmid's entire circular sequence — so a unit carried its pICH47xxx backbone and both BpiI sites
  into every Level 2 product, which came out kilobases too long and still cut with BpiI.
- **MoClo: a part cannot be stored describing DNA it does not carry.** A part's sequence must begin
  with its 5' overhang and end with its 3'; the rule was only applied to uploads, and assembly
  bypassed it. It is enforced on the way into the library now, whoever creates the part.
- **MoClo: the Guide Designer's Level 0 guide modules are the fragment BsaI releases.** Found by the
  rule above: each module part held the whole ~2 kb module plasmid and declared the overhangs the
  guide *oligos* are ordered with, rather than its array fusion sites.
- **MoClo: pAGM4673 can be uploaded as a backbone again.** The guard against filing a dummy or
  end-linker as a backbone judged on overhangs alone, and a Level 2 acceptor presents the same pair
  as end-linker 7. What the sites cut out tells them apart.
- **A repair for parts already stored wrong:** `./scripts/repair-moclo-parts.sh` digests each suspect
  part the way the tool now does and stores what the enzyme releases. It is a dry run unless given
  `--apply`, takes a backup first, and repairs only what the digest reads unambiguously — parts whose
  declared overhangs are wrong as well as their sequence are held back until `--also-overhangs`.

## [2.73.2] - 2026-11-29
Pins HPC Terminal 0.2.3.

- **HPC Terminal:** Help and About name who is signed in beside Log out, as its other pages do.

## [2.73.1] - 2026-11-29
Pins HPC Terminal 0.2.2.

- **HPC Terminal:** two sessions as the same user on the same machine each get a tmux screen of their
  own, instead of sharing one. A session's page that has gone offers to open its connection again,
  which picks up the work left in tmux. The bar shows who is signed in and Log out.

## [2.73.0] - 2026-11-29
Pins MoClo 1.25.0, Sequence Editor 0.30.0, Lab Notebook 0.40.2, Seed Bank 0.15.1, Lab Stocks 0.26.2,
Booking 0.6.1, Lab Map 0.4.1 and Genome Browser 0.16.0.

- **MoClo:** what people write is no longer put into the page as markup. A reaction that cannot be
  made is refused instead of written up. A part's size is the plasmid it is supplied in, and its level
  is saved when it is made. The backbone and plasmid cards are laid out afresh.
- **Sequence Editor:** a Level 0 part can come from a linear fragment. Editing a plasmid no longer
  overwrites the part contributed from it, and the Golden Gate check reads the sequence's own topology.
  The toolbar shows what you reach for and puts the rest a click away, and every shortcut is listed.
- **Lab Notebook:** Ctrl+Z steps back through a whole table, columns can be set to a width, and
  headings take formatting. The marker pen works in table cells and steps. Escape closes a dialog.
- **Seed Bank and Lab Stocks:** a near miss in the tick column ticks the row instead of opening it. A
  search that finds nothing says so. Lab Stocks finds a freezer however its minus and degree signs are
  typed.
- **Booking:** a booking that has ended is kept as it was. Finding a free slot offers only what can be
  booked, and time already gone cannot be dragged on.
- **Lab Map:** deleting a map works again. The search finds a place however its minus and degree signs
  are typed, and a link to a place taken off the map says so.
- **Genome Browser:** Start at takes a gene's name. An analysis that finishes with its dialog closed
  says so in the corner. Opening the browser twice no longer draws two, and Back keeps the last change.

## [2.72.0] - 2026-11-25
Pins Lab Notebook 0.39.0.

- **3D models and scans open in the Lab Notebook.** Attach a GLB, glTF, USDZ (an iPhone or iPad
  scan) or PLY model, or a Gaussian splat (3DGS: PLY, SPZ, SPLAT, KSPLAT, SOG), and click it: it
  opens in 3D over the page, to turn, move and zoom, and to stand up a scan that came in lying down.
- **A video of it turning round**, from the view on the screen, saved as an MP4 at HD, square,
  upright or 4K size, every frame drawn in turn; and a picture of the view as a PNG.
- **A USDZ becomes a GLB**, with its textures, saved or attached to the page beside it.
- **Search only your own notebook**: "Only my notebook" under the search box leaves out the protocol
  library and the pages others share with you.

## [2.71.1] - 2026-11-25
Pins Lab Notebook 0.38.2.

- **The Lab Notebook's formatting bar sits on the row of its tabs**, at the right: always in the
  same place, over none of the text, greyed out when no text is being written in.

## [2.71.0] - 2026-11-25
Pins Lab Notebook 0.38.1.

- **Everyone's own minutes and notes on a meeting's page.** In the Lab Notebook, each person writes
  under each agenda point, and under Notes, in a box of their own with their name on it, so people
  taking minutes at once never write over each other. Others' writing comes in by itself, and
  saves made at once are put together instead of asking which to keep.
- **Meetings at any hour**: the Meetings week runs from 00:00 to 24:00, opened at the week's meetings.
- **The formatting bar no longer covers the lines above** the one being written: it sits above the box.

## [2.70.0] - 2026-11-25
Pins Lab Notebook 0.37.0.

- **Drag over the time on the Lab Notebook's Meetings tab to set up a meeting**, as in Booking;
  it shows on the week as soon as it is saved.
- **A calendar for a meeting's first and last date**; a date can still be typed.
- One **＋ Agenda point** button per meeting page (a second one showed when a project's task came
  straight after the Agenda heading).

## [2.69.0] - 2026-11-25
Pins Lab Notebook 0.36.0.

- **Minutes under each agenda point.** On a meeting's page in the Lab Notebook, every point of the
  agenda now has a box of its own for its minutes, and **＋ Agenda point** under the last one adds
  another during the meeting. Pages already made keep their layout until the meeting is saved again
  (those nobody has written on).
- **Priorities go None → Low → Medium → High → None** when clicked, on action items and to-do lists,
  and tasks with no priority sit at the bottom.

## [2.68.1] - 2026-11-24
Pins Lab Notebook 0.35.1.

- **The Lab Notebook's black formatting bar no longer goes missing.** Moving from one text box
  straight into another hid it, and it stayed hidden until you clicked outside and back in. It now
  stays, and sits just above the line you are writing on rather than above the top of the box,
  which in a long box could be off the screen. Reported by the lab.

## [2.68.0] - 2026-11-24
Pins Lab Notebook 0.35.0.

- **A meeting's action item onto your week's to-do list.** In the Lab Notebook, **→ My to-do**
  beside an action item puts it on your to-do list of this week, with a link back to the meeting.
  The meeting's page shows whose lists each item is on, ticked once done there.

## [2.67.0] - 2026-11-24
Pins Lab Notebook 0.34.0.

- **Tag a task with @ in the Lab Notebook.** Type @ anywhere you write - a day, a to-do list, a
  meeting's action items, a table - and choose a task of one of your projects. The tag opens the
  task, and the task's page lists where it was tagged, with the line it was tagged in.
- **The @ window is easier to read:** what it links to is a grid of tiles of one size, each saying
  where it lives.

## [2.66.0] - 2026-11-24
Pins Lab Notebook 0.33.0.

- **Meetings in the Lab Notebook, once or repeating.** Every week, every two or four weeks, or
  monthly on the same weekday. Each date gets a page under the day of the organiser and of everyone
  invited (anyone in Trellis Tools), shared with them to take notes on: agenda, attendance, notes
  and action items. Only the organiser changes the meeting. Action items not ticked off go on to
  the next meeting, marked with the meeting they came from.
- **A Meetings tab:** your week of meetings on a schedule, as in the Booking tool.
- **Projects, with a Gantt chart.** A new Projects tab: work packages, tasks and subtasks, members
  who all plan together, tasks that wait for others and move when what they wait for finishes
  earlier or later, and a Gantt chart that exports as a PDF (with a table of the tasks), a PNG or
  an SVG. Each task is a page for its notes, with @ links to protocols and stocks. Put a task on a
  meeting's agenda or a notebook day, and what is written under it shows on the task.

## [2.65.0] - 2026-11-23
Pins MoClo Library Tool 1.24.2.

- **The teaching demo has something for each of the Sequence Editor's cloning tools.** The demo's
  own work is all Golden Gate, so Gibson, restriction and ligation, and Gateway had nothing to open.
  Each now has a worked set waiting: three fragments that close into one circle, a vector with a
  stuffer and an insert cut by the same two enzymes, and an entry clone with a destination vector
  for an LR reaction — every one of them checked to assemble, not just to look right. A Golden Gate
  set is there too for anyone who has not loaded the MoClo library. The sequences are invented, made
  from a fixed seed so every demo is the same, and are nobody's real construct.
- **And something to align.** A plasmid with four Sanger reads of three colonies: one clone clean on
  both strands, one with a changed base, one with a base missing — so a class can see what each
  answer looks like, rather than only a clean one.
- **A demo can be given what a newer release fills in, without being emptied first.**
  `demo/demo.sh add <step>` runs single steps on a demo that already has data, where `load` refuses
  it and `reset` would clear everything. A demo loaded before 2.62.1, whose Lab Map is empty, takes
  its floor plan with `demo/demo.sh add map`.
- **A part uploaded from a plasmid is drawn from its own features.** A 524 bp part carrying its
  source plasmid's annotation was drawn from the backbone's features, which at the part's scale
  landed off the edge of the picture — so the part looked blank. A feature's type is also recognised
  however the file writes it (`Promoter`, `Misc._feature`, `5'_UTR`), which is what made the part's
  own promoter be passed over in the first place.

## [2.64.0] - 2026-11-23
Pins MoClo Library Tool 1.24.1, Lab Notebook 0.32.0 and Lab Stocks 0.26.0.

- **A photograph can be 50 MB, where it was 25 MB**, whether it goes on a day's page in the Lab
  Notebook or on a stock in Lab Stocks. A picture straight off a microscope or a phone often passes
  25 MB and had to be shrunk first. One upload as a whole now carries 128 MB, so several such photos
  still go up together, and the proxy in front of the tools allows the same — on the notebook it
  allowed only 64 MB, so a large photo was refused before the notebook ever saw it.
- **A part's diagram shows its blocks again.** They were drawn and then faded in by an animation that
  hid them in a way it could not undo, so opening a part showed its labels in white on a white
  background. The diagram is also left standing, as drawn, when the animation library cannot be
  fetched at all.
- **A CRISPR guide module has a diagram.** Only promoters, coding sequences, terminators and introns
  were ever drawn, and a guide module is none of those — a tRNA, a protospacer and a scaffold — so it
  said it had nothing to show. It is drawn from what it has now: the tRNA purple, the scaffold teal,
  and the protospacer, the one piece that differs between guides, orange. The 4 bp fusion sites are
  thin markers across the blocks they sit in, pointing at a block names it with its position, and a
  module whose features sit in a short stretch of a long part is drawn at that stretch, which the
  scale says as `278 bp (of 2035)`.
- **A feature's type badge can be read**, instead of white text on a transparent background for any
  type without a colour of its own.
- **The buttons above a part or a backbone sit in a row of their own**, below the title, all the same
  height, wrapping together on a narrow window, where before a long part name squeezed them to
  different widths and pushed them off the edge.

## [2.63.0] - 2026-11-21
Pins Lab Map 0.4.0 and Lab Stocks 0.25.0.

- **The map goes inside the freezer.** A freezer, fridge, cold room, cabinet, shelf or rack can have a map
  of what is in it, as deep as a lab needs: a freezer of towers, a tower of boxes, a box of positions.
  Say how many it holds and the drawing is made for you, each one named and ready — a −80 starts as five
  towers side by side, a fridge as five shelves stacked, a box as a 9 × 9 grid — or upload a photograph of
  it with the door open and draw them on yourself. Clicking the freezer on the floor plan opens it, and a
  line above the map leads back out through the tower and the freezer to the floor.
- **A stock's place points at the box, not just the freezer.** Lab Stocks offers those towers, shelves and
  boxes in <b>Place on the Lab Map</b>, grouped by the way down to them so one tower's "Box 3" is not
  confused with the next one's. Its 📍 link opens the map right on that box, and the breadcrumb leads back
  out — so someone who has never opened that freezer can still find the tube.
- **Anyone in the lab draws its maps now**, not only its lab admins: the people who know where things are
  kept are the ones at the bench. Removing stays narrower — a map or a place goes only at the hand of
  whoever added it, one of the lab's lab admins, or an administrator.
- **The teaching demo shows all of it**: the −80 opens on its five towers, tower 3 on its ten boxes, and
  the demo's glycerol stocks link to box 3.

## [2.62.1] - 2026-11-21
The teaching demo fills the Lab Map, which it left empty before.

- **A floor plan to try Lab Map on.** `demo/demo.sh load` now uploads an example equipment drawing of
  a second floor, the way a lab admin would. Lab Map reads its labels (KK, VR (-80), -20, Kast, FC,
  BSC, INC, IJS) with the outline round each and offers them, and the demo accepts all 15 across
  three rooms. Four are given the words that find what Lab Stocks keeps in them, so the −80 freezer
  lists the demo's glycerol stocks and the poison cabinet its Basta; the PCR machine, which no
  drawing labels, is drawn on by hand and linked to its calendar in Booking. `demo.sh reset` clears
  the maps with everything else. The plan is an example, not a real building.

## [2.62.0] - 2026-11-21
Pins Sequence Editor 0.29.1, MoClo Library Tool 1.24.0 and Lab Notebook 0.31.0.

- **The MoClo protocol follows the lab's SOP** in both the MoClo Library Tool and the Lab Notebook:
  10X rCutSmart buffer, 1 µL of T4 ligase (400 units), 1 µL of enzyme (20 units), a 1:3 vector-to-insert
  ratio, and cycling of 37 °C 20 s, 30 cycles of 37 °C 5 min / 16 °C 5 min, then 37 °C 10 min,
  50 °C 5 min, 80 °C 5 min and a 12 °C hold. The protocol supplied with the notebook is brought up to
  date in place, unless a lab has changed its own copy.
- **The reaction calculators refuse a mix that cannot be pipetted**, instead of showing a 0.00 µL line,
  and say whether to make the reaction larger or to dilute the DNA.
- **The Lab Notebook keeps formatting when notes are copied between pages**, links to plasmids, stocks
  and notes included, and steps and table cells now take the same formatting as text.
- **A simulated PCR names its primers** in the day's page it is added to, and links one from Lab Stocks.

## [2.61.1] - 2026-11-20
Pins the file converter, Gotenberg, 8.40.0; pins Lab Map 0.1.1; pins lab-suite-portal and lab-suite-backup 2.61.1.

### Security
- **The file converter no longer carries Java 17.0.13.** Gotenberg 8.15.3's LibreOffice came with OpenJDK
  17.0.13, which security scans of the server report as vulnerable. Gotenberg 8.40.0 has LibreOffice 26.8 and
  Java 21.0.13 (October 2026), and converts Word, PowerPoint and Excel files as before. After updating, remove
  the old image so scans stop finding its files on disk: `docker image rm gotenberg/gotenberg:8.15.3`.
- **The converter's version can be set in `.env`** (`CONVERTER_VERSION`), as the tools' can: a server that runs a
  newer one than the suite pins keeps it through a git pull, instead of editing `docker-compose.yml`.

### Changed
- Lab Map's buttons use the suite's own icons, as the other tools do (Lab Map 0.1.1).

## [2.61.0] - 2026-11-20
Adds Lab Map 0.1.0; pins Lab Stocks 0.24.0 and Booking 0.6.0; pins lab-suite-portal and lab-suite-backup 2.61.0.

### Added
- **Lab Map, at `/map/`: each lab's floor plan, with its fridges, freezers, cabinets and equipment.** A lab admin
  uploads the plan, a PDF from the architect or facilities or a picture of it. A PDF's own equipment labels (KK a
  fridge, VR or -20 a freezer, -80, Kast a cabinet, FC a flow cabinet, BSC, INC...) are read with their positions,
  and the outline drawn round each is found in the drawing, so the places come as suggestions to tick rather than
  to draw; anything else is drawn as a box or an outline. Members of the lab pan, zoom and search the plan. A
  freezer or cabinet lists the stocks kept in it; a piece of equipment says whether it is free now, shows today's
  bookings and opens its calendar. Maps belong to one lab: its members see them, its lab admins change them.
- **Stocks and equipment take you to their place on the map.** Every kind of stock in Lab Stocks has a place on the
  map, chosen from the map's fridges, freezers and cabinets; the lists have a Place column, sortable, and clicking
  a place, there or on a stock's page, opens the map on it. In Booking, a room or machine marked on the map links
  to it from its calendar, the list of rooms and equipment, and My bookings.
- The Lab Map's database, drawings included, is in the nightly backup and restored with the others.

## [2.60.0] - 2026-11-19
Pins MoClo Library Tool 1.23.0; pins lab-suite-portal and lab-suite-backup 2.60.0.

### Changed
- **A part file with more cloning sites than a part can have says why it was refused.** A MoClo part has one
  pair of Type IIS sites, one at each end; a .gb from outside may carry more, and the upload then failed on a
  bare "Sequence must start with the 5' overhang". It now says how many sites were found of each motif, what
  the first pair releases against the overhangs the file declares, and asks the person to go back to their
  sequence and upload only the part.

## [2.59.0] - 2026-11-19
Pins Lab Notebook 0.30.0; pins lab-suite-portal and lab-suite-backup 2.59.0.

### Changed
- **The Lab Notebook shows people by their display names.** The name set on the dashboard now shows wherever
  the notebook named someone by username: notebook titles, the lab's notebooks, the signed-in name, who saved or
  ticked something, sharing, bookings, protocols and PDF and Word exports. Without one, the username shows.

## [2.58.0] - 2026-11-19
Pins Lab Notebook 0.29.0; pins lab-suite-portal and lab-suite-backup 2.58.0.

### Changed
- **Lab admins no longer read each other's notebooks.** Someone who is lab admin of any lab, even one where
  they are only a member here, is closed to the other lab admins as well as to lab leads, unless they share
  a page or their notebook. A lab admin still reads the notebooks of their lab's members and lab leads.
- **A lab admin who has left** is open again only to the leads and lab admins of the lab they were lab admin
  of, not of labs they were only a member of.

## [2.57.0] - 2026-11-18
Pins Lab Notebook 0.28.0; pins lab-suite-portal and lab-suite-backup 2.57.0.

### Added
- **Priorities on the week's to-do list.** Each task in the notebook is High, Medium, normal or Low, in
  traffic-light colours, and the list keeps them in that order; within a level, tasks are dragged (or moved with
  Alt+↑ / Alt+↓) into order. A task moved on to next week keeps its priority.

## [2.56.0] - 2026-11-17
Pins Lab Stocks 0.23.0 and Lab Notebook 0.27.0; pins lab-suite-portal and lab-suite-backup 2.56.0.

### Added
- **How and where to get rid of a chemical.** Lab Stocks records it on each chemical, chosen from the lab's
  disposal routes (kept by its lab admin) or typed; a new bottle takes it from another with the same CAS number.
- **A waste disposal box in the notebook.** Linking a chemical on a page adds it, with how to get rid of it, to a
  box at the foot of the page; a protocol brings its box along. Table cells take @ links too.

## [2.55.3] - 2026-11-17
Pins Sequence Editor 0.28.7; pins lab-suite-portal and lab-suite-backup 2.55.3.

### Added
- **A name shown beside the username.** People set theirs under My account; administrators set anyone's, and lab
  admins those of the people in their labs, with Rename on the Accounts tab and the lab member lists. The username
  stays as it is: people sign in with it and the tools record their work under it. The name is shown in the
  dashboard's header and people tables, and kept in suite.db (`display_names`) for the tools to read.

### Changed
- **Sequence Editor: My sequences is one list** of the lab's sequences and the MoClo library, with Add a sequence
  at the top, part-type filters as in the MoClo tool (promoter, CDS, terminator, other or unknown part...), Only
  mine, a new Only my lab, and sorting by date, name, part type or length.

## [2.55.2] - 2026-11-17
Pins Sequence Editor 0.28.6; pins lab-suite-portal and lab-suite-backup 2.55.2.

### Changed
- **Sequence Editor: who deletes a sequence.** The Library shows the delete button only on the sequences you may
  delete: those you uploaded, those of the members of a lab you are lab admin or lead of, and, for administrators,
  all. Whoever uploaded a sequencing read may also remove it, even on a lab mate's plasmid.

## [2.55.1] - 2026-11-16
Pins lab-suite-portal and lab-suite-backup 2.55.1.

### Fixed
- **The HPC Terminal's health check** (`/terminal/health`) answers without signing in, like every other tool's, so
  `scripts/check.sh` and monitoring see it as healthy instead of failing on the sign-in page.

## [2.55.0] - 2026-11-15
Pins HPC Terminal 0.2.1; pins lab-suite-portal and lab-suite-backup 2.55.0.

### Added
- **The dashboard's HPC Terminal tab** (administrators): the networks the HPC Terminal may reach, each with a note,
  counting at once. `TERMINAL_ALLOWED_NETWORKS` in `.env` stays the list until one is saved there;
  `TERMINAL_NETWORK_LIMIT`, if set, is a bound the dashboard cannot go beyond. Too-wide networks, the server itself and
  link-local addresses are refused, and each change is recorded with who made it.

## [2.54.0] - 2026-11-15
Pins HPC Terminal 0.2.0; pins lab-suite-portal and lab-suite-backup 2.54.0.

### Added
- **HPC Terminal: an overview of open sessions** for administrators (everyone's) and lab leads and lab
  administrators (their labs' members'): who is connected to which machine, since when and from where, never what
  is on the screen; they can end a session.
- **HPC Terminal: only the lab's networks.** `TERMINAL_ALLOWED_NETWORKS` (in `.env`) lists the networks it may
  connect to, the HPC subnet; left empty, private networks only. Checked when a machine is added and on every
  connection.

### Changed
- The HPC Terminal runs on a Docker network of its own, shared only with the proxy and the notebook, and reads the
  suite's labs (read only) for the overview.

## [2.53.1] - 2026-11-15
Pins HPC Terminal 0.1.1; pins lab-suite-portal and lab-suite-backup 2.53.1.

### Fixed
- **The HPC Terminal's login** works with every OpenSSH server tried: it was cut off while the password was typed,
  could not log in to servers without PAM, and could mistranslate a typed password. The login's questions are now
  asked in a box of the page's own.

### Added
- The HPC Terminal keeps an audit log, pauses a member after 5 refused logins within 10 minutes, and tells a browser
  that loses its session where it went.
- The terminal service runs read-only, with no Linux capabilities and no privilege escalation.

## [2.53.0] - 2026-11-15
Pins HPC Terminal 0.1.0 (new); pins lab-suite-portal and lab-suite-backup 2.53.0.

### Added
- **HPC Terminal** (`/terminal/`; its own repository, [hpc-terminal](https://github.com/Gardiner-Lab/hpc-terminal),
  pinned as `TERMINAL_VERSION`, 0.1.0): a terminal in the browser on the lab's HPC machines, over SSH.
  - Members save connections (their user name on one of the lab's machines) and open them from a link, which can be
    bookmarked or put on a notebook page.
  - Logging in happens in the terminal: the password, and a one-time code if asked, go to the machine and are never
    kept. No private key is stored and no SSH agent is used.
  - Sessions are held by the server and carry on with the browser closed; the link reattaches, with what was printed
    meanwhile. With *Keep my work in tmux* (the default) the work runs in tmux on the machine and outlives the service
    too. A session runs until its member ends it, however long no browser is attached (`TERMINAL_KEEP_HOURS` closes
    those left longer, if wanted).
  - *Save a script to the notebook* (a file on the machine, read over SFTP) and *Save the session's text*, each as a
    page under the day the session started (or another day chosen).
  - **Each session recorded in the notebook:** when a session ends, what it showed is written to a page under today in
    its member's notebook, with the text attached; a session still running at midnight gets the day just past under
    that day. On unless turned off per connection. Written by the service as the session's member, to the notebook
    inside the suite (`NOTEBOOK_INTERNAL`); if the notebook cannot be reached, the terminal says so and the text stays
    to save by hand.
  - **The page locks after 5 minutes away; the session does not stop:** a terminal page with no key pressed and no mouse movement for 5 minutes lets go of
    the session, clears the screen and signs out of the suite (warning 30 s before), so an unattended computer is not a
    way onto the lab's machines; signing in again goes straight back to the session, which carried on. The server holds
    to it too (`TERMINAL_IDLE_MINUTES`, 0 to turn it off).
  - Only machines an administrator adds can be reached, each checked against the host key it was added with; a
    machine answering with another key is not logged in to. Nothing runs on the suite's server.
- Its machine list and saved connections (`terminal-data`, `terminal.db`) are in the nightly backup and can be
  restored like the other tools' databases.

## [2.52.1] - 2026-11-15
Pins Genome Browser 0.15.2; pins lab-suite-portal and lab-suite-backup 2.52.1.

### Fixed
- **The Genome Browser's search box found genes in the genome's own annotation only when it was igv.org's
  too** (an Araport11 gene such as AT3G01835 was not found on TAIR10), and told igv.org every name searched. It
  asks the suite now, and finds a gene by its name, symbol, alias or full name (FLC, FLOWERING LOCUS C).

## [2.52.0] - 2026-11-15
Pins Genome Browser 0.15.1; pins lab-suite-portal and lab-suite-backup 2.52.0.

### Added
- **New Genome Browser analyses:** methylation against expression (box plots by expression group, every gene as
  a point, a profile of each group, and the genes ranked); methylation and expression per gene across samples
  (each gene's correlation over matched samples, ranked, with p- and q-values); and a fingerprint quality check.
- Profiles centred on a feature's middle or a peak's summit; a heatmap's k-means clusters as gene lists, and kept
  as tracks.
- Help, *Reading the analyses*: what each analysis tells you, when to use it, how to read it and what can mislead.

### Fixed
- Grouping a heatmap's rows into clusters failed.

## [2.51.2] - 2026-11-14
Pins Genome Browser 0.14.2; pins lab-suite-portal and lab-suite-backup 2.51.2.

### Fixed
- **A methylation heatmap shows its per-track profiles again.** 2.51.1 left them out, as deepTools would have
  drawn them from the heatmap's filled-in values; they are back, drawn from the values as measured.

## [2.51.1] - 2026-11-14
Pins Genome Browser 0.14.1; pins lab-suite-portal and lab-suite-backup 2.51.1.

### Fixed
- **A methylation track's heatmap was all grey.** Nearly every gene has some steps with no cytosine measured,
  and deepTools greyed out every pixel that touched one. For the heatmap only, an empty step now takes its value
  from the measured steps beside it in the same feature; the profile and the matrix download stay as measured,
  and the figure's caption says so.

### Changed
- The heatmap's track names are turned 45 degrees, so long names no longer run into each other.

## [2.51.0] - 2026-11-14
Pins Genome Browser 0.14.0; pins lab-suite-portal and lab-suite-backup 2.51.0.

### Added
- **Methylation tracks are measured as a methylation level, with nothing to set up.** The Genome Browser
  recognises a coverage track of per-cytosine calls as methylation (the track list says so; its lab can
  change it in the track's Details). Every analysis then averages over the cytosines with data, leaving out
  the stretches between them, and without the minus sign many GEO files give minus-strand cytosines, which
  made a CG's two cytosines cancel to 0. Help, *Methylation tracks*, says what is still the lab's to get right.
- **Tracks already there are checked on update:** the genome worker looks at each existing coverage track
  when it starts, and its log names the methylation tracks it found.
- My jobs says it lists only your own jobs.

## [2.50.0] - 2026-11-14
Pins Genome Browser 0.13.0; pins lab-suite-portal and lab-suite-backup 2.50.0.

### Added
- **My jobs on the dashboard:** the Genome Browser's analyses and uploads you started, each with a progress
  bar (its step, how far it has got, how many are ahead of it), and finished ones open in the browser with a
  click. The Genome Browser now lists a dashboard tab (`landing/tools.json`: `/genome/suite-manifest.json`).
- **Profile choices:** leave out features with no signal in the window, and count stretches without data as
  zero; both on by default, as before. The figure says which were used.
- **Features at chromosome ends:** a profile names the features whose window runs past a chromosome end, with
  a CSV of how far, so you can judge whether it matters.

### Fixed
Where a coverage track has no reads, the Genome Browser's analyses treated it as no data instead of zero.
Run earlier results again for the corrected ones.
- **Heatmaps from "Profile around features, and heatmap"** are no longer blacked out, and the profile above
  them no longer reads higher than the signal.
- **Replicate check:** correlations no longer read too high. Bins where only one replicate had reads were
  dropped; they are now kept.
- **Signal per feature (table), the bar chart of a selection and the circos rings** show each region's true
  mean: a gene with 10 over half its length read 10, not 5. A feature without reads reads 0, not blank.
- **A profile's label** counts the features drawn ("gene (30,831 of 33,318)"), not those found.

## [2.49.4] - 2026-11-13
Pins Genome Browser 0.12.2; pins lab-suite-portal and lab-suite-backup 2.49.4.

### Fixed
- **Marking a sequence on a large genome** no longer ends in `JSON.parse: unexpected character`. A
  search that will take a while now waits in the genome worker's queue, saying how many sequences,
  how large the genome and roughly how long, and showing the time taken against that estimate.
  Short searches still answer at once.

## [2.49.3] - 2026-11-13
Pins MoClo Library Tool 1.22.1; pins lab-suite-portal and lab-suite-backup 2.49.3.

### Fixed
- **`demo/demo.sh load` on a fresh install.** It stopped at the MoClo step because the demo account could not
  see MoClo's demo linkers and acceptors. MoClo 1.22.1 marks them (and the bundled Plant MoClo kit parts) as the
  kits it ships with, which is what the demo's accounts see.

## [2.49.2] - 2026-11-13
Pins Sequence Editor 0.28.5; pins lab-suite-portal and lab-suite-backup 2.49.2.

### Fixed
- **Bisulfite primers: credit.** The Sequence Editor now has a NOTICE, and its Help page says the tool is
  rewritten from `design_bisulfite_primers.py` v1.1, a later version of v1.0 by Colette L. Picard
  (06/05/2016).

## [2.49.1] - 2026-11-12
Pins Sequence Editor 0.28.4 and Lab Notebook 0.26.1; pins lab-suite-portal and lab-suite-backup 2.49.1.

### Fixed
- **Bisulfite primers:** each tip on why pairs were lost says which converted strand it is about.
- **Weekly to-do list:** the block's buttons no longer cover the first task's **→ Next week**.

## [2.49.0] - 2026-11-12
Pins Lab Notebook 0.26.0; pins lab-suite-portal and lab-suite-backup 2.49.0.

### Added
- **A week's to-do list in the Lab Notebook.** On a day page, **＋ Week's to-do** makes one list for the week, a
  page shown under every day of it. Tasks can tag (`@`) plasmids, stocks, seed lots, tracks and pages, are ticked
  by whom and when, and can be moved on to next week's list.

### Changed
- The notebook's **Start today** button is now **Today**.

## [2.48.1] - 2026-11-12
Pins Sequence Editor 0.28.3; pins lab-suite-portal and lab-suite-backup 2.48.1.

### Added
- **Why no bisulfite pair passed.** The Sequence Editor's bisulfite primers now say where the candidates
  were lost when no pair (or too few) passes: how many each cutoff turned down, per converted strand, the
  step where they ran out, and which option to change.

## [2.48.0] - 2026-11-12
Pins Sequence Editor 0.28.2 and Genome Browser 0.12.1; pins lab-suite-portal and lab-suite-backup 2.48.0.
The editor is given the Genome Browser's address (`GENOME_URL=/genome`).

### Added
- **Bisulfite primers** in the Sequence Editor, under Analysis: primer pairs for bisulfite PCR, for DNA
  methylation, rewritten from Colette L. Picard's `design_bisulfite_primers.py`, in the selection or the
  whole sequence, for either converted strand. Each pair can be saved to Lab Stocks, annotated, or added
  to the notebook.
- **Checked against a genome:** the pairs are checked with BLAST against a reference genome of the Genome
  Browser (Arabidopsis unless you choose another), and only pairs whose primers bind there once are
  suggested. Every genome is prepared for this in the background as soon as it is added.

## [2.47.0] - 2026-11-12
Pins Lab Stocks 0.22.0; pins lab-suite-portal and lab-suite-backup 2.47.0.

### Added
- **A glycerol stock without a plasmid.** In Lab Stocks, **＋ Glycerol stock** now offers **Without a plasmid
  of the library**, for an empty strain or a plasmid that is not in the Sequence Editor. What it holds can be
  said in words or left empty, and a plasmid linked later.

## [2.46.0] - 2026-11-11
Pins Genome Browser 0.11.0, Sequence Editor 0.27.0 and Seed Bank 0.15.0; pins lab-suite-portal and
lab-suite-backup 2.46.0.

### Added
- **Mark a sequence on the genome.** In the Genome Browser, **+ Mark a sequence** finds a stretch of DNA
  everywhere on the reference, on both strands, and keeps the places as a track of its own: how to show CRISPR
  guides, primer sites or any motif the gene annotation does not name. Several at a time, each named, IUPAC
  codes allowed.
- **Export the Map** in the Sequence Editor: the map as it is on screen, as SVG for figures or PNG at 2x or 4x
  for slides and posters.
- **Did not germinate**, a tick on a seed lot: the lot was sown and nothing came up, which tells a lot whose seed
  was dead apart from one that simply ran out.

### Fixed
- **A Gateway LR of two real plasmids found nothing in the Sequence Editor.** Recombination asked for 20 bp
  shared between the two sites, but an attL and its attR share only the att core: 15 bp at att1, 19 bp at att2.
  It now finds the att sites itself and measures what the pair really shares, so there is no core length to set;
  a Gateway pair gives just its two products, the expression clone and the by-product, each saying which att
  sites it crossed at. Crossovers in backbone the two plasmids merely share are no longer offered, where before
  they padded the list and could outrank the real ones. The page also explains what a "core" is.

## [2.45.0] - 2026-11-11
Pins Genome Browser 0.10.0 and Seed Bank 0.14.0; pins lab-suite-portal and lab-suite-backup 2.45.0.

### Added
- **Published data in the Genome Browser:** a track names its paper, DOI and GEO accessions, linked, and is found by
  them.
- **Removing a track** in the Genome Browser (its own lab or an administrator, after asking; it cannot be undone).
- **The Seed Bank shows what is tagged on a record:** a line's, lot's or plant's page lists the genomes and tracks
  tagged with it in the Genome Browser.

### Changed
- The Genome Browser's experiment headings line up with the track rows.

## [2.44.1] - 2026-11-11
Pins Genome Browser 0.9.2; pins lab-suite-portal and lab-suite-backup 2.44.1.

### Fixed
- **A new installation's Genome Browser had no genome.** The bundled Arabidopsis TAIR10 genome with Araport11
  could not be read inside the image, so it was never added; it is added when the genome worker next starts.
- **Tagging a genome track with your own Seed Bank records when you are in no lab**: the track's Details now finds
  them, as the Seed Bank shows them.

## [2.44.0] - 2026-11-11
Pins Genome Browser 0.9.0 and Lab Notebook 0.25.0; pins lab-suite-portal and lab-suite-backup 2.44.0.

### Added
- **Experiments in the Genome Browser.** A track belongs to an experiment, named when its files are added or
  later; the track list groups tracks under their experiment, and sorts by name or newest first too.
- **A track's Details**: its experiment, the Seed Bank lines, seed lots and plants it comes from (tag more from a
  search of the Seed Bank), and the Lab Notebook pages that link to it.
- **Notebook pages link to genome tracks.** Type `@` in a page and choose *A genome track*; the link opens the
  track's genome with it on, and the track lists the page.

## [2.43.1] - 2026-11-08
Pins Genome Browser 0.8.1; pins lab-suite-portal and lab-suite-backup 2.43.1.

### Fixed
- **A track's colour as a hex code, from its own menu in the Genome Browser** (Set track color, More Colors):
  the hex box shows, the panel stays on screen, and the colour is saved with the view at once.

## [2.43.0] - 2026-11-08
Pins Genome Browser 0.8.0; pins lab-suite-portal and lab-suite-backup 2.43.0.

### Added
- **Analyse, in the Genome Browser:** profiles and heatmaps of coverage around genes, transposons or any
  feature type; difference tracks (mutant minus wild type, log2 ratios) kept as new tracks; replicate checks
  (correlation and PCA); signal per gene as a CSV table; bar charts of a selection; synteny dot plots. Drawn
  with deepTools, as jobs the genome worker runs.
- **The code to make every figure again.** A figure saved to the Lab Notebook gets a page under it with the
  inputs (download links), the software, and the code and files to make it again outside the suite.

## [2.42.0] - 2026-11-08
Pins Genome Browser 0.7.0; pins lab-suite-portal and lab-suite-backup 2.42.0.

### Added
- **Circos plots in the Genome Browser.** The genome round a circle with the tracks shown as rings
  (histogram, line or heatmap), links as arcs across it, genes labelled and the selection highlighted;
  the whole genome, chosen chromosomes or a region. Saved to the Lab Notebook, as SVG, or as Circos's
  own files. Drawn by Circos (circos.ca), installed in the Genome Browser image.
- **Links tracks (BEDPE)** in the Genome Browser: links between two regions, such as synteny blocks,
  checked against the genome at both ends, drawn as arcs.

## [2.41.0] - 2026-11-08
Pins MoClo 1.22.0 and Sequence Editor 0.24.0; pins lab-suite-portal and lab-suite-backup 2.41.0.

### Changed
- **Everything of someone archived is open to their lab's leads and lab admins.** Their notebook
  (already), and now also what MoClo and the Sequence Editor kept to them alone: transcription
  units, saved constructs and feature-library entries, read-only, marked as theirs. Their
  plasmids, parts, stocks, seeds, bookings and tracks were already their lab's.
- The dashboard says "archived" for people who have left a lab, not "left".

## [2.40.0] - 2026-11-08
Pins Genome Browser 0.6.0, in which a genome's own chair group can be removed from its sharing
and added back; pins lab-suite-portal and lab-suite-backup 2.40.0.

### Added
- **A report of everything someone did, for when they leave.** On the dashboard, **Report** beside a
  person opens everything they made or own in every tool: notebook pages and protocols, sequences
  and reads, MoClo parts and constructs, seed lines, lots and plants, stocks and orders, bookings,
  genomes and tracks, with counts of their observations, edits and revisions. It prints or saves
  as a PDF, and downloads as a CSV. Archiving someone keeps a copy of it as it was that day
  (suite-data/reports, backed up with the rest), linked from the report. The portal reads each
  tool's data read-only for it.

### Changed
- **Lab leads archive the members of their labs** (and see their reports), not only lab admins: a
  member whose labs are all ones the lead leads. Lab leads and lab admins are still archived by a
  lab admin or an administrator.

## [2.39.0] - 2026-11-08
Pins MoClo 1.21.0, Sequence Editor 0.23.0, Lab Notebook 0.24.0, Seed Bank 0.13.0, Lab Stocks
0.21.0, Lab Booking 0.5.0 and Genome Browser 0.5.0; pins lab-suite-portal and lab-suite-backup
2.39.0.

### Added
- **The Genome Browser comes with Arabidopsis thaliana.** On a new installation it adds TAIR10
  with the Araport11 genes and transposons as the suite's reference genome, for every lab and
  the demo. An installation with a suite TAIR10 already keeps its own. The data is from TAIR
  (arabidopsis.org) under CC BY 4.0, credited on the Genome Browser's About page and in its
  NOTICE and README.
- **MoClo: what an administrator adds is seen by every lab.** A part or backbone a suite
  administrator adds is public as it is added; what a lab adds stays its chair group's.

### Changed
- **MoClo: a lab admin shares the chair group's library** with other chair groups (and
  administrators), no longer any lab lead.
- **The teaching demo is walled off from the real labs.** Loading the demo records its chair
  group as the demo's (the `demo.chair_group` setting), and every tool shows the demo's
  accounts the demo's own data only: nothing of a real lab's, even what is shared with
  everyone or with a demo lab, no real lab, chair group or account to choose from. What ships
  with the tools (MoClo's kits, the notebook's protocols, the Genome Browser's Arabidopsis
  genome) stays. The demo's lab admin cannot add people to its labs. Run `make demo` again
  after updating to record it.

## [2.38.1] - 2026-11-07
Pins Lab Stocks 0.20.2, Seed Bank 0.12.2 and Lab Notebook 0.23.1; pins lab-suite-portal and
lab-suite-backup 2.38.1.

### Fixed
- **DYMO Connect could still read the label spreadsheet as one column** (Lab Stocks, Seed Bank). It
  splits a CSV on the list separator in Windows' regional settings, which a browser cannot see. The
  label download now also has `labels-data.xlsx`, an Excel workbook with real columns, and the README
  says to import it.
- **Pasted bullet points became a table** (Lab Notebook). A list copied from Word, a web page or an
  email is now pasted as a bulleted or numbered list; spreadsheet cells are still a table.

## [2.38.0] - 2026-11-07
Pins Genome Browser 0.4.0 and Lab Notebook 0.23.0; pins lab-suite-portal and lab-suite-backup 2.38.0.

### Added
- **Genome Browser: sharing between labs.**
  - **Share genome** and **Share** on every track show who sees it and why. The owning lab can share
    with other labs or chair groups, and take a share back.
  - A track shared with a lab that cannot see its genome takes the genome with it.
- **Genome Browser: track search**, on the landing page and in Bulk track settings, with matches on
  your other genomes. A long track list scrolls inside itself.
- **Genome Browser:** track colours by hex code, and a click outside a selection clears it.
  *Bulk track settings* and *Save to notebook* moved to the left of the selection bar.
- **Lab Notebook: web links.** A link on the selected text from 🔗 or Ctrl+K, and pasting keeps links.
- **Lab Notebook:** "1. " at the start of a line starts a numbered list.

### Changed
- **Lab Notebook: who sees whose notebook follows the lab roles**, unless something is shared:
  - a lab admin sees every notebook in their lab;
  - a lab lead sees every one but a lab admin's (now other lab leads' too);
  - a member sees only their own.

### Fixed
- **Lab Notebook:** lines typed with Enter could run together when a page was saved.

## [2.37.0] - 2026-11-07
Pins Genome Browser 0.3.0; pins lab-suite-portal and lab-suite-backup 2.37.0.

### Added
- **The Genome Browser works.** Before, `/genome/` opened an empty viewer with no way to choose a
  genome. Genome Browser 0.3.0 has:
  - a landing page to choose a genome, its tracks and where to start;
  - uploads of genomes and tracks from the page, many tracks at once, each checked against its
    genome, with chromosome names written another way renamed to match;
  - selecting a feature or any stretch of sequence and opening it in the **Sequence Editor** (up to
    30 kb, with its annotations), BLASTing it, or downloading it as FASTA;
  - track settings for several tracks at once;
  - **Figure**, which saves the view to the **Lab Notebook** as a page under today;
  - suite reference genomes that every member sees.

  See its changelog. The image now carries `tabix`, which indexes BED/GFF tracks for the viewer.

### Fixed
- **The Genome Browser's icon was missing everywhere.** The landing page, the dashboard and every
  tool's switcher have pointed at `/account/icons/genome.svg` since the tool arrived, and the file
  was never drawn, so it showed as a broken image. `docs/icon/make_tool_icons.py` now draws it
  (a chromosome with a gene on it) into `portal/pages/icons/`.
- **`design/` had fallen behind the tools.** The tools got the switcher in the top bar
  (`modules.js`) and its styles on 2026-10-31, but the suite's `design/trellis.css` stayed on the
  2026-10-23 version, so `design/sync.sh` would have taken the switcher out of every tool.
  `design/trellis.css` is now the tools' version, `design/modules.js` is added, and the sign-in
  service's pages use it.

### Changed
- `design/sync.sh` copies `modules.js` too, and also into the Genome Browser, whose assets live in
  `static/` rather than `app/static/`.

## [2.36.0] - 2026-11-06
Pins Sequence Editor 0.22.0 and MoClo Library Tool 1.20.0; pins lab-suite-portal and lab-suite-backup
2.36.0.

### Changed
- **Sequences and the MoClo library are each chair group's.** The labs of a chair group see each other's
  sequences (Sequence Editor) and MoClo parts, backbones and assembled plasmids, read-only, as they
  already see each other's stocks and seeds. A lab in no chair group keeps them to itself. The Sequence
  Editor's "Public" (every lab on the server) is gone; MoClo's reference kits are the one thing every lab
  sees: the built-in toolkit, the bundled Plant MoClo kit, and whatever an administrator marks.
- **MoClo reads the suite's labs and chair groups.** It now mounts `suite-data` read-only and is given
  `SUITE_DATABASE_PATH`, as the other tools are; it never writes there.

### Added
- **A chair group shares its MoClo library with another.** MoClo's new *Library sharing* tab (*MoClo
  sharing* on the dashboard): an administrator, or a lead of one of its labs, shares; the other chair
  group sees it read-only. One way.

## [2.35.3] - 2026-11-06
Pins lab-suite-portal and lab-suite-backup 2.35.3.

### Fixed
- **Uploads over 64 MB failed with a 500.** Before any request reaches a tool, the proxy asks the
  sign-in service whether the visitor is signed in. That check never reads the request body, but
  nginx still held it to the server-wide 64 MB limit, so a larger upload failed the check with a
  413, which `auth_request` reports as a 500. The tool's own limit was never reached: the backup
  console allows 2 GB and the Genome Browser 51 GB. Moving a lab to a new server by uploading its
  backup archive was the first place it showed. The check now has no limit of its own, and each
  location keeps the limit it sets.

## [2.35.2] - 2026-11-06
Pins Genome Browser 0.2.0, which has the viewer in it; pins lab-suite-portal and lab-suite-backup
2.35.2.

### Fixed
- **The Genome Browser's page had no viewer.** It has asked for a vendored `igv.min.js` since the
  tool arrived in 2.33.0, and the file was never added, so every visitor got a note saying the
  viewer had not been vendored while the API underneath worked. Genome Browser 0.2.0 vendors
  igv.js 3.8.10, served from `/genome/static/` rather than a CDN, so an isolated network is still
  enough. Its licence and the notices of the libraries its bundle carries travel with it.

## [2.35.1] - 2026-11-06
Pins Lab Stocks 0.20.1 and Seed Bank 0.12.1, for the DYMO spreadsheet; pins lab-suite-portal and
lab-suite-backup 2.35.1.

### Fixed
- **DYMO Connect read the label spreadsheet as one column, and the separator was never the reason.**
  `labels-data.csv` began with a byte-order mark, and with one DYMO Connect's Import data takes a
  whole row as a single cell whichever separator it was given — so exporting with a comma and
  exporting with a semicolon failed identically. The file is written without it now. Opening it in
  Excel and saving it again was the workaround, and dropping that mark is the only thing Excel
  changed in this data, which is plain text throughout.

## [2.35.0] - 2026-11-06
The Genome Browser becomes a tool of its own, pinned like the others; pins lab-suite-portal and
lab-suite-backup 2.35.0, and Genome Browser 0.1.0.

### Changed
- **The Genome Browser has its own repository**, [genome-browser][gb], and its own version. It
  arrived here as `genome/` in 2.33.0 and shipped pinned to the suite's version, which meant three
  genome fixes (2.34.0, 2.34.1, 2.34.2) republishing the sign-in and backup images that had not
  changed, and an eleven-minute multi-architecture toolchain build on every suite tag whatever it
  touched. It is now pinned as `GENOME_VERSION`, exactly as the Lab Notebook, the Seed Bank, Lab
  Stocks, Booking, the Sequence Editor and MoClo are, and published as
  `ghcr.io/gardiner-lab/genome-browser`.
- **Nothing about a running installation changes** but the image it pulls: the same two containers,
  the same `/genome/` route, the same `genome-data` volume with the same genomes and tracks in it.
  The old `lab-suite-genome` images stay published, so 2.33.0 to 2.34.4 keep working.
- `docker-compose.local.yml` builds it from `GENOME_SRC` (`../genome-browser` by default) like the
  other tools, rather than from a folder in this repository.
- How the tool is wired into the suite is now asserted here, in `tests/test_genome_wiring.py`: the
  worker's CPU and memory caps, its concurrency of one, the one image both containers share, the
  nginx block that streams large uploads, and that the `/genome` prefix is stripped before
  proxying. These came from the tool's own tests, because they read `docker-compose.yml` and
  `nginx/default.conf`, which are this repository's files.
- The README lists the Genome Browser, which it never did.

### Fixed
- **A release can no longer ship a service that misreports its version.** The release workflow now
  checks `APP_VERSION` in `portal/portal.py` and `backup/app.py` against the tag, as the tool repos
  have always done. It checked the compose pins and the changelog but never the constants, which is
  how the backup console came to report 2.32.0 from 2.33.0 to 2.34.2.

[gb]: https://github.com/Gardiner-Lab/genome-browser

## [2.34.4] - 2026-11-06
Backs up the Genome Browser, which no archive had covered; pins lab-suite-portal, lab-suite-backup
and lab-suite-genome 2.34.4.

### Fixed
- **The Genome Browser was not backed up at all.** Its volume was mounted into neither the nightly
  backup nor the console nor the restore service, and `genome.db` was in no list, so from 2.33.0 to
  2.34.3 every reference genome, track, sharing grant and plasmid or seed tag lived on a single
  Docker volume with no copy anywhere — and the nightly run reported success while leaving the
  newest tool out. `genome.db` is now copied with SQLite's online backup like every other database,
  and restored by the console and `make restore` like every other database.

### Changed
- The reference genome and track **files** are deliberately still not in the nightly archive: one
  genome is up to 4 GB and a library of tracks many times that. What the browser knows comes back
  from an archive and the files have to be reloaded or copied separately, which `docs/BACKUP.md`
  now sets out, and the backup says in its log, with the size it is leaving out, on every run
  rather than leaving it to be discovered during a restore.
- Two checks so that the next tool cannot be forgotten the same way: every `-data` volume the stack
  declares must be mounted by the backup, console and restore services (and read-only by the
  nightly job), and every database `backup.sh` copies must be one the console can restore.

## [2.34.3] - 2026-11-06
Fixes the version the backup console reports, reloads the routing on an update, and checks the
Genome Browser; pins lab-suite-portal, lab-suite-backup and lab-suite-genome 2.34.3.

### Fixed
- **The backup console reported the wrong version, and every install ended in a failure that was
  not one.** Its `APP_VERSION` was left at 2.32.0 through 2.33.0, 2.34.0, 2.34.1 and 2.34.2, so
  `scripts/check.sh` compared it with the version the release pins and reported the console as
  needing a pull, although the container was already running the right image. The Genome Browser
  reported 0.1.0 for the same reason. Every service published from this repo now reports the
  version it is published as.
- **Updating a suite did not pick up a change to the routing.** The proxy's configuration and the
  landing page are bind-mounted from the checkout rather than baked into its image, so Compose saw
  nothing changed about the proxy and left it running as it was: after 2.33.0 added `/genome/`,
  every request to the Genome Browser answered 404 until the proxy was restarted by hand, and
  `install.sh` failed its own health wait on the way. An update now reloads the proxy.

### Changed
- `scripts/check.sh` checks the Genome Browser as it checks every other tool: its page sends a
  signed-out visitor to sign in, `/genome` goes on to `/genome/`, and it is healthy on the pinned
  version. None of this was checked before, which is why the 404 above went unnoticed.
- The Genome Browser's tests now run in the suite's checks and before a release. They were in the
  repository but in no workflow, so 2,400 lines of tests over six files never ran. They run as a
  second `pytest` because `genome/app.py` and `backup/app.py` both import as the module `app` and
  one shadows the other in a single collection.

## [2.34.2] - 2026-11-06
Fixes Genome Browser routing and worker startup; pins lab-suite-portal, lab-suite-backup and
lab-suite-genome 2.34.2.

### Fixed
- **The Genome Browser was unreachable through the proxy.** Its `/genome/` location passed the
  `/genome` prefix through to the app, which serves at its root, so every request answered 404. The
  prefix is now stripped before proxying (as for the sign-in and backup services), so `/genome/` and
  the API and health endpoints resolve.
- **The conversion worker could crash on a fresh install.** It queried the job table before the web
  container had created the schema; the worker now creates its data directories and initialises the
  schema itself (idempotently) before recovering, so it no longer depends on container start order.
- **The conversion worker always showed as unhealthy.** It reused the web image's HTTP health probe
  but runs no web server; the probe is now disabled for the worker (restarts still cover crashes).

## [2.34.1] - 2026-11-05
Fixes the Genome Browser containers failing to start; pins lab-suite-portal, lab-suite-backup and
lab-suite-genome 2.34.1.

### Fixed
- **The Genome Browser would not start.** The web container invoked `gunicorn` and the worker invoked
  `python`, but the image provides neither name: Debian ships gunicorn as a module (run with
  `python3 -m gunicorn`) and Python only as `python3`. Both are now invoked correctly, so the
  genome-browser and genome-worker containers come up. (2.34.0 published the image but it could not
  run; this is the first working Genome Browser release.)

## [2.34.0] - 2026-11-05
Publishes the Genome Browser as a prebuilt image; pins lab-suite-portal, lab-suite-backup and
lab-suite-genome 2.34.0.

### Changed
- The Genome Browser now ships as a published multi-architecture image
  (`ghcr.io/gardiner-lab/lab-suite-genome`, amd64 and arm64), pulled and pinned like the other suite
  services, rather than built on each server. `install.sh` pulls it with the rest; a server without
  the published image yet still builds it from `./genome` through the local overlay. The conversion
  toolchain (samtools, bedtools, deepTools and the UCSC utilities) is baked into the image per
  architecture, with the UCSC binaries verified against pinned checksums at build time.

## [2.33.0] - 2026-11-05
Adds the Genome Browser, and pins lab-suite-portal and lab-suite-backup 2.33.0.

### Added
- Genome Browser (new tool, at `/genome/`): load reference genomes, build a library of aligned
  data tracks, and view them in an IGV-style browser. Reference genomes are uploaded as FASTA (up to
  4 GB); tracks are BigWig, BED or GFF, with BAM and wig files converted to BigWig on the server so
  only the coverage summary is kept. A track is accepted only when every chromosome name and
  coordinate matches the reference genome exactly.
- Sharing follows the suite's model: a reference genome defaults to its owner lab's chair group, a
  track to its owner lab, and either can be shared further by a member of the owner lab.
- Export the current view as an SVG figure, or send it straight to the Lab Notebook.
- Tag a track or genome with a plasmid (MoClo/Plasmid Editor) or a seed stock (Seed Bank); a line or
  plant tag feeds that line's or plant's family tree in the Seed Bank.
- Runs as two containers built from `./genome`: the web service and a single conversion worker
  with its own CPU and memory limits, coordinating through a durable on-disk job queue so an
  accepted conversion survives a restart.

## [2.32.0] - 2026-11-05

Pins Lab Stocks 0.20.0, Seed Bank 0.12.0 and Lab Notebook 0.22.0.

### Added
- **A label of the lab's own.** The labels pages offer LabTAG's labels; a roll the lab buys that is not
  among them is now measured once — the tag, the spot or cap beside it, and the gap — and is offered to
  everyone, in both Lab Stocks and the Seed Bank. Anyone signed in may add, change or remove one, from
  the pencil beside the label picker. The suite keeps them (`label_stocks` in its own database), so they
  are the same for everybody rather than kept in one browser.

### Fixed
- **The spreadsheet for DYMO Connect's Import data lost every column after the first**, `Cap1` among
  them: a sticker's lines of text sat in one cell with line breaks inside the quotes, and DYMO Connect
  reads a line break as the end of the row whatever the quotes. Each line of a sticker is now a column
  of its own, and a row is one line of the file.
- **An LWCS label asked DYMO Connect for the wrong template.** Each LWCS label copies the DY4 label of
  its size and took that label's DYMO stock with it, so LWCS-506 asked for a 56 × 94 mm shipping label
  for a 33 mm label. A roll now names no stock unless one has been recorded for it.
- **DYMO Connect read the spreadsheet as one column** on a computer whose programs separate with a
  semicolon rather than a comma, as Dutch, German and French ones do. It is now written with the
  separator this computer uses, and the labels page offers the other one.
- Lab Notebook 0.22.0: **a lab admin's notebook is their own.** Leading a lab opens the notebooks of
  its members, as it should, but it opened the other lab admins' too, each being a member of the lab.
  An administrator of the suite still reads every notebook, and a lab admin who has left is read by
  the lab's remaining ones, so their work is not lost with them.
- Lab Notebook 0.22.0: **the formatting bar was out of reach in a long text section**, sitting above
  the top of the screen once the section had scrolled, so headings and bullets could not be used
  there. It stays in sight while you write.

## [2.31.0] - 2026-11-05

Pins Sequence Editor 0.21.0, MoClo 1.19.1, Lab Notebook 0.21.2, Seed Bank 0.11.1, Lab Stocks 0.19.1.

### Changed
- **The Plasmid Editor is now the Sequence Editor.** It holds linear fragments and sequencing reads as well
  as plasmids, so the old name was too narrow. The landing page, the top bar on every tool, the help and the
  docs all follow the new name, and inside the editor what it holds is called a *sequence* where it was
  called a plasmid.
- The word *plasmid* is kept wherever it still means one: glycerol stocks in Lab Stocks, parts, backbones and
  assembled plasmids in MoClo, the lines in the Seed Bank, and plasmids linked from the Lab Notebook.
- **Nothing moves.** The address is still `/editor/`, the published image is still `plasmid-editor`, the
  container and the database file keep their names, and no record changes. An upgrade needs no migration.

## [2.30.2] - 2026-11-05

Tool versions are unchanged from 2.30.1 (Lab Notebook 0.21.1). The teaching demo
gains a step; nothing in the suite itself changes.

### Added
- **The teaching demo goes on to a knock-out.** `demo/demo.sh load` now also runs the CRISPR Designer:
  two guides on the tRFP reporter (AtU6-26 promoter) become a Level 2 construct with a Cas9 unit in
  position 1 and a kanamycin unit in position 3, which goes into the Plasmid Editor, is kept in
  Agrobacterium in Lab Stocks, and is planned on a notebook page. The kanamycin unit is the kit's own
  NOS:nptII cassette (`demo/data/pICSL70004.gb`, MIT, from the moclo registry). **The Cas9 CDS is not
  Cas9**: a site-free reading frame of the same length, named and described as a stand-in, because no
  Cas9 sequence ships with the suite. The two acceptors it assembles into are minimal stand-ins too.

### Fixed
- `demo/demo.sh` trusts the lab's certificate authority (`certs/lab-suite-ca.crt`) and asks for the
  suite over https when it has its own certificate: with an `http://` address in `SUITE_PUBLIC_URL` it
  only met a redirect and lost the sign-in.

## [2.30.1] - 2026-11-05

Pins Lab Notebook 0.21.1.

### Added
- Lab Notebook 0.21.1: a line begun with "- " becomes a bulleted list as the next character is typed.

### Fixed
- Lab Notebook 0.21.1: the day box beside **Start today** takes the day as dd-mm-yyyy, whatever the browser's
  language; it was the browser's own date box, which often asked for yyyy-mm-dd. A calendar button beside it
  picks a day as before.

## [2.30.0] - 2026-11-04

Pins Lab Stocks 0.19.0.

### Added
- **Which lab each eLab owner belongs to** is now a tab of the dashboard, under Administration: a
  shared eLab group holds several labs' samples, and this says whose stock each becomes when it is
  brought over. Until now the list could only be set through the API.

## [2.29.1] - 2026-11-04

Pins Lab Stocks 0.18.1.

### Fixed
- Lab Stocks 0.18.1: a sample brought over into another lab is linked to the sample it came from -
  without it those came over loose, and the next lab to connect would have copied them into eLab again.
  Everyone who may see a stock now also sees where it is in eLab, rather than only the lab that owns it.

## [2.29.0] - 2026-11-04

Pins Lab Stocks 0.18.0.

### Added
- Lab Stocks 0.18.0: a sample brought over from a shared eLab group becomes the stock of the lab
  whoever made it belongs to, rather than always the lab doing the bringing over. Who belongs where is
  kept and can be set; an owner nobody has placed stays with the connecting lab, credited to the
  administrator.
- Lab Stocks 0.17.0: a kind can be kept in several of eLab's sample types, so a MoClo kit filed under
  its own type comes over as glycerol stocks; and a stock is no longer copied into eLab a second time
  when the group already holds that plasmid under its own name.

## [2.28.0] - 2026-11-04

Pins Lab Notebook 0.21.0 and Lab Stocks 0.16.0.

### Added
- Lab Stocks 0.15.0 and 0.16.0: **sharing stock lists between labs.** A lab's lead or lab admin can share one
  list — glycerol stocks, primers, chemicals, antibodies or plant material — or all of them, with another lab,
  with its own chair group, or with any other chair group, to see or to change; an administrator can turn on
  sharing for a whole chair group, which stacks with per-lab shares. A shared stock still belongs to the lab that
  made it (eLab is still sent by that lab); edits are kept in its history and a delete is a soft delete, so a
  shared lab's changes are recorded and recoverable. **Share stocks…** on each list opens the dialog, for a lab's
  lead, lab admin or an administrator, who is asked which lab if they are in none.
- Lab Notebook 0.21.0: **steps can be moved.** Drag the ⋮⋮ at the left of a step, or press Alt+↑ / Alt+↓ in it;
  a step keeps its tick.
- Lab Notebook 0.21.0: **＋ Add to page…** on a protocol, and in the library, adds it as a page of its own under
  today's day (the first choice) or any page you may add to, instead of more content in the day; its version is
  recorded and listed under the protocol's *Used on*.
- Lab Notebook 0.21.0: **a mistaken year, month or day can be deleted** (a year typed as 6, or 6202), with the
  days under it, and brought back from Deleted. One with a booking on it is kept until the booking is
  cancelled, and a deleted day cannot come back beside a new one for the same date.

### Fixed
- Lab Notebook 0.21.0: the buttons above a page wrap inside it in a narrow window, instead of being squeezed so
  their names broke over two lines.

## [2.27.0] - 2026-11-04

Pins Plasmid Editor 0.20.1.

### Changed
- Four of the Plasmid Editor now run at once rather than one, set with **`EDITOR_WORKERS`** in `.env`
  (default 4; 1 restores the old behaviour). It is the one tool that does real arithmetic in a
  request, and a single worker served one of those at a time while everyone else waited. Measured
  with 20 people at once and a 60 kb plasmid scanned against every REBASE enzyme in the mix:
  ordinary pages went from 3.9 s to 0.5 s at the 95th percentile, and saving from 7.3 s to 1.1 s.
  About 65 MB per worker. The other tools are unchanged: none of them compute in a request.

## [2.26.0] - 2026-11-04

Pins Lab Stocks 0.15.0.

### Added
- Lab Stocks 0.15.0: **sharing stock lists between labs.** A lab's lead or lab admin can share one list —
  glycerol stocks, primers, chemicals, antibodies or plant material — or all of them, with another lab or with
  its own chair group, to see or to change; an administrator can turn on sharing for a whole chair group, which
  stacks with per-lab shares. A shared stock still belongs to the lab that made it (eLab is still sent by that
  lab); edits are kept in its history and a delete is a soft delete, so a shared lab's changes are recorded and
  recoverable. **Share stocks…** on each list opens the dialog, for a lab's lead, lab admin or an administrator.

## [2.25.0] - 2026-10-31

Pins Plasmid Editor 0.20.0.

### Added
- Plasmid Editor 0.20.0: adding a stock by its number now copes with the lab's older numbering. A
  padded number (GL-G-00178) finds the stock (GL-G-0178), and a number from before the suite
  (gGL000179) makes a stock of its own with the next number, keeping the tube's label.

## [2.24.2] - 2026-10-31

Pins Plasmid Editor 0.19.2.

### Added
- Plasmid Editor 0.19.2: a glycerol stock can be added from the editor tab as well, beside the stock
  chips already shown on an open plasmid. That is where a plasmid is looked at, so the second strain's
  stock can be recorded without going to the sequencing page.

## [2.24.1] - 2026-10-31

Pins Plasmid Editor 0.19.1.

### Fixed
- Plasmid Editor 0.19.1: glycerol stocks are listed, and can be added, on every plasmid rather than
  only one confirmed by sequencing here. A lab moving its records over has stocks for plasmids that
  were never confirmed in the suite, and had no way to record them.

## [2.24.0] - 2026-10-31

Pins Plasmid Editor 0.19.0.

### Added
- Plasmid Editor 0.19.0: a plasmid can have more than one glycerol stock, which is how it is normally
  kept - the cloning strain and the strain it was moved into. The editor lists every stock Lab Stocks
  holds for the plasmid, and another can be added at any time: a new one for Lab Stocks to number, or
  one that already has a number, linked to the plasmid so it is listed with the rest.

## [2.23.1] - 2026-10-31

Pins Plasmid Editor 0.18.1.

### Fixed
- Plasmid Editor 0.18.1: dates in the editor are written the European way everywhere (31-10-2026), in
  the reader's own time rather than the server's UTC; three places still showed the raw stamp. The
  chromatogram's call panel also stays put after a base is called.

## [2.23.0] - 2026-10-31

Pins Plasmid Editor 0.18.0.

### Added
- Plasmid Editor 0.18.0: a base can be called by hand from the chromatogram. Where the basecaller
  committed to a letter the peak does not support, whoever reads the trace can say what it shows; the
  read is aligned again, so the mismatch stops being counted. The instrument's own bases are kept, with
  the call laid over them and who made it recorded.

## [2.22.0] - 2026-10-31

Pins Plasmid Editor 0.17.0.

### Added
- Plasmid Editor 0.17.0: sequencing reads can be put into a clone after they are uploaded - several at
  once by ticking them in the map, or one at a time from the read itself. Setting a read's clone no
  longer means judging it: the verdict, and who gave it, are left untouched.

## [2.21.1] - 2026-10-31

Pins Plasmid Editor 0.16.1.

### Added
- Plasmid Editor 0.16.1: the editor's help page now explains how read alignment works - the quality
  trimming, the local affine-gap alignment and its scores, circular origins, large insertions, and what
  makes a read count as mapped - alongside a section on comparing the reads of a clone.

## [2.21.0] - 2026-10-31

Pins Plasmid Editor 0.16.0.

### Added
- Plasmid Editor 0.16.0: the sequencing page compares the reads of a clone against each other. Where
  several reads cover the same base they settle between them whether a difference is the clone's own
  sequence or a bad basecall, so a ragged read end no longer reads as a mutation. Each clone shows what
  its reads confirm, what they contradict, and how much of the plasmid they reached.

## [2.20.2] - 2026-10-31

Pins Plasmid Editor 0.15.1.

### Fixed
- Plasmid Editor 0.15.1: typing in the enzyme filter made every count read as 6, after 0.15.0 changed the
  table to rely on the counts the server sends. Introduced in 2.20.1 and fixed the same day.

## [2.20.1] - 2026-10-31

Pins Plasmid Editor 0.15.0.

### Fixed
- Plasmid Editor 0.15.0: choosing a large enzyme set (**All REBASE**) hung the browser, and on a long
  sequence killed the tab. A 150 kb sequence against all of REBASE now takes under 4 seconds instead of 76,
  and downloads 0.6 MB instead of 55 MB. Past 2,000 sites the sequence is left unmarked, with the enzyme
  table still counting every one; smaller sets behave as before.

## [2.20.0] - 2026-10-31

Pins Lab Notebook 0.20.0, Plasmid Editor 0.14.0, MoClo Library Tool 1.19.0, Booking 0.4.0, Seed Bank 0.11.0
and Lab Stocks 0.14.0.

### Added
- Two pages for the suite itself, linked from the landing page and from each other:
  **How an experiment runs through Trellis Tools** (`/suite/help`) follows one construct from design to a
  homozygous line through every tool — designing and checking it, building and recording it, confirming the
  clone, into plants, growing and scoring, the next generation, a cross with a neighbouring lab, and then
  following the whole thread back — with sections on sharing between people and labs, the habits that keep
  it working, and what is kept where. **About Trellis Tools** (`/suite/about`) says why it exists, what the
  tools are, what holds them together, how sharing works, how it sits alongside eLabJournal, and what happens
  to your data, and both describe the **family tree**: the one page that gathers a record's whole history —
  its construct and glycerol stocks, its parents and the chain of seeds back through every generation,
  everything grown from it since, and the notebook pages about each step — across all the tools at once.
- Neither page assumes whose lab is running the suite: it reads correctly wherever it is deployed, and
  `landing/tools.json` is where a deployment puts its own name in the footer.

## [2.19.1] - 2026-10-31

Pins MoClo Library Tool 1.18.1 and Seed Bank 0.10.1.

### Added
- Seed Bank 0.10.1: an individual plant can be marked **dead** or **discarded**, not only a whole sowing.

### Fixed
- MoClo Library Tool 1.18.1: a cassette card cut off its **SVG** and delete buttons, after a fourth export
  button was added to a row that does not wrap.

## [2.19.0] - 2026-10-30

Pins Lab Notebook 0.19.0, Plasmid Editor 0.13.0, MoClo Library Tool 1.18.0, Booking 0.3.0, Seed Bank 0.10.0
and Lab Stocks 0.13.0.

### Added
- **About** and **How to use** pages for every tool, reached from each one's top bar and from its empty lists:
  what the tool is, what it holds, how it fits with the others and who sees what; then the habits that keep
  its records honest, the steps for each routine job, and how to put mistakes right.
- Lab Notebook 0.19.0: attached documents open in the notebook itself, over the page; a page shows previews of
  the notes under it, as cards.

### Fixed
- Plasmid Editor 0.13.0: searching a sequence that reads on the **reverse strand** marked it on the forward
  strand only; the complement was never highlighted. A hit is now marked on the strand it reads on.
- Plasmid Editor 0.12.0: Gateway **LR** reactions read a circular donor as if it were linear, so an entry clone
  whose file started between its att sites gave a product carrying the entry backbone and ccdB instead of the
  gene. Both products of the crossover are now reported, with the features of both parents.

## [2.18.0] - 2026-10-30

Pins Lab Notebook 0.18.0, Seed Bank 0.9.0, Lab Stocks 0.12.0, Plasmid Editor 0.11.0 and MoClo Library Tool 1.17.0.

### Added
- Lab Notebook 0.18.0: tables paste in from Excel and other spreadsheets (as a table in text, or filling a table
  from a cell); a table's column names are changed in its header; colours for letters, a marker switched on and
  off like a pen (with No highlight), strike-through and three headings in the formatting bar; long steps and
  their title wrap.
- MoClo Library Tool 1.17.0: saved constructs and plasmids on the dashboard link to the plasmid (or cassette)
  itself.

### Changed
- Dates are written day-first in every tool (30-10-2026, 30-10-2026 16:40). Lab Notebook day pages are named
  30-10-2026 Thursday and months October 2026; existing ones are renamed when the notebook starts.
- Dates are written day-first, as in Europe: 30-10-2026, and 30-10-2026 16:40 on the 24-hour clock, on the
  dashboard (accounts, labs, the certificate) and in the backup console (backups and the last run, in local time).

## [2.17.0] - 2026-10-26

Pins Lab Notebook 0.17.0, Seed Bank 0.8.0 and Lab Stocks 0.11.0; adds the file converter (Gotenberg 8.15.3).

### Added
- Attachments open in the browser without downloading: Word, PowerPoint and Excel files (.doc, .docx, .ppt,
  .pptx, .xls, .xlsx, OpenDocument, RTF, CSV) in the Lab Notebook, the Seed Bank and Lab Stocks are shown as PDFs,
  made by a new **file converter** service (LibreOffice, in Gotenberg) the first time each file is opened and kept
  for the next time. Text files (notes, FASTA, GenBank) open as plain text. The original still downloads.
- The converter is on an internal network of its own: only those three tools reach it, and it cannot reach the
  internet, so files never leave the server. `make check` reports its health.

## [2.16.4] - 2026-10-26

Pins Lab Stocks 0.10.0.

### Added
- Lab Stocks 0.10.0: **the lab's own people** in eLab, set by the lab admin in the bring-over dialog. Stocks
  brought over from a shared eLab group are made by their eLab owner when that owner is one of the lab's people,
  and credited to the administrator otherwise, the eLab owner kept and shown as "Owner in eLab".

### Fixed
- Lab Stocks 0.10.0: an eLab sample with no place in its box (position -1) is brought over without one.

## [2.16.3] - 2026-10-26

Pins Lab Stocks 0.9.0.

### Added
- Lab Stocks 0.9.0: **⇧ Update from eLab**, for the lab admin: takes what was changed in eLab since it was last
  sent (a glycerol stock's fields, places in storage, names of those brought over), eLab being right where both
  were changed. Only when pressed.

## [2.16.2] - 2026-10-26

Pins Lab Stocks 0.8.0.

### Fixed
- Lab Stocks 0.8.0: bringing over many glycerol stocks or tubes from eLab could stop part way and leave them
  unlinked, after which every round tried to make them in eLab ("There is no free space at position ...").
  Now they come over 25 at a time, linked as they are made, with a progress bar; a round links one whose
  place in eLab holds an unlinked sample of its name, rather than making it, so those left unlinked mend
  themselves; and bringing over again links what was left instead of making it twice.

### Changed
- Lab Stocks 0.8.0: what is brought over from eLab is made by its owner in eLab; eLab is right, and the
  owners are looked up every hour and corrected here when they differ.

## [2.16.1] - 2026-10-26

Pins Lab Notebook 0.16.1.

### Added
- Lab Notebook 0.16.1: Tab in text works as in a word processor - it puts in a tab (Shift+Tab takes it
  back), and in a list it moves the item in a level (Shift+Tab out). Tabs are kept in the PDF and Word exports.

## [2.16.0] - 2026-10-24

Pins Seed Bank 0.7.0 (where plants grow, phenotypes by treatment, family trees, chair groups), Lab Stocks 0.7.0
and Plasmid Editor 0.10.0 (links to family trees).

### Added
- **A teaching demo** (demo/README.md): `make demo` makes the Demo Chair Group with Demo Lab and Demo Partner Lab,
  the shared accounts `demo` (lab admin) and `demo-partner` (password `trellis-demo`), and fills them through the
  tools' own API with one connected piece of work in every tool: MoClo cassettes and plasmids, the plasmids
  sequenced and confirmed in the editor, glycerol stocks, primers, chemicals, antibodies and orders, a transgenic
  line from dipping to a homozygous T3 with a scored drought trial and a cross with the partner lab, notebook
  pages linking all of it with a protocol and a shared page, and bookings. `make demo-reset` removes only the
  demo's data and loads it again; `make demo-wipe` removes it.
- Shared teaching accounts: their passwords cannot be changed from the dashboard. With DEMO_SHOW_ON_LOGIN=1 the
  sign-in page offers the demo login.

### Changed
- The Seed Bank reads Lab Stocks' database (read-only), for family trees from a plasmid through its glycerol
  stocks to the lines and seeds made with it; the Plasmid Editor gets SEEDS_URL=/seeds, for its link there.

## [2.15.0] - 2026-10-23

Pins MoClo 1.16.0, Plasmid Editor 0.9.0, Lab Notebook 0.16.0, Seed Bank 0.6.0, Lab Stocks 0.6.0 and Lab Booking 0.2.0: Trellis Tools' look in every module.

### Added
- **Trellis Tools' look** (design/trellis.css): one palette - green for what you do, brown for structure, on
  warm paper-white - and one header for every module: Trellis Tools, then the module's icon and name, its
  tabs, the person and Log out. design/sync.sh copies it, with the icons, into each module. The landing
  page, sign-in, registration, the dashboard and the backup console use it; each tool's card on the
  landing page is edged in its own earthy accent (moss olive, teal, ochre, green, slate, plum).
- Small icons for inside the modules, in place of emoji (docs/icon/make_glyphs.py; static/trellis/glyphs/).
- The look's green is a shade darker, and the ochre too, so text on them and them on white read easily
  (WCAG AA); its element rules only fill in what a module leaves unset.
- The dashboard's tabs show glyphs: a tab may name one ("glyph" in a tool's suite-manifest.json; its "icon"
  emoji stays as the fallback). Glyphs are served at /account/glyphs/.
- The backup console in the same look, its two emoji glyphs.

### Changed
- The tools' icons on the landing page are drawn in Trellis Tools' style - brown and green, round lines -
  instead of emoji: DNA parts with sticky ends (MoClo), a plasmid map (Plasmid Editor), a notebook with a
  leaf (Lab Notebook), a sprouting seed (Seed Bank), a tube (Lab Stocks), a ticked calendar (Booking), a
  key (Dashboard) and an archive box (Backups). Served at /account/icons/; drawn by
  docs/icon/make_tool_icons.py. A tool in tools.json names its icon as "image"; "icon" stays as the fallback.

## [2.14.0] - 2026-10-23

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.15.1 |
| Plasmid Editor | 0.8.1 |
| Lab Notebook | 0.15.1 |
| Seed Bank | 0.5.3 |
| Lab Stocks | 0.5.3 |
| Booking | 0.1.2 |
| Sign-in service | 2.14.0 |
| Backup service | 2.14.0 |

### Changed
- **The suite is called Trellis Tools**: the landing page, sign-in, registration, the dashboard and the
  backup console, and the docs. The landing page says it is made by the Gardiner Lab. The repositories,
  images and the lab certificate authority's name are unchanged (a new authority would have to be
  trusted again on every computer).
- **Its icon**: a DNA double helix as a trellis, with a vine climbing it, in brown and green - in the browser tab,
  on the landing page and on the sign-in page (served at /account/trellis.svg; drawn by docs/icon/make_icon.py).

## [2.13.0] - 2026-10-23

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.15.0 |
| Plasmid Editor | 0.8.0 |
| Lab Notebook | 0.15.0 |
| Seed Bank | 0.5.2 |
| Lab Stocks | 0.5.2 |
| Booking | 0.1.1 |
| Sign-in service | 2.13.0 |
| Backup service | 2.13.0 |

### Added
- **Archiving people who leave.** On the dashboard, Archive (Accounts tab for administrators; a lab's
  members for its lab admin, for someone only in labs they run). The account and its labs are kept, so
  all their work stays where it is - notebook, plasmids, stocks, seeds, parts - for their labs' leads
  and lab admins; they no longer sign in (an open session ends at once), are left out of the tools'
  lists of people, and their bookings ahead are freed. Listed under "Left the lab", with Bring back.
  A lab with archived people cannot be removed. Remove still deletes an account, and now says so.

### Fixed
- Lab leads and lab admins saw a stray "null" on the Labs tab.

## [2.12.0] - 2026-10-23

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.15.0 |
| Plasmid Editor | 0.8.0 |
| Lab Notebook | 0.14.0 |
| Seed Bank | 0.5.1 |
| Lab Stocks | 0.5.1 |
| Booking | 0.1.0 |
| Sign-in service | 2.12.0 |
| Backup service | 2.12.0 |

### Added
- **Booking** (lab-booking 0.1.0), at /booking/: rooms and equipment that lab admins add and share with
  labs and chair groups, booked ahead on a week calendar (today highlighted) or by finding a free slot,
  with the people in each booking; on the dashboard, My bookings and Rooms & equipment. Backed up
  nightly with the rest (booking.db).
- The Lab Notebook (0.14.0) shows each day's bookings on the day, reading the Booking tool's volume, and
  gives every booked day a page.

## [2.11.0] - 2026-10-23

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.15.0 |
| Plasmid Editor | 0.8.0 |
| Lab Notebook | 0.13.0 |
| Seed Bank | 0.5.1 |
| Lab Stocks | 0.5.1 |
| Sign-in service | 2.11.0 |
| Backup service | 2.11.0 |

### Added
- **The dashboard's Hosting tab** (administrators), for the suite at an address of its own: the
  public address (label QR codes open it), whether people may register, and whether they need a
  lab's code - set there instead of in .env, at once and for every tool. And a checklist of how the
  suite stands: the certificate the proxy serves for that address (trusted by every browser, or the
  lab's own; for that name; how long it has left), HSTS, sign-in cookies, registration,
  administrators still on the published default password, and the last backup. See docs/HTTPS.md,
  A public address.
- **Password guessing is limited.** The proxy lets one address try to sign in or register at most 10
  times a minute, with a burst of 10; the sign-in service stops an address after 10 wrong passwords
  for one account, for 15 minutes, without locking the account for anyone else.
- **HSTS on the public address**: browsers reaching the suite there are told to use https only.
- Label QR codes in Lab Stocks and the Seed Bank (0.5.1) open the public address set there.

## [2.10.0] - 2026-10-23

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.15.0 |
| Plasmid Editor | 0.8.0 |
| Lab Notebook | 0.13.0 |
| Seed Bank | 0.5.0 |
| Lab Stocks | 0.5.0 |
| Sign-in service | 2.10.0 |
| Backup service | 2.10.0 |

### Added
- More goes into the Lab Notebook (Lab Notebook 0.13.0): from the Plasmid Editor (0.8.0), a plasmid
  map, a cloning product, a PCR, a designed primer pair and a sequencing read; from the MoClo Library
  Tool (1.15.0), a part, a plasmid and a cassette - each with its pictures and what they show, into a
  day's page. MoClo is told where the notebook is (`NOTEBOOK_URL=/notebook`).
- Ladders of your own for the Plasmid Editor's virtual gel, shared with the chair group.
- Labels for the DYMO LabelWriter 550 on LabTAG labels (Lab Stocks 0.5.0, Seed Bank 0.5.0): the labels
  page shows and prints the labels as the LabTAG label chosen, and downloads a zip of .dymo files for
  DYMO Connect. A select-all tick heads each list.

### Changed
- MoClo: a plasmid's export options come first, in one row.

## [2.9.9] - 2026-10-23

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.7.0 |
| Lab Notebook | 0.12.0 |
| Seed Bank | 0.4.1 |
| Lab Stocks | 0.4.3 |
| Sign-in service | 2.9.9 |
| Backup service | 2.9.9 |

### Added
- A virtual digest goes into the Lab Notebook (Plasmid Editor 0.7.0, Lab Notebook 0.12.0): 📓 Add to
  notebook, under the editor's virtual gel, puts the gel and its fragments into a day's page - today's,
  or a day chosen - as a gel photo with its wells numbered and named, and a table of the fragments with
  a column to tick off the bands seen on the real gel. The editor is told where the notebook is
  (`NOTEBOOK_URL=/notebook`).

## [2.9.8] - 2026-10-23

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.6.2 |
| Lab Notebook | 0.11.0 |
| Seed Bank | 0.4.1 |
| Lab Stocks | 0.4.3 |
| Sign-in service | 2.9.8 |
| Backup service | 2.9.8 |

### Added
- Lab Notebook 0.11.0: pages shared to work on together. A lab member shares a page (or a day), and
  everything under it, with people or labs of their chair group; they find it under "Shared with me",
  change it, add pages under it, and can show it under a page of their own as well - one page in both
  notebooks, so a change shows in both. An open page shows others' saves within half a minute.
  Chair groups are set by an administrator on the dashboard; without one, a page is shared within the
  owner's own labs.

## [2.9.7] - 2026-10-23

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.6.2 |
| Lab Notebook | 0.10.2 |
| Seed Bank | 0.4.1 |
| Lab Stocks | 0.4.3 |
| Sign-in service | 2.9.7 |
| Backup service | 2.9.7 |

### Added
- Plasmid Editor 0.6.2: the sequence a read has that the reference doesn't. Each stretch of a read
  that did not align is listed under its alignment, with where it lies and its bases as the plasmid
  reads them, to copy, copy as FASTA or search with NCBI BLAST; one at either end of the alignment
  can be inserted into the reference where the read leaves it. A read that did not align at all
  shows its whole sequence, to BLAST.

## [2.9.6] - 2026-10-22

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.6.1 |
| Lab Notebook | 0.10.2 |
| Seed Bank | 0.4.1 |
| Lab Stocks | 0.4.3 |
| Sign-in service | 2.9.6 |
| Backup service | 2.9.6 |

### Changed
- Plasmid Editor 0.6.1: sequencing alignments can be read at a glance. Every read is drawn on one
  map of the plasmid, under its features, with a mark at each difference (red mismatch, violet
  insertion, orange deletion; hollow on a low-quality call), the parts of it that did not align
  reaching out from its ends, and below them what the reads cover together and which features no
  read covers completely. A read opens with its verdict in a sentence, each difference names its
  feature and the read's quality there, the alignment's rows are labelled with a coloured strip
  showing where read and reference agree, and the chromatogram scrolls to whichever difference or
  base is chosen.
- `docker-compose.local.yml` also builds Seed Bank and Lab Stocks from local checkouts
  (`SEEDS_SRC`, `STOCKS_SRC`), like the other tools.

### Fixed
- Plasmid Editor 0.6.1: a read's identity ignored the bases it has extra or lacks, so a read with a
  60 bp insertion was reported as "100% identity". It now counts them; whether a read maps still
  rests on the bases that pair up. Existing reads show the new figure after **Re-align all**.

## [2.9.5] - 2026-10-22

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.5.5 |
| Lab Notebook | 0.10.2 |
| Seed Bank | 0.4.1 |
| Lab Stocks | 0.4.3 |
| Sign-in service | 2.9.5 |
| Backup service | 2.9.5 |

### Added
- Plasmid Editor 0.5.5: a sequencing read's alignment shows its own "Read extent" - the read's full
  length, trimmed, aligned and unmatched stretches - so a large insertion or a wrong reference is
  visible even when it isn't stitched into the alignment.

### Fixed
- Plasmid Editor 0.5.5: a read with a large, unexpected insertion only showed the flank either side of
  it that aligned better, with the other flank and the insertion itself silently dropped. Both flanks
  are now found and stitched together, with the insertion held in the alignment as read bases the
  reference does not have.

## [2.9.4] - 2026-10-21

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.5.4 |
| Lab Notebook | 0.10.2 |
| Seed Bank | 0.4.1 |
| Lab Stocks | 0.4.3 |
| Sign-in service | 2.9.4 |
| Backup service | 2.9.4 |

### Added
- Seed Bank 0.4.1: seed lots in eLabJournal, as Lab Stocks copies them there. Above the lists, how
  many of the lab's are sent, waiting, archived in eLab or failed, with Send now; on a lot's page,
  its sample in eLab and how it stands, with sending it now or again.

## [2.9.3] - 2026-10-21

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.5.4 |
| Lab Notebook | 0.10.2 |
| Seed Bank | 0.4.0 |
| Lab Stocks | 0.4.3 |
| Sign-in service | 2.9.3 |
| Backup service | 2.9.3 |

### Changed
- Lab Stocks 0.4.3: bringing samples over from eLab, everyone owning samples there stays listed,
  also when all of theirs are here already (greyed, with nothing to tick).

## [2.9.2] - 2026-10-20

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.5.4 |
| Lab Notebook | 0.10.2 |
| Seed Bank | 0.4.0 |
| Lab Stocks | 0.4.2 |
| Sign-in service | 2.9.2 |
| Backup service | 2.9.2 |

### Changed
- Lab Stocks 0.4.2: everyone in a lab sees the lab's orders, and those of the other labs of its chair
  group (marked with their lab); no other lab sees them. Each lab's own lab admins still order them.

## [2.9.1] - 2026-10-20

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.5.4 |
| Lab Notebook | 0.10.2 |
| Seed Bank | 0.4.0 |
| Lab Stocks | 0.4.1 |
| Sign-in service | 2.9.1 |
| Backup service | 2.9.1 |

### Added
- Plasmid Editor 0.5.4: digests are kept as lanes of the virtual gel for each open tab until it is
  closed, so banding patterns can be compared side by side.
- Lab Stocks 0.4.1: a primer's 5′ and 3′ modifications, given on its order as suppliers want them
  (5′-[6-FAM]GTAAAACGACGGCCAGT[BHQ-1]-3′).

### Fixed
- Plasmid Editor 0.5.4: the virtual gel's ladder sizes and lane names are no longer cut off.

## [2.9.0] - 2026-10-20

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.5.3 |
| Lab Notebook | 0.10.2 |
| Seed Bank | 0.4.0 |
| Lab Stocks | 0.4.0 |
| Sign-in service | 2.9.0 |
| Backup service | 2.9.0 |

### Added
- Lab Stocks 0.4.0:
  - **eLabJournal**: a lab admin connects the lab with *Connect to eLabJournal*, which walks them
    through making a token in eLab, tries it, and lets them choose what is copied, to which of the
    group's own sample types (Glycerol Stock, Plant Material, Plant Seed), and the lab's permit and
    biosafety level. Glycerol stocks, plant material and the Seed Bank's seed lots are then copied
    to eLab one way, into the fields those types have (nothing is added to them), and archived
    there when used up or deleted. Nothing is made twice. Each record's page links to its sample in
    eLab and says how it stands; one archived in eLab can be sent again.
  - **Bring over from eLab**: eLab's glycerol stocks and plant material become records here, and
    its seed samples lines and lots in the Seed Bank, each linked to its sample, which keeps its name.
  - **Plant material** (GL-M): tubes kept for later processing, a box of them at once, linked from
    the notebook.
  - Glycerol stocks: biosafety (permit, biosafety level, host system), insert and hazard, plant and
    yeast markers; a storage location chosen from eLab's storage, or added there, with a place in a box.
  - Labs of a chair group see each other's stocks, read-only.
- Seed Bank 0.4.0: a line's biosafety, stock center and genetics (permit, biosafety level, GMO type,
  gene expression, selection marker, mutation information, construction method, stock center
  collection and number, accession, link).
- Lab Notebook 0.10.2: links to Lab Stocks' plant material.
- Chair groups: an administrator makes them and puts labs in them on the dashboard's Labs tab (each
  lab in one at most); lab leads and lab admins see their lab's.
- `.env.example` and `docker-compose.yml`: optional `ELAB_*` settings, for connecting every lab to
  one eLab by hand (usually each lab connects on the stocks page instead).

### Upgrading
- Lab Stocks, the Seed Bank and the sign-in service add their new tables and columns on starting.
- A test copy of the suite connected to the same eLab group as the live one would change the same
  samples: connect each lab from one installation only.

## [2.8.0] - 2026-10-19

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.5.3 |
| Lab Notebook | 0.10.1 |
| Seed Bank | 0.3.0 |
| Lab Stocks | 0.3.0 |
| Sign-in service | 2.8.0 |
| Backup service | 2.8.0 |

### Added
- Lab Stocks 0.3.0:
  - **Chemicals**: name, CAS number (checked), room, size and safety data sheet, with links to
    SOFOS and Chemwatch, and an Out switch for one that has run out.
  - **Antibodies**: the lab's short code, description, primary/secondary/other, producer, source
    animal, product number and notes about the use.
  - **Orders**, the lab's order list. Anyone in a lab sends an order request, or uses 🛒 Add to
    order on a chemical, primer or antibody (primers can be ticked in their list and added at
    once). A chemical switched to Out is added by itself. The lab's **lab admins** see that lab's
    orders only, with the number waiting on the Orders tab, and mark them ordered and received; a
    stock that had run out is then back in stock. The list downloads as a spreadsheet.
- Lab Notebook 0.10.1: chemicals and antibodies can be linked from notes, like other stocks.

### Changed
- Plasmid Editor 0.5.3: designed primers saved to Lab Stocks name their binding sites after their
  codes, and Simulate PCR lists the primers on the sequence (annotated, and the lab's that bind).
- The landing page describes Lab Stocks' chemicals, antibodies and orders.

## [2.7.1] - 2026-10-19

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.14.1 |
| Plasmid Editor | 0.5.2 |
| Lab Notebook | 0.10.0 |
| Seed Bank | 0.3.0 |
| Lab Stocks | 0.2.0 |
| Sign-in service | 2.7.1 |
| Backup service | 2.7.1 |

### Changed
- MoClo Library Tool 1.14.1: plasmid maps are drawn as the Plasmid Editor draws them. A plasmid's
  window shows its map, and it downloads as PNG or SVG.
- Plasmid Editor 0.5.2: a crowded circular map grows to fit, rather than cutting labels off.

### Fixed
- The Checks workflow gives its proxy check a throwaway certificate, since the real one is made on
  the lab's server (it had failed on every push since https came in 2.6.0).

## [2.7.0] - 2026-10-19

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.1 |
| Plasmid Editor | 0.5.0 |
| Lab Notebook | 0.10.0 |
| Seed Bank | 0.3.0 |
| Lab Stocks | 0.2.0 |
| Sign-in service | 2.7.0 |
| Backup service | 2.7.0 |

### Added
- **Lab admin**, a new role: a lab lead who also adds people to the lab (a new account, or an
  existing one) and takes them out of it, on the dashboard's Labs tab. Only administrators delete
  accounts or change roles.
- **People can belong to several labs**, with a role in each (member, lab lead or lab admin).
  Administrators add and remove labs per person, and set the role in each, on the Accounts tab;
  a lab's lab admin adds people to it and takes them out. Registration still joins one lab.
  - Kept in suite.db's new lab_members table; existing memberships are carried over once. The
    members table keeps each person's first lab, for tools that read only one.

- Plasmid Editor 0.5.0: "Cutting at most [N] time(s)" in the Enzymes panel shows only the enzymes
  that cut that many times or fewer (formerly "Unique cutters only").

### Changed
- **Plasmids are always seen by everyone in their owner's labs**, and by other labs only once their
  owner ticks **Public** in the editor (Plasmid Editor 0.5.0). Public is off for every existing
  plasmid, so after upgrading, plasmids that were visible to other labs no longer are until made
  public. The notebook, Seed Bank and Lab Stocks follow the same rule when linking plasmids.
- Lab Notebook 0.10.0, Seed Bank 0.3.0, Lab Stocks 0.2.0: someone in several labs sees all of them;
  in Seed Bank and Lab Stocks a picker at the top chooses which lab new records go to.

### Removed
- The "In the pipeline" section of the landing page, and tools.json's planned list.

## [2.6.2] - 2026-10-16

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.1 |
| Plasmid Editor | 0.4.3 |
| Lab Notebook | 0.9.0 |
| Seed Bank | 0.2.0 |
| Lab Stocks | 0.1.2 |
| Sign-in service | 2.6.2 |
| Backup service | 2.6.2 |

### Changed
- Lab Stocks 0.1.2: a glycerol stock opens its plasmid in the editor with one click (🧬 Open in the
  Plasmid Editor), and can be linked to its plasmid, or to another, afterwards. A stock whose plasmid
  cannot be opened says why.
- Plasmid Editor 0.4.3: the plasmids open in the editor come first in the Sequencing page's
  reference list.

## [2.6.1] - 2026-10-16

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.1 |
| Plasmid Editor | 0.4.2 |
| Lab Notebook | 0.9.0 |
| Seed Bank | 0.2.0 |
| Lab Stocks | 0.1.1 |
| Sign-in service | 2.6.1 |
| Backup service | 2.6.1 |

### Fixed
- Copy buttons work over plain http as well as https, in every tool: the Plasmid Editor 0.4.2
  (sequences, selections, cloning products, lab codes), the MoClo Library Tool 1.13.1 (the admin
  page and the guide designer) and Lab Stocks 0.1.1 (primers), as on the dashboard in 2.6.0.

## [2.6.0] - 2026-10-16

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.4.1 |
| Lab Notebook | 0.9.0 |
| Seed Bank | 0.2.0 |
| Lab Stocks | 0.1.0 |
| Sign-in service | 2.6.0 |
| Backup service | 2.6.0 |

### Added
- **HTTPS.** The suite is served over https on its port, and plain http to it is sent on to https,
  so bookmarks keep working.
  - `install.sh` makes a certificate authority of the lab's own and a certificate for the machine
    (`scripts/make-certs.sh`, `make certs`), and renews the machine's when its names change or it
    nears its end.
  - Each computer trusts the authority once, without administrator rights, from
    `/lab-suite-ca.crt` (no sign-in needed); see docs/HTTPS.md. A university certificate can be
    used instead.
  - Sign-in cookies are secure by default (`SESSION_COOKIE_SECURE=true`).
  - Copy buttons work: browsers allow copying only on secure pages.
- **Lab Stocks** at `/stocks/`, a new tool in the suite: glycerol stocks (`GL-G-0042`) and primers
  (`GL-O-0007`), numbered per lab.
  - Each glycerol stock is linked to its plasmid in the Plasmid Editor.
  - Primers record their sequence, with length, GC and Tm worked out, and can be searched by any
    piece of it.
  - Storage, labels with QR codes, photos and files, and links from the notebook.
  - A lab's stocks are shared within the lab and hidden from other labs.
  - It has its own volume, `stocks-data`. Backups, the backup console and restores include it.

### Changed
- Plasmid Editor 0.4.1: confirming a plasmid by sequencing can make its glycerol stock in Lab
  Stocks, with the lab's next number; a plasmid's stocks show beside its tags; designed primers are
  saved to the lab's primers with one click, and **Lab primers** finds the lab's primers that bind
  a sequence.
- Lab Notebook 0.9.0 (from 0.4.1; see its changelog):
  - links to Lab Stocks with `@`;
  - export to PDF and Word from any level of the tree, with photos, attached PDFs' pages and files;
  - lab leads share notebooks with labs or people, and protocols are their lab's, shared with other
    labs by their authors (existing protocols become their author's lab's);
  - gel photos with numbered wells, numbered photos of plants, and a markup editor for photos.

### Fixed
- The Copy button for a lab's registration code on the dashboard copies over plain http too.

## [2.5.0] - 2026-10-15

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.5 |
| Lab Notebook | 0.4.1 |
| Seed Bank | 0.2.0 |
| Sign-in service | 2.5.0 |
| Backup service | 2.5.0 |

### Changed
- Seed Bank 0.2.0: every code starts with its lab's own code (GL-S-0042), so no two labs' codes are
  ever the same.
  - Each lab numbers from 1.
  - The lab lead or an admin can choose the lab code before the lab's first record.
- Lab Notebook 0.4.1: seed links read the new codes.

## [2.4.1] - 2026-10-15

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.5 |
| Lab Notebook | 0.4.0 |
| Seed Bank | 0.1.0 |
| Sign-in service | 2.4.1 |
| Backup service | 2.4.1 |

### Fixed
- **Backups could copy secrets to the backup drive.** The configuration archive took the whole suite
  folder minus a few names (`.env`, `*.key`, `*.pem`). Anything else went along to the backup drive
  in every nightly archive:
  - a copy of `.env` (`.env.bak`, a renamed env file);
  - the `pre-install-backup/` snapshots, with every account's password hash and the labs'
    registration codes;
  - caches.

  It now takes a list of named files: the compose files, `nginx/`, `landing/`, `scripts/`, `docs/`,
  `.env.example`, `Makefile`, `install.sh`. Secret-looking files are left out even inside those
  folders. A test runs the real script against a folder full of such files.
- **`make check` tested the wrong thing.**
  - Signed out, every tool page is answered by the proxy's sign-in redirect, so the checks of
    `/login`, `/parts` and `/editor/login` passed even with MoClo or the editor down.
  - It also ignored `SUITE_PORT` in `.env`, so a suite on another port was never the one checked.

  It now reads the port from `.env` (as text, never running it), checks the sign-in gate for
  what it is, and checks each tool behind the proxy at its health route. It also compares each
  tool's running version with the version this release pins.

## [2.4.0] - 2026-10-15

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.5 |
| Lab Notebook | 0.4.0 |
| Seed Bank | 0.1.0 |
| Sign-in service | 2.4.0 |
| Backup service | 2.4.0 |

### Added
- **Seed Bank** at `/seeds/`, a new tool in the suite: plant lines, seed lots and plants, with
  lineage traced plant by plant.
  - Each line records the plasmids it carries, from the Plasmid Editor.
  - Segregation tests, storage locations, phenotypes with photos and 3D scans.
  - Labels with QR codes, and links from the notebook.
  - A lab's stocks are shared within the lab and hidden from other labs.
  - It has its own volume, `seeds-data`. Backups, the backup console and restores include it.
  - `SUITE_PUBLIC_URL` (e.g. `http://UU115629:8080`) sets where label QR codes point, so phones
    can reach them.

### Changed
- Lab Notebook 0.4.0: link seed lots, plants and lines from the Seed Bank with `@`.

## [2.3.0] - 2026-10-15

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.5 |
| Lab Notebook | 0.3.0 |
| Sign-in service | 2.3.0 |
| Backup service | 2.3.0 |

### Changed
- Lab Notebook 0.3.0: photos and attachments on pages and protocols.
  - Any kind of file can be attached: Word, PowerPoint, Excel, PDF and more.
  - Photos show in the page, PDFs open in the browser, and Office files open in their programs.
  - The files are kept in the notebook's database, so backups include them. The database, and so
    each backup, grows with the photos attached.

## [2.2.0] - 2026-10-15

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.5 |
| Lab Notebook | 0.2.0 |
| Sign-in service | 2.2.0 |
| Backup service | 2.2.0 |

### Changed
- Lab Notebook 0.2.0: a 🗑 Deleted view to bring deleted pages and protocols back. Owners restore
  their own, protocol editors their protocols, and administrators anything.

## [2.1.1] - 2026-10-15

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.5 |
| Lab Notebook | 0.1.1 |
| Sign-in service | 2.1.1 |
| Backup service | 2.1.1 |

### Fixed
- **Backups failed after installing 2.1.0.** The backup could not read the Lab Notebook's
  database from its read-only mount, because the notebook kept it in SQLite's WAL mode. A failure
  to copy any one database stops the backup, so nothing was backed up. Lab Notebook 0.1.1 uses the
  ordinary journal, as the other tools do, and converts its database when it starts.

## [2.1.0] - 2026-10-15

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.5 |
| Lab Notebook | 0.1.0 |
| Sign-in service | 2.1.0 |
| Backup service | 2.1.0 |

### Added
- **Lab Notebook** at `/notebook/`, a new tool in the suite: everyone's notebook of days and pages,
  a shared protocol library with active tables, MoClo reactions and plasmid links that open in the
  Plasmid Editor. Its design follows Trilium Notes. Lab leads read their lab's notebooks and
  administrators read all of them. It has its own volume, `notebook-data`, and reads the account
  directory, the editor's plasmids and the labs without changing them.
- Backups, the backup console and restores include the notebook's database.
- `/notebook/health` answers without signing in, like the other tools' health checks.

### Changed
- Plasmid Editor 0.3.5: the "✓ Sequenced" and new "Not sequenced" tags open the plasmid on the
  Sequencing page.

## [2.0.4] - 2026-10-15

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.4 |
| Sign-in service | 2.0.4 |
| Backup service | 2.0.4 |

### Changed
- Plasmid Editor 0.3.4: correct a plasmid to its sequencing read, with
  features and translations moving along; every change to a sequence is kept
  in its history with who made it, and any version can be rolled back to; a
  save over a newer version is held back instead of overwriting it.

## [2.0.3] - 2026-10-15

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.3 |
| Sign-in service | 2.0.3 |
| Backup service | 2.0.3 |

### Changed
- Plasmid Editor 0.3.3: the differences in a sequencing alignment can be
  clicked to go to them, with Previous and Next between them; and judging an
  alignment sufficient needs the glycerol stock the clone is kept as.

## [2.0.2] - 2026-10-14

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.2 |
| Sign-in service | 2.0.2 |
| Backup service | 2.0.2 |

### Changed
- Plasmid Editor 0.3.2: select and copy amino acids on a translation, Find's
  selected match is visible, and the Enzymes panel's Choose… button fits.

### Fixed
- The proxy and the sign-in service reported themselves unhealthy in
  `docker ps` although both worked: their health checks asked `localhost`,
  which in Alpine is the IPv6 address first, where neither listens. They ask
  `127.0.0.1` now.

## [2.0.1] - 2026-10-14

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.1 |
| Sign-in service | 2.0.1 |
| Backup service | 2.0.1 |

### Changed
- Plasmid Editor 0.3.1: the sequences open in the editor are kept, as tabs in
  the Open panel, until signing out (unsaved edits included), keyed by the
  suite's id for the sign-in; and the editor's side panels stay in view while
  the sequence scrolls.

## [2.0.0] - 2026-10-14

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.13.0 |
| Plasmid Editor | 0.3.0 |
| Sign-in service | 2.0.0 |
| Backup service | 2.0.0 |

### Added
- **One sign-in for every tool.** Signing in at `/account/login` signs in to
  MoClo, the Plasmid Editor and the backup console at once, and signing out
  signs out of all of them. A new sign-in service (`lab-suite-portal`) owns the
  session; the proxy asks it who is signed in before each request and tells the
  tool. See "One sign-in" in the README.
- **Nothing is visible before signing in or registering**: the landing page
  and every tool send someone who is not signed in to the sign-in page, and
  back afterwards. Only the tools' health checks stay open.
- **One registration page, one set of lab codes, for every tool**, at
  `/account/register`. Every lab's registration code is generated by the suite,
  and a new lab gets one straight away. Who is in which lab and who leads it
  are kept by the suite, and every tool reads them from there.
- **One dashboard for every control**, at `/account/`: your account and
  password, your MoClo parts and saved constructs, and for administrators the
  labs and their codes, every account (add, remove, set a password, lab and
  role), the MoClo library and backups. Tools add their own tabs through a
  `suite-manifest.json`. The landing page shows who is signed in, with a link to
  it.
- `suite.db`, in a new `suite-data` volume, holds the labs and memberships, and
  is in every backup.
- Each sign-in has its own id, passed to the tools as `X-Suite-Session`, for
  what they keep until signing out (the Plasmid Editor's open tabs).

### Changed
- MoClo's, the editor's and the backup console's own sign-in pages, the
  editor's registration page, MoClo's Dashboard and Admin pages, the editor's
  Admin page and the backup console now send people to the suite's sign-in,
  registration and dashboard.
- Accounts are managed only on the dashboard: MoClo's own user management and
  account settings are switched off inside the suite.
- Changing your password no longer signs you out; it signs out your other
  sessions.
- The labs, codes, memberships and lab leads set on the Plasmid Editor's Admin
  page are brought over when the suite first starts, so codes already handed out
  keep working.
- A new installation starts with the administrator `admin` / `admin123` (set
  `ADMIN_PASSWORD` to start with your own). Signing in with `admin123` opens
  only My account, to choose a new password; no tool, page or administration
  opens until it is changed, and it cannot be chosen again.
- The installer no longer makes up a registration code (`REGISTRATION_CODE`);
  it prints the one the suite generated. `REQUIRE_REGISTRATION_CODE=false` lets
  anyone register without one.
- **Everyone is signed out once** when updating to this release, and signs in
  again on the new page with the same username and password.
- The backup console no longer has a sign-in of its own; an administrator who is
  signed in to the suite goes straight in.
- `docker-compose.local.yml` also builds MoClo from a checkout (`MOCLO_SRC`), and
  the installer does so while a pinned MoClo release is not published yet.

## [1.0.0] - 2026-10-12

First release.

| Component | Version |
| --- | --- |
| MoClo Library Tool | 1.12.0 |
| Plasmid Editor | 0.2.1 |
| Backup service | 1.0.0 |

### Added
- One stack behind one port: a landing page, the MoClo Library Tool at `/`, the
  Plasmid Editor at `/editor/`, and a backup console at `/backup/`, with a
  "Lab tools" link back to the landing page in each tool.
- `install.sh`: one command to install or update. It takes over an existing MoClo
  Library Tool with its users and data (snapshot first, every table checked,
  automatic rollback on failure, `--rollback` afterwards), and replaces MoClo's
  published default admin password.
- One account for every tool, and one registration page for the suite: people
  choose their lab and give that lab's registration code. Labs, codes and the lab
  lead role are managed on the Plasmid Editor's Admin page.
- Nightly verified backups with daily, weekly and monthly retention, to a folder
  or straight to a network drive (SMB), with a console to run, download, upload,
  verify and restore them.

### Fixed
- Redirects from the proxy kept port 80 instead of the suite's port.
- Every backup archive contained all earlier ones, by way of the suite's own
  `backups/` folder in the configuration snapshot.
