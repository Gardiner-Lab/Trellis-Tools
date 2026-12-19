# Trellis Tools

One Docker stack that runs the lab's software behind a single port, with a
landing page that lists the tools:

| Path | Tool | Repository |
| --- | --- | --- |
| `/` | Landing page | this repository |
| `/account/` | Sign-in, registration and labs for every tool | this repository |
| `/` (everything else) | [MoClo Library Tool](https://github.com/Gardiner-Lab/moclo-library-tool) | its own |
| `/editor/` | [Sequence Editor](https://github.com/Gardiner-Lab/plasmid-editor) | its own |
| `/notebook/` | [Lab Notebook](https://github.com/Gardiner-Lab/lab-notebook) | its own |
| `/seeds/` | [Seed Bank](https://github.com/Gardiner-Lab/seed-bank) | its own |
| `/stocks/` | [Lab Stocks](https://github.com/Gardiner-Lab/lab-stocks) | its own |
| `/booking/` | [Booking](https://github.com/Gardiner-Lab/lab-booking) | its own |
| `/map/` | [Lab Map](https://github.com/Gardiner-Lab/lab-map): each lab's floor plan, its fridges, freezers and equipment linked to Lab Stocks and Booking | its own |
| `/genome/` | [Genome Browser](https://github.com/Gardiner-Lab/genome-browser) | its own |
| `/terminal/` | [HPC Terminal](https://github.com/Gardiner-Lab/hpc-terminal): a terminal on the lab's HPC machines over SSH, whose sessions keep running with the browser closed | its own |
| none (inside only) | File converter: LibreOffice, so Word, PowerPoint and Excel attachments open in the browser as PDFs | [Gotenberg](https://gotenberg.dev) |

Each tool keeps its own published image and updates independently — nothing is
copied into this repository. The file converter has no page of its own: only
the notebook, the Seed Bank and Lab Stocks reach it, on an internal network with
no way out to the internet, so attachments never leave the server. It uses
about 370 MiB of memory. The two share a data volume so a plasmid edited in
the Sequence Editor is updated in the MoClo tool as well.

## Installing

You need Docker with the compose plugin. On the server:

```bash
git clone https://github.com/Gardiner-Lab/Trellis-Tools.git
cd Trellis-Tools
./install.sh
```

No git? Download `Trellis-Tools-<version>.tar.gz` from the
[latest release](https://github.com/Gardiner-Lab/Trellis-Tools/releases/latest),
unpack it, and run `./install.sh` inside.

It shows what it is about to do, asks once, and finishes with the address to
open and, on a new installation, an administrator password. Running it again
later updates the suite in place. On Windows, run it from Git Bash or WSL.

### Already running the MoClo Library Tool?

Run the same `./install.sh` on the machine where MoClo runs. It finds the
MoClo container and moves its users and data into the suite:

1. It saves a snapshot of MoClo's data in `pre-install-backup/`.
2. It stops the MoClo container and renames it `moclo-library-tool-retired-…`.
   It is **not deleted**, and its data is only ever read.
3. It copies the accounts, plasmids, parts and MoClo's own backups into the
   suite, then checks every table: integrity, and the same number of rows as
   before.
4. It starts the suite on **the port MoClo used**, so bookmarks keep working,
   and with MoClo's secret key, so nobody is even signed out. Everyone signs in
   to both tools with their usual username and password.

If any step fails, the old MoClo is started again exactly as it was. Once the
suite is running, `./install.sh --rollback` still goes back to the old MoClo
(anything done in the suite since is not carried back). When you are happy,
remove the old container with the `docker rm` command the installer prints.

A new installation starts with the administrator `admin` / `admin123`, as
MoClo does. Because that password is published and one sign-in opens every
tool (the backup console included), signing in with it opens only *My account*,
to choose a new password; nothing else opens until that is done. The same goes
for a MoClo taken over whose `admin` still has it. Set `ADMIN_PASSWORD` in
`.env` before installing to start with your own password instead.

| Option | Use |
| --- | --- |
| `--from-moclo NAME` | Which MoClo to take over, if there are several: a container, a Docker volume, or a folder holding `moclo.db` (for MoClo run without Docker) |
| `--port N` | Serve the suite on another port |
| `--fresh` | Ignore any existing MoClo and start empty |
| `--yes` | Do not ask |
| `--rollback` | Go back to the MoClo that was taken over |

If an image a release needs has not been published (only while developing),
the installer builds it from source, the editor from a checkout at
`../plasmid-editor`, and says so.

### By hand

`install.sh` only automates this. Without it:

```bash
cp .env.example .env      # fill in SECRET_KEY, MOCLO_SECRET_KEY, ADMIN_PASSWORD
./scripts/make-certs.sh   # the https certificates (install.sh does this itself)
docker compose up -d
```

Then open `https://your-server:8080`. Change the port with `SUITE_PORT`. Each
computer trusts the lab's certificate once; see [HTTPS](#https).

### Building from source

To run the editor and the backup service from source rather than their
published images, for testing a change:

```bash
SECRET_KEY=dev MOCLO_SECRET_KEY=dev \
  docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
```

`EDITOR_SRC` points at the checkout (default `../plasmid-editor`).

### Updating

```bash
git pull
./install.sh
```

Each release of this repository pins versions of MoClo, the Sequence Editor and
the backup service that were tested together (see `CHANGELOG.md`), so an update
always moves to a known-good combination; nothing changes until you update.
Data lives in the `moclo-data` and `editor-data` volumes and survives updates.

To try a newer release of one tool before the suite catches up, set
`MOCLO_VERSION` or `EDITOR_VERSION` in `.env` and run `./install.sh` again.

## Releasing

Three repositories, under the Gardiner-Lab organisation on GitHub:

| Repository | Publishes |
| --- | --- |
| [moclo-library-tool](https://github.com/Gardiner-Lab/moclo-library-tool) | `ghcr.io/gardiner-lab/moclo-library-tool` |
| [plasmid-editor](https://github.com/Gardiner-Lab/plasmid-editor) | `ghcr.io/gardiner-lab/plasmid-editor` |
| Trellis-Tools (this one) | `ghcr.io/gardiner-lab/lab-suite-backup`, and the release people install |

Each tool releases on its own: pushing a `vX.Y.Z` tag in its repository tests it
and publishes its image. People get it through a suite release:

1. Update the pinned version in `docker-compose.yml` (`MOCLO_VERSION`,
   `EDITOR_VERSION`), and `SUITE_VERSION` to the new suite version.
2. Test the combination (`./install.sh` on a test machine), add a section to
   `CHANGELOG.md`, commit.
3. `git tag v1.0.1 && git push origin main v1.0.1`. The release workflow checks
   the versions, publishes the backup image, and creates the GitHub release.

## How the routing works

The MoClo Library Tool writes absolute links (`href="/parts"`,
`fetch('/api/backbones')`). Serving it under a sub-path such as `/moclo/` would
break those links unless the proxy rewrote its HTML and JavaScript, which is
fragile and would need rechecking after every MoClo release.

So MoClo keeps the whole root namespace and is left completely untouched. Every
other tool is carved out under its own prefix and is told what that prefix is,
so it generates its own links correctly:

```nginx
location = /        -> landing page (static)
location /account/  -> sign-in, registration and labs
location /editor/   -> Sequence Editor   (URL_PREFIX=/editor)
location /notebook/ -> Lab Notebook     (URL_PREFIX=/notebook)
location /seeds/    -> Seed Bank        (URL_PREFIX=/seeds)
location /stocks/   -> Lab Stocks       (URL_PREFIX=/stocks)
location /booking/  -> Booking          (URL_PREFIX=/booking)
location /map/      -> Lab Map          (URL_PREFIX=/map)
location /genome/   -> Genome Browser   (URL_PREFIX=/genome, prefix stripped)
location /terminal/ -> HPC Terminal     (URL_PREFIX=/terminal, prefix stripped; websocket)
location /          -> MoClo            (catch-all)
```

The landing page is served as static files by the proxy that is routing anyway,
rather than by a web framework. A fourth Python process to serve one HTML page
would cost about 40 MiB for nothing.

Measured idle memory for the stack is roughly **166 MiB**: MoClo 58,
Sequence Editor 61, sign-in service 30, nginx 17.

### One sign-in

People sign in once, at `/account/login`, and are signed in to every tool. The
sign-in service (`portal/`) owns the only session. Before every request to a
tool, nginx asks it who is signed in (`auth_request`) and passes the answer on
as an `X-Suite-User` header; the header is always set by the proxy, so a
browser cannot supply its own. Each tool runs with `SUITE_AUTH=proxy` and takes
that header as the person's identity instead of signing anyone in itself, so
signing out at `/account/logout` signs out of everything.

**Nothing is visible before signing in.** The landing page and every tool,
including any added later, are behind the sign-in: someone not signed in who
opens any of them is sent to the sign-in page (with a link to register) and
returns to that page afterwards, and a script calling a tool's API gets a 401.
Only the sign-in and registration pages and the tools' `/health` checks are
open, the last for monitoring. The sign-in service keeps that list
(`PUBLIC_PATHS` in `portal/portal.py`). If the sign-in service is down,
everything behind it answers 500 rather than let anyone in.

Accounts still live in MoClo's `users` table, the suite's directory. The
service adds accounts to it at registration and changes who is an
administrator, and nothing else. A deleted account, or a changed password, ends
that person's sessions at their next request (changing your own password signs
you out too: sign in again with the new one).

### Registration and labs

New members register at `/account/register`: they choose their lab, give that
lab's registration code, and are signed in to every tool. Every lab has its own
code, generated by the suite: the first lab (`DEFAULT_LAB_SOURCE`) gets one on
installation, and every lab added later gets one at once. The installer prints
the first.

On the dashboard's **Labs** tab, administrators add, rename and remove labs,
give a lab a new code (the old one stops working at once) or close it to new
members. Lab leads see their own lab, its code to hand out, and its members.

All of this is kept in `suite.db` (the `suite-data` volume), which the tools
read: the Sequence Editor takes each person's lab and lab-lead role from it.
Administrator status stays in the account directory, where MoClo reads it too.

### ORCID and ROR

Outside the suite a researcher is known by their [ORCID iD](https://orcid.org)
and an institution by its [ROR id](https://ror.org). Exports, repository
deposits and sample identifiers name people and institutions by them, so the
suite records both:

- **ORCID iD.** Everyone gives their own under **My account**; an administrator
  can set or remove anyone's on the **Accounts** tab. No two accounts hold the
  same one, and a shared teaching account has none.
- **ROR id of the institution.** An administrator sets it once, on the
  **Hosting** tab; it counts for every lab.
- **A lab's own ROR id**, for a lab that belongs to another institution: set on
  the **Labs** tab by that lab's lab admin or an administrator, as its
  registration code is. It counts for that lab instead of the installation's.

All three are typed in and checked for their form and check digits only
(`portal/identifiers.py`). Nobody signs in at ORCID, and the suite looks
nothing up outside: an id that is accepted is well formed, not proven to be
that person's or that institution's.

They are kept in `suite.db`, for the tools to read:

| What | Where in `suite.db` | Form |
| --- | --- | --- |
| A person's ORCID iD | `people.orcid`, by `people.username` (spelled as in the account directory); no row, or `NULL`, for none. `set_by` and `set_at` say who typed it and when | `0000-0002-1825-0097` (put `https://orcid.org/` in front for the link) |
| The institution's ROR id | `settings.value` where `key = 'hosting.ror'`; no row for none | `https://ror.org/04pp8hn57` |
| A lab's own ROR id | `labs.ror`; `NULL` for most labs | `https://ror.org/04pp8hn57` |

The ROR id that counts for a lab is its own, else the installation's:

```sql
SELECT COALESCE(labs.ror, (SELECT value FROM settings WHERE key = 'hosting.ror'))
FROM labs WHERE id = ?;

SELECT orcid FROM people WHERE username = ?;
```

A `suite.db` from before this release has no `people` table and no `labs.ror`
column until the sign-in service has started once, so a tool reading them
treats a missing table or column as "none". The dashboard's own JSON carries
them too: `orcid` for the person in `/account/api/session`, and `orcid` per
person and `ror` and `effective_ror` per lab in `/account/api/admin/overview`.

### What an administrator may do

An administrator manages accounts and access: they make and remove accounts,
set passwords, make labs and chair groups, and say who is in which lab. They do
**not** see any lab's work for being an administrator, in any tool: not
notebooks, sequences, parts, stocks, seeds, genomes, bookings or maps, and not
the report of someone's work (that is for their labs' leads and lab admins).
Inside the tools an administrator is an ordinary account, with the role they
have in each lab they are actually in; settings that used to be theirs in a
tool (the MoClo library, gel ladders, suite reference genomes, rooms, floor
plans) are a lab admin's.

Three things keep it that way:

- A password someone else chose - an administrator's reset, or an account a lab
  admin or administrator made - signs its owner in **once**, to choose their
  own; nothing else opens until they have.
- An administrator does not add themselves to a lab that has people in it, or
  raise their own role in one: its lab admin does.
- Every change to anyone's access is kept in the **Access log** tab: the people
  concerned see what concerns them, a lab admin what concerns their labs, an
  administrator all of it. It holds no lab data.

Downloading a backup, or sending backups somewhere else, would hand over every
lab's data, so the backup console leaves both off unless the server's operator
sets `BACKUP_OPERATOR=1` in `.env` (see Backups).

### The dashboard

Every control for every tool is on one dashboard, at `/account/` (linked from
the landing page and from each tool's navigation). Each tool's own Dashboard
and Admin pages, and the backup console, send people there.

| Tab | Who sees it | From |
| --- | --- | --- |
| My account: lab, role, name shown, ORCID iD, change password | everyone | the suite |
| My parts, Saved constructs | everyone | MoClo |
| My jobs: your own analyses and uploads, with progress bars (each member sees only theirs) | everyone | the Genome Browser |
| Labs: codes, each lab's institution (ROR id), and a lead's own members | administrators, lab leads | the suite |
| Accounts: add, remove, set a password, lab and role, ORCID iD | administrators | the suite |
| Access log: who changed whose access | administrators, lab admins | the suite |
| MoClo library: parts, backbones, plasmids of their labs | lab admins | MoClo |
| Backups | administrators | the backup console |

A tool's own tabs go by the person's role in their labs: an administrator sees
them only where they are lab lead or lab admin.

The suite's own tabs are built in. A tool adds tabs by listing them in a
`suite-manifest.json`, named by its entry in `landing/tools.json` (`"manifest"`):

```json
{ "tabs": [ { "id": "moclo-library", "title": "MoClo library", "icon": "🧬",
              "section": "admin", "roles": ["lab_admin"],
              "src": "/admin?embed=1&tab=parts" } ] }
```

`section` is `me` or `admin`; `roles` (admin, lab_lead, member) limits who sees
the tab, and absent means everyone. The tab shows the tool's page at `src`
inside the dashboard, so `?embed=1` should leave out the tool's own navigation.
Hiding a tab is for tidiness: each tool still checks who may do what.

Accounts are managed only here. Inside the suite, MoClo's own user management
and account settings are switched off, so an account cannot be renamed in one
tool and lost in the others.

### Session cookies

The sign-in service's cookie is `lab_suite_session`. Besides it, both tools are
Flask applications on one hostname, so they would otherwise both
set a cookie named `session` at path `/` and overwrite each other's login. The
editor uses its own cookie name, scoped to its prefix, so the two logins
coexist. Any further Flask tool added here must do the same.

## Importing into the Lab Notebook

The [Lab Notebook](https://github.com/Gardiner-Lab/lab-notebook#importing) (0.44.0 and later) takes in
notes from other programs, and protocols from eLabJournal. Its README has the details.

**Notes from another program.** The notebook takes files you exported yourself. It never connects to the
other program.
1. Export the notes. For Apple Notes, use Markdown or HTML, for example with an app such as Exporter,
   which keeps the folders. For Evernote, use File › Export Notes, which gives `.enex` files. For Obsidian,
   Bear, Joplin and the like, use their Markdown export or the folder of notes.
2. Open the page the notes should go under, and choose **⋯ › ⤒ Import notes here…**
3. Choose a whole folder, or loose `.md`, `.html`, `.txt` or `.enex` files, or a `.zip`.

Each note becomes a page and each folder a folder, with pictures, attachments and tables kept. Everything
goes into one new folder, so deleting that folder undoes an import you don't want. One upload can be at
most 128 MB.

**Protocols from eLabJournal.**
1. A lab admin connects the lab to eLabJournal once, in Lab Stocks (Connect to eLabJournal). The notebook
   reads that connection from Lab Stocks' volume, which `docker-compose.yml` mounts into it read-only, so
   there is nothing to set up in the notebook.
2. In the notebook's protocol library, open any protocol or folder and choose
   **⋯ › ⤒ Import protocols from eLabJournal…**
3. Tick the protocols you want, up to 150 at a time, and click **Import**.

Each protocol goes into the lab's library under **eLabJournal › its eLab category**, as a one-off copy
that is not kept in step with eLab. Ticking one already imported updates that copy, and its history keeps
the earlier version. The notebook only reads from eLab and never writes to it. Any member of a lab can
import into its library.

## Adding a tool

Three steps, no rebuild of the landing page:

1. **A service** in `docker-compose.yml` — do not publish a host port, just
   `expose` it, so the proxy is the only way in.
2. **A location block** in `nginx/default.conf`, copied from the `/editor/` one,
   placed *above* the catch-all. Give the tool its prefix through its own
   configuration so it writes correct links. Every request through it already
   carries the signed-in user in `X-Suite-User` (empty when nobody is); the tool
   should take that as its identity, and send people to `/account/login?next=…`
   to sign in, rather than keep a sign-in of its own.
3. **An entry** in `landing/tools.json`, with `"manifest"` if it adds tabs to
   the dashboard (see "The dashboard" above):

```json
{
  "id": "primers",
  "name": "Primer database",
  "icon": "🧪",
  "colour": "#a855f7",
  "href": "/primers/",
  "summary": "What it is for, in a sentence.",
  "points": ["A highlight", "Another"],
  "health": "/primers/health",
  "manifest": "/primers/suite-manifest.json"
}
```

`tools.json` is read by the browser at load time, so `docker compose restart proxy`
is enough to pick up a change — and the `health` endpoint drives the live
running/unavailable dot on each card.

Anything listed under `planned` is shown as a greyed-out card, which is a
convenient way to signal what is coming.

## Add-ons

A tool runs inside the suite; an add-on runs on someone's own computer, inside
another program, and sends what it made there into their notebook (the Trellis
Cam desktop app, and a Zotero plugin). The suite's add-ons are in
`portal/addons.json`; each person sees them, and the computers they have
connected, on the dashboard's **Add-ons** tab, where administrators also choose
which ones the lab may use.

Connecting a computer needs no password in the program:

1. The program asks for a code: `POST /account/api/addons/pair/start` with
   `{"addon": "trellis-cam", "device": "<computer name>"}`. It gets a secret
   of its own (`pairing`), a code such as `KX4Q-7MZP` to show, and
   `connect_url`, to open in the browser.
2. The person, signed in, checks the code and the computer's name at
   `/account/addons/connect?code=…` and connects it (or refuses it).
3. The program asks every few seconds, `POST /account/api/addons/pair/poll`
   with `{"pairing": …}`: 202 while waiting, then 200 with its token, once.

It then sends `Authorization: Bearer <token>` to the notebook's add-on routes
(`/notebook/api/addons/…`, see the Lab Notebook's README). The sign-in check
accepts a token for exactly the methods and paths its scope names
(`SCOPE_ROUTES` in `portal/addons.py`) and nowhere else, and tells the tool
which add-on is calling in `X-Suite-Addon`. Only a hash of each token is
kept. A token stops working when its computer is disconnected, the add-on is
turned off, the person's password changes, or their account is archived or
removed. An add-on that needs a new scope gets it in `SCOPE_ROUTES` and in its
`addons.json` entry, and its tool adds the routes.

### Zotero

The Zotero plugin is in `portal/plugins/zotero/` (Zotero 7 and later). The
suite hands it out itself: the Zotero card on the Add-ons tab has the steps and
a **Download the plugin** button (`/account/addons/zotero/download`, packed as
an `.xpi` when asked for). In Zotero: Tools, Plugins, the gear menu, Install
Plugin From File…; then Zotero's settings, **Trellis notebook**, the
suite's address and Connect. Right-click references and choose **Send to
Trellis notebook…** (or **…with my notes**): pick today's page or one of your
pages, add a line about why if you like. Each reference goes formatted in the
person's Quick Copy style (Zotero settings: Export), with its DOI or URL as a
link, their notes on it if they chose so, and all of them as CSL-JSON
(`references-<author>-<year>.json`) for any reference manager. Zotero talks only to the suite,
from the person's computer, so the suite needs no way out to zotero.org. The
lab's certificate must be installed on the computer (Zotero trusts the
computer's certificates). Its key is in Zotero's password store, encrypted
with the computer's key store.

**Cite while you write** (plugin 0.2.0): the notebook's **Cite** button, in its
formatting bar, searches the library from the page as Word's Zotero button does.
The page asks Zotero's own web server on the person's computer
(`http://127.0.0.1:23119/trellis/search` and `/trellis/cite`); the plugin answers
only the page of the suite it is connected to (its `Origin`), and only reads. The
citation, "(Smith et al. 2024)", goes in the text as `<span class="cite"
data-cite="1-ABCD2345">`, and the page keeps a References box at its foot. Chrome,
Edge and Firefox let a secure page reach 127.0.0.1; Safari does not, and the
button says so there.

Tests: `node --test tests/zotero_plugin.test.cjs` (the parts that need no
Zotero), `portal/test_addons.py` (the download), and
`tests/zotero-real/run.sh <suite> <lab CA>`, which runs the plugin in a real
Zotero with a throwaway profile and data folder (menu, settings pane,
connecting, formatting, sending, and the Cite button's answers; a Zotero window
opens while it runs). With `TRELLIS_TEST_BROWSER=1` it waits while connected, so
a browser test can use the Cite button against that Zotero.

## A teaching demo

`make demo` makes a demo chair group with two labs and two shared accounts
(`demo` / `demo-partner`, password `trellis-demo`) and fills them with one
connected piece of work in every tool, for people learning how things work.
`make demo-reset` sets it back before a class. See [demo/README.md](demo/README.md).

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | — | **Required.** Signs Sequence Editor sessions. |
| `MOCLO_SECRET_KEY` | — | **Required.** Signs MoClo sessions. Use a different value. |
| `SUITE_SECRET_KEY` | `SECRET_KEY` | Signs the suite's sign-in, which every tool trusts. |
| `SUITE_PORT` | `8080` | Host port for the whole suite, over https. |
| `SUITE_HOSTNAMES` | — | More names or addresses for the https certificate, comma-separated. |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | `admin` / — | The first administrator's password. Empty: `admin123`, which must be changed at the first sign-in. |
| `ALLOW_REGISTRATION` | `true` | Set `false` to close registration. |
| `REQUIRE_REGISTRATION_CODE` | `true` | Set `false` to let anyone register without a lab's code. |
| `DEFAULT_LAB_SOURCE` | — | The first lab, created with its own code on a new installation. |
| `SESSION_COOKIE_SECURE` | `true` | Sign-in cookies only over https. |

## HTTPS

The suite is served over https on `SUITE_PORT`; plain http to it is sent on to
https. Its certificate is signed by a certificate authority of the lab's own,
made by `install.sh` (`scripts/make-certs.sh`). Each computer trusts that
authority once, from `https://your-server:8080/lab-suite-ca.crt`; after that
browsers show no warning, and copy buttons and the like work everywhere.
A certificate from the university can be used instead. See
[docs/HTTPS.md](docs/HTTPS.md).

## Backups

The stack backs itself up to a network drive every night: all three databases
via SQLite's online backup, plus the stack's configuration, verified and
checksummed, with daily/weekly/monthly retention.

Most of it is done from the **backup console**, reachable from the landing page
or at `/backup/`: choose where backups go, run one now, download or upload an
archive, and restore. Only administrators get in. Downloading an archive and
changing where backups go are off unless `BACKUP_OPERATOR=1` is set in `.env`:
either would hand every lab's data to whoever does it. Turn it on for a move or
a new backup drive, and off again afterwards.

To back up to a Windows file server or NAS, choose **Network drive** there and
give the share's path, a username and a password. The share is reached directly
over SMB, so nothing needs mounting on the server and nothing is kept inside
Docker.

Moving to a new machine is download-then-upload (with `BACKUP_OPERATOR=1`): take a backup, download the
archive, install the stack elsewhere, upload it in that console and restore.

```bash
make backup-init     # once, for a drive mounted on the server (not needed for a network drive set in the console)
make backup-check    # is it working?
make restore         # put the latest backup back
```

Full setup, monitoring and restore instructions are in
[docs/BACKUP.md](docs/BACKUP.md). The backup container reports itself
`unhealthy` in `docker ps` if a run fails or none has succeeded in 36 hours, and
can POST to a webhook on failure.
