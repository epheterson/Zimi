# Operations

Running Zimi as a service: resolving configuration, backing it up, air-gapping it, monitoring it, updating it, and deploying it.

## How it works

**Configuration & the config file.** Precedence is **CLI flag > environment > config file > built-in default**. The file sits *below* the environment on purpose — adding one can never change how a running deployment behaves. `zimi config` prints every resolved value and its provenance (secrets masked), which is the report to paste into a bug thread. The config file is JSON, located via `--config`, then `ZIMI_CONFIG`, then `<data-dir>/zimi.json` if present. It can carry settings that have no CLI flag (`manage`, `manage_user`, `manage_password`, `api_token`, `offline`, `hot_zims`, `index_throttle`, `create_root`, `extra_zim_dirs` (folders another program owns, read in place; see [Project NOMAD](../integrations/project-nomad.md)), the `sso_*` keys); a file-sourced value is published into the matching environment variable at startup, so one file can describe a whole instance with no click-through setup.

**Backup & restore.** `zimi backup [file]` writes a full-server backup bundle (users, access policy, settings, collections) to JSON (default `./zimi-backup-<date>.json`). `zimi restore <file>` applies a bundle, merging by default; `--overwrite` replaces matching state wholesale. This backs up *state*, not ZIM content — the `.zim` files are your other backup.

**Air-gap (`ZIMI_OFFLINE`).** `ZIMI_OFFLINE=1` is the single air-gap switch: no BitTorrent engine, no DHT, no NAT probe, no catalog fetch, no download from the internet (a download from a Nearby peer on the LAN still works), no capture, no update check of any kind, no satellite data for the Almanac's 3D Earth. That last one is off by default even online: **Satellite data from the internet** is Ask first, so Zimi contacts CelesTrak only when an admin presses Get fresh data (Automatically and Never are the other choices; see [Almanac & space](reading.md#almanac--space)). Nearby's link-local mDNS discovery, when Nearby is on, deliberately stays on (sharing between two Zimis on an isolated LAN is the point; `ZIMI_NEARBY=off` turns it off too). Every destination, and its own switch, is in [What Zimi fetches from the internet](#what-zimi-fetches-from-the-internet). `ZIMI_OFFLINE=1` outranks everything, including an explicit `ZIMI_BT=on` and any update delay. `scripts/make-airgap-bundle.sh` builds a self-contained bundle (Zimi + every dependency as wheels, the deploy manifests, optionally a `docker save`d image and the ZIM files, `install.sh`, `SHA256SUMS`); carry it over and `install.sh` there — the install is `pip install --no-index` and touches no network. Name the target with `--target` (`linux-x86_64` / `linux-arm64` / `macos-arm64` / `macos-x86_64` / `windows-x86_64`) and `--python-version`, because wheels are platform-specific.

**Monitoring.** `GET /health` is liveness + build info (allow-filtered, reachable even in `private` mode). `GET /metrics` is Prometheus text exposition (version 0.0.4: HELP/TYPE once per family, counters `_total`, latency as a summary's `_sum`/`_count`) — **admin-gated**, so a scrape target needs the manage credential. The same snapshot is also a field of the admin-only `/manage/stats` JSON the SPA reads.

**Self-update.** **Check for updates** in Server settings decides whether Zimi looks at all: **Automatically** (the default) asks GitHub when an admin opens Server settings, at most once a day, and lets the desktop app's own updater run; **Ask first** looks only when an admin presses Check now, and the desktop updater does not start; **Never** looks for nothing. `ZIMI_UPDATE_CHECK` (`ask`, `auto`, `never`) wins over the saved choice. An optional **delay** defers adopting a release by N days (choices 0/1/3/7/14/30, max 365) so you can let a release soak. `ZIMI_OFFLINE=1` performs no update check regardless. This is Zimi-build updating; ZIM *content* updates are in [Library & catalog](getting-and-sharing.md).

**Rootless Podman.** The same image runs under Podman with two flags Docker never needed:

```bash
mkdir -p zims zimi-config
podman run -d --name zimi --network host \
  --userns=keep-id:uid=1000,gid=1000 \
  -v ./zims:/zims:Z -v ./zimi-config:/config:Z \
  docker.io/epheterson/zimi
```

`--userns=keep-id:uid=1000,gid=1000` maps the image's user to you, so the ZIMs Zimi downloads into `./zims` are yours to read and delete. `:Z` is the SELinux label Fedora and RHEL need on a bind mount, harmless elsewhere. To start it at boot, install [packaging/deploy/podman/zimi.container](../../packaging/deploy/podman/zimi.container) under `~/.config/containers/systemd/` (a Quadlet unit), then `systemctl --user daemon-reload && systemctl --user start zimi`.

**As a service, after a pip install.** `zimi serve` runs in the foreground on purpose, so the system starts it, restarts it and keeps its log. On Linux, the systemd unit that ships with Zimi runs it at boot as its own `zimi` user: `zimi service print` shows it (the steps are in its header) and `sudo /var/lib/zimi/venv/bin/zimi service install` writes it to /etc/systemd/system, running the Python of the venv that installs it. systemd makes /var/lib/zimi/zims for your ZIM files, state files are 0640 and credentials 0600, and `journalctl -u zimi` shows its log. On a Raspberry Pi serving a school this is the whole setup. Without systemd (a USB disk carried between machines), `zimi serve -d` runs in the background the way `kiwix-serve -d` does, with `zimi.pid` and `zimi.log` in the data directory.

**Deploy manifests.** `packaging/deploy/` ships `docker-compose.yml`, `kubernetes.yaml`, a Podman Quadlet unit and a `README.md` covering host/bridge networking and air-gap. See also [Networking & deployment modes](../deployment-networking.md).

**Native desktop window.** `zimi desktop` starts the server and opens it in a native window instead of a browser tab (`zimi serve --ui` does the same thing). It needs pywebview: `pip install 'zimi[desktop]'`; the packaged macOS, Windows and Linux desktop builds bundle it. On Linux the window is WebKitGTK, taken from the distro (`libwebkit2gtk-4.1-0` or 4.0, and `python3-gi` for a pip install); a machine without it gets the same app in the system browser, which `zimi desktop --browser` or `ZIMI_DESKTOP_BROWSER=1` asks for outright. Zimi sets `WEBKIT_DISABLE_DMABUF_RENDERER=1` and `WEBKIT_DISABLE_COMPOSITING_MODE=1` unless you set them, because WebKitGTK's GPU path draws a black window on some drivers. Everything else about the instance is identical: same library, same config, same port.

## What Zimi fetches from the internet

Everything Zimi can reach beyond this machine, one row per destination. Server settings lists the same rows under **What Zimi fetches from the internet**, each with its state right now (on its own, when asked, off) and a link to its switch. `ZIMI_OFFLINE=1` turns every row off but Nearby, which never leaves the local network.

| Destination | What | When | What it sends | Switch |
| --- | --- | --- | --- | --- |
| `library.kiwix.org` | The Kiwix catalog (OPDS) and its icons | The update check (Settings' ZIM updates line, Check for updates) and the 12-hour upkeep, which runs while Auto-update or Mirror is on or for a week after someone browsed the catalog: conditional requests, at most once a day. Opening the catalog, the Library or a map's "map of here" list reads the copy kept and fetches nothing. Icons come from the shipped snapshot, else through `/manage/thumb`, cached. | Zimi's user agent (its version) | `ZIMI_OFFLINE`; the shipped snapshot answers |
| `opds.community.library.kiwix.org` | The Kiwix community catalog (OPDS): ZIMs made by anyone, listed beside the Kiwix ones and marked Community | The update check and the upkeep only, never a catalog open: one conditional request (ETag) at most once a day, and a failure waits an hour, then two, up to a day. A copy ships in the package. | Zimi's user agent (its version) | `ZIMI_OFFLINE`; the copy on disk, else the shipped one, answers |
| `download.kiwix.org` and the mirrors its metalink names (`dumps.wikimedia.org` among them) | ZIM files; `.torrent` files for BitTorrent | A download or update someone starts; downloads in flight resume after a restart; Auto-update on its schedule (off by default). With BitTorrent on, the upkeep fetches one `.torrent` per installed ZIM that has none recorded, once. | Range requests for the file | Auto-update (Library settings); `ZIMI_OFFLINE` refuses them |
| BitTorrent peers, trackers and the DHT | Pieces of a ZIM, both ways | While a ZIM downloads over BitTorrent or seeds. The engine starts at boot only when it has work: seeds someone kept, torrents it was running, or Mirror mode. An idle Zimi joins no swarm. UPnP/NAT-PMP talk to the router, on this network. | This machine's address and BitTorrent port, the info-hashes it wants or has | Sharing: BitTorrent, Seeding, UPnP; `ZIMI_BT=off`; `ZIMI_OFFLINE` |
| `portcheck.transmissionbt.com` | Whether peers can reach the BitTorrent port | While BitTorrent is on, when an admin opens the sharing settings (Server settings) or presses recheck beside the port. Never at startup or in the background. | The port number (and so the address) | Don't open the sharing settings; BitTorrent off; `ZIMI_OFFLINE` |
| `api.github.com` | Whether a newer Zimi is out | **Check for updates**: Automatically (default), when an admin opens Server settings, at most daily; Ask first, only on Check now; Never. | Zimi's version in the user agent | Server settings: Check for updates; `ZIMI_UPDATE_CHECK`; `ZIMI_OFFLINE` |
| `raw.githubusercontent.com` | The desktop app's updater feed (Sparkle on macOS, WinSparkle on Windows) | At launch and on the updater's schedule, only under Automatically. macOS asks the person first on the second launch. | The app's version | The same setting; `auto_update_check: false` in the desktop config; `ZIMI_OFFLINE` |
| `celestrak.org`, `planet4589.org` | ISS and GPS orbits and the satellite catalogue (CelesTrak) and every orbital launch ever tried (Jonathan McDowell's GCAT) for the Almanac's 3D Earth | **Satellite data from the internet**: Ask first (default), only on Get fresh data; Automatically, while the Earth view is open with data over six hours old; Never. | Zimi's user agent | The Earth view's gear (the Almanac); `ZIMI_SATELLITE_UPDATES`; `ZIMI_OFFLINE` |
| `huggingface.co`, `github.com` | Voices for the Dictionary's Say: Piper voices from Hugging Face, Kokoro from GitHub, each fetched once into the data folder | **Voice downloads**: Ask first (default), only when an admin asks; Automatically, a language's voice the first time a word in it is said; Never. | Zimi's user agent | Server settings: Voices; `ZIMI_VOICE_DOWNLOADS`; `ZIMI_OFFLINE` |
| `github.com` | Almanac HD: the HD flavour of the Almanac (`zimi_almanac_hd_<month>.zim`, about 2 GB in 1.16, 211 MB before: the whole Almanac with sharper Earth, Moon and planets inside), and the small manifest on this version's release that names it | **Almanac HD**: Ask first (default), the file is offered to an admin at once, sized ("about N MB") from what Zimi knows offline when this version was built from that size, else unsized, and nothing is fetched until they say yes; then the manifest is read, the file downloaded and its sha256 checked; Automatically, the same on the Almanac's first open; Never, nothing is read. A build with no release has no manifest and downloads nothing. | Zimi's user agent | `ZIMI_ALMANAC_HD`; `ZIMI_OFFLINE` |
| `storage.googleapis.com`, `nodejs.org`, `johnvansickle.com`, `github.com`, `pypi.org`, `files.pythonhosted.org`, `registry.npmjs.org` | Add-ons, each fetched once into the data folder and checked against a pinned sha256, on Linux, macOS (Intel and Apple silicon) and Windows, in every kind of install: the Browser (Playwright from PyPI, or its pinned wheel in a desktop app; Chromium headless shell from Chrome for Testing, 104 to 126 MB), SingleFile (Node from nodejs.org, 27 to 37 MB, MIT; single-file-cli from npm, AGPL-3.0, run as its own program), Video (yt-dlp from PyPI, Unlicense; ffmpeg 19 to 41 MB: johnvansickle.com on Linux, eugeneware/ffmpeg-static b6.0 on macOS and Windows, GPL builds that are fetched and run as separate programs, never bundled), Import and Reddit (uv from GitHub, 14 to 17 MB, MIT or Apache-2.0; Python and warc2zim or ArcticZim through it) | **Add-ons**: Ask first (default), only when an admin presses Add (Settings, the first-run list, or the Get button where a feature stopped); Automatically, when a capture needs one; Never. Docker's image carries none of them. | Zimi's user agent | Server settings: Add-ons; `ZIMI_ADDONS`; `ZIMI_OFFLINE` |
| `archive.org` | StreetZim's regions (one search, one request per region, cached a day) and StreetZim downloads, over BitTorrent when it is on (the item's torrent, one file selected, the Archive as web seed) and plain HTTPS otherwise | An admin shows StreetZim in the catalog's Maps, or opens a map's "map of here" list; a download someone starts. | Zimi's user agent | `ZIMI_OFFLINE`; the shipped snapshot answers |
| `streetzim.web.app` | StreetZim's download page, read once with the regions for the group each map sits in | The same refresh as the row above. | Zimi's user agent | `ZIMI_OFFLINE`; a listing without groups still works |
| `<team>.cloudflareaccess.com` | Cloudflare Access signing keys | Only with single sign-on set up (`ZIMI_SSO_TEAM`, `ZIMI_SSO_AUD`): when a sign-in carries a key not cached. | Nothing about the person | Don't set up SSO; `ZIMI_OFFLINE` (cached keys only) |
| The page, site, video or subreddit named on Create; `pypi.org`, `github.com`, Docker Hub for the helpers | A capture | Someone with create rights starts one. A helper (warc2zim, ArcticZim, the zimit image) installs on first use. | What a browser would send that site | Don't capture; `ZIMI_OFFLINE` refuses |
| Local network only: mDNS, other Zimis' `/list` and `/dl/` | Nearby | While Nearby is on (off by default). | This Zimi's name, address, version and ZIM count, to the LAN | Sharing: Nearby; `ZIMI_NEARBY=off` |

What reaches nothing:
- **Pages.** A ZIM's articles and the apps' pages (ZimiTube, ZimiExchange, Reddot, Zimipedia, Bookshelf) carry a Content-Security-Policy that refuses anything not served by Zimi, so what a ZIM holds cannot make the browser fetch from the internet. A link out opens only when someone clicks it.
- **The web UI.** Fonts, scripts, icons, the Almanac's textures and the PDF viewer are served by Zimi. No CDN, no analytics. The service worker caches Zimi's own pages and nothing else.
- **Startup.** An idle Zimi makes no request at boot: no catalog, no update check, no BitTorrent engine, no port check.

## Configure

| Setting | Where | Default | Effect |
| --- | --- | --- | --- |
| `ZIM_DIR` | env / `--zim-dir` | `/zims` | ZIM directory |
| `ZIMI_DATA_DIR` | env / `--data-dir` | `<ZIM_DIR>/.zimi` | Zimi's own state |
| `ZIMI_HOST` | env / `--host` | `0.0.0.0` | Bind address |
| `ZIMI_PORT` | env / `--port` | `8899` | Bind port |
| `ZIMI_CONFIG` | env / `--config` | `<data-dir>/zimi.json` | Config file path |
| `ZIMI_OFFLINE` | env / config `offline` | `0` | `1` = full air-gap (all internet features off; mDNS stays) |
| `ZIMI_UPDATE_DELAY_DAYS` | env | `0` | Defer adopting a release by N days |
| `ZIMI_UPDATE_CHECK` | env / Server settings | `auto` | Whether Zimi looks for its own updates: `auto` (when Server settings opens, at most daily, and the desktop updater), `ask` (only on Check now) or `never` |
| `ZIMI_ALMANAC_HD` | env / `POST /manage/almanac-hd` | `ask` | Almanac HD from this version's GitHub release: `ask` (offered in the Almanac to an admin), `auto` (fetched on the Almanac's first open) or `never` |
| `ZIMI_ALMANAC_HD_URL` | env | GitHub's release address | Where Almanac HD's manifest and files are fetched from instead: an `http(s)` address with `{file}` and optionally `{tag}`, e.g. `http://192.168.1.20:8000/{file}`; `ZIMI_OFFLINE` and the setting above still apply. With Docker Compose put it in a `.env` file beside the compose file (the NAS compose passes it through when it is there) |
| `ZIMI_ADDONS` | env / Settings > Server > Add-ons | `ask` | The browser, SingleFile, video tools and warc2zim, fetched once into the data folder: `ask` (only when an admin presses Add), `auto` (when a job needs one) or `never`; `ZIMI_OFFLINE` is `never`. Docker ships without them to stay under 1 GB; the desktop apps fetch them too (Create works on every platform) |
| `ZIMI_SATELLITE_UPDATES` | env / Server settings / the Earth view's gear | `ask` | Satellite data for the Almanac's 3D Earth from CelesTrak: `ask` (only when an admin asks), `auto` (in the background, at most every six hours) or `never` |
| `ZIMI_OCR` | env / Settings > Server > Add-ons | `ask` | Reading PDFs that are only page pictures so search finds their words, in the background at idle priority, one at a time, into the documents index beside the ZIM: `ask` (only when an admin presses Read now), `auto` or `never`; `ZIMI_OFFLINE` is `never`. Uses a Tesseract on the machine, else the `ocr` add-on (RapidOCR, Apache-2.0, on onnxruntime, MIT; about 120 MB, fetched only after the setting says yes) |
| `ZIMI_VOICE_DOWNLOADS` | env / Server settings | `ask` | Voices for the Dictionary's Say (Piper from Hugging Face, Kokoro from GitHub): `ask` (only when an admin asks), `auto` (a language's voice the first time a word in it is said) or `never` |
| `ZIMI_VOICE_CACHE_DIR` | env | `<data>/.zimi/voices/cache` | Where said audio (Say's words and Read aloud's sentences) is kept; point it at a RAM disk such as `/dev/shm` to keep an SD card from being written. Trimmed to the size set in Settings > Voices (Cache voices for faster playback: 64 MB unless changed, Off keeps audio in memory only) |
| `ZIMI_PIPER` | env | — | The Piper command Say runs, when it is not `piper` on PATH or piper-tts in Zimi's Python |
| `ZIMI_MANAGE` | env / config `manage` | `1` | `0` disables `/manage/*` (and thus the `/metrics` gate's home) |
| `ZIMI_RATE_LIMIT` / `_TRUSTED` / `_LOGIN` | env | — | Request rate limits (frozen at startup). This machine and private networks (LAN, link-local, Tailscale) reaching Zimi directly are not limited unless `ZIMI_RATE_LIMIT` is set; anything forwarded by a proxy is. |
| `ZIMI_TRUSTED_PROXIES` | env | — | CIDR allowlist for forwarded-client-IP trust |
| `ZIMI_INDEX_THROTTLE` | env / config | `1` | Throttle background index building |

**Library checks.** Manage > Check library integrity is the quick check; Deep check beside it verifies each ZIM's checksum and can be cancelled. A book split into pieces (`name.zimaa`, `name.zimab`, ...) is read as one, and Manage names a missing piece. Files named `.ZIM` or `.Zim` are found. `zimi check FILE...` runs the same checks from the command line.

## Portable Linux build

`zimi-<version>-linux-x64.tar.gz` and `-arm64.tar.gz` (Raspberry Pi 64-bit included) unpack to one folder with a `zimi` executable. No Python, no window; it needs glibc 2.35 or newer. Make a `zimi-data` folder beside the executable and it keeps everything there: settings, users, caches, `zimi.pid` and `zimi.log`. Put ZIMs in a `zims` folder beside it and they are served with no flags. Copy the folder to a USB disk and it works wherever the disk is plugged in.

```bash
mkdir zimi-data zims            # once
./zimi serve -d --zim-dir ./zims   # in the background, like kiwix-serve -d
kill $(cat zimi-data/zimi.pid)     # stop it
sudo ./zimi service install        # systemd unit that runs this executable (as the folder's owner)
```

One rule picks the paths: a flag, then an environment variable, then the config file, then this folder (`zimi-data` and `zims`, used when `zimi-data` exists or `--portable` / `ZIMI_PORTABLE=1` is given), then the normal defaults. `zimi config` shows which one won. A `zimi-data` that cannot be written is an error, never a quiet move to `~/.cache`. The build leaves out voices, BitTorrent, MCP and the Create engines that need a browser or a Python; `./zimi doctor` lists what is and is not there.

## Troubleshoot

- **A feature is missing on this install.** `zimi doctor` lists every optional feature (BitTorrent, voices, PDF, MCP, each Create engine), whether it is ready here, and how this kind of install (Docker, desktop app, pip) gets it.

- **A setting isn't taking effect** — run `zimi config` and read the provenance column. Remember a config-file value loses to the same environment variable and to a CLI flag.
- **Config file ignored** — check the resolution order: `--config`, then `ZIMI_CONFIG`, then `<data-dir>/zimi.json`. An unknown key warns but never fails the boot; a typo silently does nothing.
- **Data dir not writable** — for the default location (under the ZIM directory) Zimi logs the reason and falls back to a per-library cache dir. A data dir you set yourself (`--data-dir`/`ZIMI_DATA_DIR`) that is not writable stops Zimi at startup (exit 2), since quietly keeping state elsewhere would lose it. Fix the permissions or point it somewhere writable.
- **`/metrics` returns 401** — it's admin-gated. Give the Prometheus scrape the manage credential (Bearer/basic).
- **Instance keeps reaching the network on an air-gapped host** — set `ZIMI_OFFLINE=1` (and `ZIMI_NEARBY=off` if you want mDNS silent too). Server settings, What Zimi fetches from the internet, shows what is still on.
- **Requests to api.github.com or raw.githubusercontent.com.** Check for updates is Automatically. Ask first or Never in Server settings (or `ZIMI_UPDATE_CHECK`) stops them.
- **Requests to celestrak.org.** The Almanac's satellite data, under Automatically or after an admin's Get fresh data. `ZIMI_SATELLITE_UPDATES=never` (or Never in Server settings) stops them.
- **Requests to huggingface.co, github.com and pypi.org.** A voice for the Dictionary (Piper from Hugging Face, Kokoro from GitHub), and on a pip or uv install without them the first time, the engines from PyPI, after an admin's Download or under Automatically. `ZIMI_VOICE_DOWNLOADS=never` (or Never in Server settings) stops them.
- **Air-gap bundle won't install on the target** — you built for the wrong platform. Wheels are OS/arch/Python-version specific; rebuild with the correct `--target` and `--python-version`. The script refuses to emit a bundle whose deps didn't all resolve to wheels.
- **Restore didn't replace old state** — restore merges by default. Use `--overwrite` to replace matching state wholesale.
- **An update landed sooner/later than expected** — check `ZIMI_UPDATE_DELAY_DAYS`. Offline instances never update.
