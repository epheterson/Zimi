# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.16.5]

### Highlights

**Zimi**

- The Mac app opens again: macOS called the downloaded app damaged, and updates to it were refused.

### Fixed

- Mac: the app inside the DMG passes macOS's signature check (#210).
- Releases: every download is unpacked or installed, checked and opened before the release appears, and for each pull request to main.
- Security: Zimi accepts changes only from its own pages and your own programs.
- Search: the "Search N articles" row works for words with an apostrophe.

## [1.16.4]

### Highlights

**Zimi**

- The Kiwix catalog and ZIM updates work again: Kiwix moved the address Zimi used.
- Wikibooks and Wikisource books show every chapter, not only the first.
- A search over a big library no longer hangs: it shows what it found and says how many sources timed out.
- Search puts your language first when the words could be any language.
- The games and the Almanac stay on your phone through an update, and open offline.

### Changed

- Search: full-text search starts no new source after 30 seconds, and the results line says how many timed out.
- Search: when the words don't show a language, results in yours come first.
- Dictionary: two sources with the same title show their language.

### Fixed

- Catalog: Kiwix's list and ZIM updates load again, after Kiwix moved its address (#208).
- Updates: when the catalog can't be reached, Zimi says it couldn't check instead of "up to date" (#208).
- Bookshelf: Wikibooks and Wikisource books open with all their chapters, and their contents links work (#207).
- Offline: an update no longer removes the saved games, the Almanac or the pages you read; the new version takes over once all of it is saved, and only changed files are fetched.
- Offline: saving goes on each time the app is opened or shown, and the offline badge says how far it is.
- Games: offline, a game not saved yet says it needs a connection, and Drop Pin plays on its own world map.
- An installed app whose reload was dropped picks up the next version.

## [1.16.3]

### Highlights

**Zimi**

- An edition reissued within a month shows its letter, such as 2026-12a.
- Search is steadier: at most two full-text searches at once, and Did you mean leaves title words alone.

**Games**

- Pick a game's options as it opens; New game from the end sheet, and the rest button opens the game's options.

### Changed

- Games: New game from the end sheet and the rest button opens the game's options.
- Games: a game's options are on its opening screen, under the picture, and the screen fits a phone.
- Updates: an edition reissued within a month shows its letter, such as 2026-12a.

### Fixed

- Read aloud reads a question's title first on Stack Exchange pages (#195).
- Downloads: a file that already began over HTTP goes on over BitTorrent and keeps the bytes it has (#194).
- Downloads: when BitTorrent gives up on qBittorrent or Transmission, HTTP goes on from the bytes already verified instead of starting over.
- Downloads: a BitTorrent download is checked and installed only after its last pieces are written to disk.
- Settings: the storage bar gives voices, add-ons and thumbnails their own segments, so "Other" holds only what nothing claims.
- Settings: Test voice speed no longer speaks on desktop Linux, where the browser ignores volume; the Device column shows a dash there.
- Search: at most two full-text searches run at once, and a search whose client left stops.
- Home: the layout and order saved to your account are applied in place when they arrive, with no second draw.
- Home: the Discover row holds its space with placeholder cards from the first paint, so nothing below it jumps as cards arrive.
- Settings: Ready for offline shows a placeholder at once, and the scanned-PDF line says "1 scanned PDF has" for one.
- Search: titles a ZIM stored HTML-escaped show their quotes, and Did you mean leaves a word alone when a result's title has it.
- Games: Watch keeps keys out of the crossword demo, and Last Line's autopilot dodges shots.
- Nearby: a peer's torrent is kept only when its pieces match the file you pulled, and a peer's list never follows a redirect.
- Hardening: reissued ZIMs keep their place in the nearby feed, folders and page patterns are bounded, and a map's place index is released with the map.

## [1.16.2]

### Highlights

**Zimi**

- Going offline is one checklist, with Get everything on top.
- Download every StreetZim map, up to the whole world, in one tap (#190).
- Improved download and language settings.

**Games**

- Fifteen new games, with a unified informative game start page.
- Watch any game played to learn how it goes.
- Colours every player can tell apart (#156).

Thanks to @tripplehelix for the world download, the capture fix and the torrent report (#190, #196, #194), to @nickfinberg for the download window's time zone (#197), and to @eroyee for read aloud and colour-blind play (#195, #156).

### Changed

- **Games for colour-blind players:** Five Letters clues are orange and blue with a mark each; right and wrong answers carry a check and a cross; Ludo and Chinese Checkers seats have shapes; Who Is It hair has texture; the shared game colours stay apart under every colour vision (#156).
- **Download the world:** one button in Maps queues every continent-size StreetZim region, after a confirm that shows the total beside free space (#190).
- **Download rows:** each names its source, says why BitTorrent gave way to HTTP, and keeps the way once done (#194).
- **Nearby catalog:** `/catalog/search` serves the shared library in Kiwix's OPDS shape, and `/torrent/<file>` its held torrents, behind the same switch as `/dl/`.
- **Offline readiness:** one checklist grouped by need, one row shape, Get everything on top. Get answers the tap at once, satellite data can keep itself up to date, a row that fails says why and offers Retry, and Get everything's total is the sum of its rows.
- **Home:** one compact tile size, and Offline gates the actions that need the server.
- **Home:** a wide window keeps a side column. Discover holds still while the page scrolls.
- **Settings > Home:** the side column's lists sit under Customize categories, where they can be reordered.
- **Settings:** each tab paints its final layout up front, and Debug log sits beside Environment.
- **Manage > Library:** community ZIMs and Zimi's own carry a community mark, with a Community filter.
- **Tile menus:** one order for apps and ZIMs, with Delete in its own section and About last.
- **Voice picker:** Settings > Voices lists each language with the voice that reads it; open one to hear every voice first, grouped by engine, and pick. Your picks follow your account.
- **Voices:** an install shows its progress where it was tapped and says when it is ready. A browser's Speaking switch no longer clears the server's shared voice cache. British English reads with Alba, which keeps the consonants the old voice dropped.
- **Updates:** the replaced file is removed once its new copy checks out, a re-issued month counts as newer, and a ZIM whose flavour is no longer published follows the newest one.
- **Manage > Storage:** older copies of a ZIM get their own row with Remove all, and Also have lists a second flavour of the same ZIM.
- **Games start once:** New game is the one start; Yacht, Liar's Dice and Courtier open ready to play, and ZimiKart, Circuit and Odd One Out start on the first tap.
- **Games bar:** Hint and Help sit beside Menu in every game, and a game's main action sits right under its board.
- **Games inside Zimi:** they follow Zimi's theme.
- **Games layout:** a page is centred on the screen, controls stop just above the iPhone's home indicator, and a line appearing mid-round no longer moves the board.
- **Watch and learn:** a finished demo offers Watch another and Play, and no earlier result shows during it.
- **Drop Pin:** the places to find are ones people know, not any shop on the map.
- **Xiangqi and Janggi:** pieces are written in their characters by default.
- **Debug log:** runs for 10 minutes, 1 hour, 1 day or Always.

### Fixed

- Capture: the warc2zim and Reddit tools keep working after a Docker update, and a set that lost its Python is rebuilt (#196).
- Downloads: the nightly download window says which time zone it uses, and a time zone set on the server wins over the browser's (#197).
- Search: licence, readme and credits files inside Zimi's own ZIMs no longer come up as results.
- Search: Back from an article returns to the results page even when that page was opened from a link.
- Games: with Sound on, an iPhone plays it even with the silent switch on.
- Opening space no longer waits behind the games and the Almanac being kept for offline.
- SingleFile installs in Docker, where npm had no home folder for its cache.
- Name fields in games and Settings no longer look like passwords to the browser.
- Settings > Voices uses Settings' own type sizes, and a sample's spinner sits in its play button.
- Read aloud is offered on a Wiktionary entry, and skips its pronunciation lines (#195).
- Read aloud no longer splits a long sentence between a number and its word.
- Timeline's Watch, started mid-game, plays the set on screen.
- Five Letters' shelf card shows a game in progress, and games keep one border on hover.
- Reader text size no longer zooms game pages.
- Words typed while the library loads stay in the search box.
- Jigsaw's picture credit and its note stand on two lines.
- A device keeps its own Almanac place; saved clocks still follow your account.
- A first visit waits for your account's theme instead of flashing the other one.
- A ZIM downloaded over HTTP seeds from the catalog's torrent after a restart too.
- Deleting ZimiGames also clears its saves in your account.
- Games: a finished saved game opens on a new game, not its old result.
- Games: the computer's reply is saved as it lands, so reopening keeps it.
- Drop Pin: the map's place names draw without style errors.
- Durak: the stock leaves the trump card showing.
- Twiddle: the preset label names the block size instead of NaN.
- Maze: Hint keeps its name for screen readers, as every icon button in the games bar does.

## [1.16.1]

### Highlights

**Zimi**

- A big library starts quietly: on 19 ZIMs the server settles in 21 s instead of 102 s, with under a tenth of the CPU and a third less memory.
- Docker stops in under a second.
- Home no longer flashes while it loads or when you switch between full and compact.

**Games**

- A game opened from search has its header, Help and Menu, and the Games ZIM works fully in Kiwix.

**Almanac**

- Almanac HD takes the catalog's names (HD and Maximum) and replaces 1.15's HD file like any newer ZIM.
- Drive the rover at the Apollo sites, ride along with Hubble and Chandra, and see Gaia on its own model.

### Changed

- **A quieter cold start:** background index builds run one at a time at idle disk priority, wait while memory is short (`ZIMI_BUILD_MIN_FREE_MB`, 300 by default), and build the Q-ID index on first use.
- **Catalog editions:** the Almanac's three editions carry Kiwix's flavour names (mini, none, maxi).
- **Repository layout:** desktop, Docker, CI and packaging files live under `packaging/` and `.github/`, release tests under `tests/release/`.

### Fixed

- Home: the full/compact switch changes the page in place, the Discover row is moved rather than drawn again, and nothing jumps when the library arrives.
- Games: the shelf inside Zimi has no empty band at the top, the filter pill clears the types list, and Ludo in Red gives each player a shade and ring of its own.
- Games ZIM in kiwix-serve: no missing footer files or daily-game requests.
- Almanac HD: both the 1.15 and 1.16 file names are read, and each size counts only its own files.
- 3D: going back to a place on the ground shows the ground, and a page restored from the browser's back-forward cache is built again.
- 3D site view: pictures and distances in the strip, time visibly speeds up while you drive, and a drag cancels a waiting mission hand-off.
- 3D: Hubble's solar arrays are blue-black, no second dot sits on the station or the telescopes, and spacecraft trails put their points where the path turns.
- The GPS rings choice follows a signed-in account.
- Voices: with the cache off nothing is kept on disk, and Japanese keeps the prolonged sound mark.
- EPUBs with a Zip64 directory open.
- MCP: the lean instructions appear only when lean search or read is enabled.
- Wiktionary: a Vulgar Latin etymology is no longer read as a crude label.
- A new server opens straight on Welcome, with no glimpse of Home first.
- With no place set, the Almanac turns the Moon for your time zone's city and says "As seen from" it, with a tap to set your own.
- Five Letters links a word to a dictionary in the game's language, else to its Wikipedia article, and Did you mean stays in that language.

## [1.16.0]

### Highlights

**Zimi**

- Kiwix's community ZIMs are in the Catalog, in a Community category of their own (#139).
- Home fits any screen, phone to 4K, in one to four columns, and every tile, row and card has one menu (#158).
- More ZIMs open: split ZIMs, big PDFs and EPUBs, and books with no main page.
- A smaller Docker image, under 1 GB: the browser and video tools are add-ons you add once.

**Games**

- Twenty-five new games, in ten languages.

**Almanac**

- Stand on the ground of Earth, the Moon, Mars, Venus, Titan, Pluto and more, under each world's own sky.
- Fly a UFO between the worlds and set it down on their ground.
- Tap any world, from the Sun out to Pluto, and the 3D view flies you there in one move.
- Drive the Moon buggy or a Mars rover across the real landing sites, and replay Apollo 11, Perseverance and Voyager.

Thanks to @tripplehelix for asking for the community ZIMs (#139), and to @eroyee for the notes on Home's layout, light laptops and Five Letters (#158, #157, #156).

### Zimi

- Docker image under 1 GB; the browser, SingleFile, video tools, warc2zim and the Reddit helper are add-ons, added once from the first-run list or Settings > Server > Add-ons (Ask first, Automatically or Never; `ZIMI_ADDONS`).
- Home: Discover, then the apps as launcher squares, then Favorites and the Library, in one to four columns.
- Home: compact tiles fit three to a full card at every width, with names up to three lines.
- Every tile, row, card and app has one menu (⋯, right click or long press) with an About sheet.
- Touch targets are 44 px across the top bar, pills, search and trays.
- Home no longer downloads the Moon's map until the Almanac opens.
- Home opens without the bar changing shape or a loading message blinking in.
- A reload returns you to Manage's tab, the Catalog category, language and search, the Library filter and the Bookshelf place.
- Downloads try Kiwix's mirrors in Kiwix's own order, give failed mirrors a second round, and continue on the same mirror after a pause.
- Catalog: the openZIM project's community ZIMs are in one Community category with a corner mark; opening the catalog never reaches the network.
- Ready for offline: one list of what needs a download first, essentials on top.
- Split ZIMs (`.zimaa`, `.zimab`, ...) read as one book, and `.ZIM` and `.Zim` files are found.
- Large entries are sent in pieces, so a big PDF or EPUB opens, and a refusal says why.
- A book with no main page offers search and a random page.
- Manage: Deep check, one cancellable checksum pass that names a split book's missing chunk.
- Manage: Almanac HD is one row, older copies are listed in Storage instead of removed, and Library tidy lists extra copies of Zimi's own ZIMs.
- Manage > Server: a debug log switch (`ZIMI_DEBUG_LOG`) writes the server's and open windows' events to a rolling file.
- Settings > Voices: an accent per language, a speech cache setting, `ZIMI_VOICE_CACHE_DIR`, and a Set up button for a voice whose engine is missing.
- A map for any place: an article with coordinates, Go to and the Almanac open the installed map that covers it, or offer the right one to download.
- Reader View stays on across a reload or a copied link, and has a red night mode.
- Read aloud reads a wiki main page's boxes.
- Word of the Day skips vulgar words.
- Create: a finished ZIM links to openZIM's instructions for sharing it.
- MCP: `--tools` also takes tool names, for example `--tools search,read,list_entries`.
- Search: "Did you mean" no longer corrects common words or a title that has an answer.
- An app that is open when you change the language is drawn again in it.
- Quick health check Cancel stops the check.
- Older copies in Storage can no longer delete the live file.
- Manage: each ZIM in the Installed list has a switch to leave that ZIM out of auto-update.
- Create: each ZIM in the Made here table has a Download button.
- Discover marks each card with the language of its text.
- The book, Wikipedia and PDF readers keep their bars up while you read, scroll or turn pages; a tap in the middle hides them.
- Backup asks merge or replace when data arrives, and older copies fold to one line.
- Games and the Almanac are kept for offline on their own when the connection is not metered.
- Settings shows only the display rows to anyone but the owner.
- Home: the kind labels on a row of tiles line up at the tiles' foot.

### Games

- With a mouse, the shelf's rows scroll by pressing and dragging them; a drag does not open the card it ends over.
- New dice games: Pig, Shut the Box, Ten Thousand; for children Color Trail; and Who Is It.
- New card games: Go Fish, Old Maid, Snap, Oh Hell, Cheat, Courtier and Odd One Out.
- Ten more solitaires: Yukon, Forty Thieves, Canfield, Scorpion, Aces Up, Accordion, Calculation, Beleaguered Castle, Eight Off and Monte Carlo.
- New board games: Walls, Fourfold and Polyominoes.
- The shelf opens on World favorites, then a Featured row that changes each day; games that use your library come last; Rooms are kept in the address.
- The cards have a new face, and every game follows Zimi's Red night theme.
- Games open in Zimi's language and direction, and the primary action docks at the bottom of a touch screen.
- Boards and card games fit a phone on its side.
- A board, dice or tile game left under way shows its table on the shelf.
- Five Letters shows how to play; Snake has a Walls setting; Stats lists what you have reached.
- A daily played past midnight counts for the day it began.
- Watch and learn works again, and library games find their books in a real kiwix-serve.
- Jigsaw's read button names its article.
- ZimCity's money warning follows this year's taxes, and Canasta fits its melds on a short wide screen.
- Janggi: a side in check may pass when the generals face each other, as Fairy-Stockfish allows.

### Almanac

- Stand here: tap a spot on a world and walk its ground at eye height, with real terrain, the body's own sky, and the Sun and planets where they truly are; a tap on the ground walks you there.
- Stand where they landed: 44 landing sites and the Cape Canaveral pad as models on their real ground with the Sun's real shadows; See it on a site's card takes you down, and a tap on a part names it.
- At a landing site the corner's name opens the site's own sheet.
- Drive a rover: the Moon buggy or a Mars rover on any ground you stand on.
- Missions: Apollo 11, Perseverance's landing at Jezero, and Voyager 1 and 2, with a timeline of named phases; Stand at the pad starts a launch from the ground.
- UFO: a saucer you fly between the worlds, down to the ground and back, with W A S D or the arrows on a keyboard.
- Sent: the craft launched from Earth that have a model, each flying you to where it is now.
- Hubble and Chandra fly in Earth orbit as real craft, at their place from CelesTrak's elements, with their models.
- Every satellite: all active satellites from CelesTrak's data, filtered by constellation, orbit and owner, with the passes over your place.
- One solar system: tap a planet in the orrery and it lifts into the 3D view as one motion.
- Go to is one sheet: a pinned search field and filter pills, a grid or list, and one drawer for the satellites' filters, passes and settings; tapping empty space hides the controls.
- Landmarks and Orbits are round buttons on the right edge, over the locate button.
- Flights keep the picture north-up.
- An article on anything the 3D view shows has an Almanac button that opens the view there.
- Every world sharp: Almanac HD in two sizes, HD in one file and Maximum at every source's full resolution.
- More worlds to visit: Vesta, Phobos, Charon, Triton and six of Saturn's moons.
- Spacecraft are shaded as foil, cells and aluminium, and are NASA's full models with Almanac HD.
- Kepler, New Horizons, Europa Clipper, OSIRIS-APEX, Psyche and Lucy have their models without Almanac HD.
- The Earth names its ranges, rivers, lakes, seas and cities at the zoom where each reads.
- One time chip in every 3D view: the date and pace at a glance, and a tap opens a slider and Now.
- A rover's whole journey is on the timeline, from NASA's waypoints.
- The Almanac's PDF is made without the Browser add-on.
- The Sun close up: prominences, flares and loops over sunspot groups.
- The 3D view picks a level for the device (Auto, Light or Full in its gear) and steps down when frames run slow.
- The live sky is the clear one everywhere, and one sky is shared by the card, Look and Stand here.
- The Almanac opens at once; the clock and section pills stay pinned while you scroll.
- The beach scene has glowing clouds after sunset and a helicopter.
- A magnifier on a planet's tip opens the sky aimed at it.
- Side by side points each world's axis at its north, so Venus and Uranus are seen turning backwards.
- The reference's constants for the bodies, and their axes and orbits, are tables: a row per body, a column per figure.
- Offline, the 3D view stops asking for map tiles instead of spinning.
- The Golden Record names each picture's owner; 8 are NASA's and public domain, the rest are copyright their owners.

## [1.15.7]

### Highlights

**Zimi**

- Voices install on the portable Linux build, pip step included (#151).
- A card's menu no longer closes by itself while a download updates.
- Changing the date no longer freezes the page on machines without a graphics card.

## [1.15.6]

### Highlights

**Zimi**

- Voices install on the portable Linux build (#151).
- A voice missing its engine gets a Set up button.

**Games**

- Fixes and Kiwix compatibility, so the Games ZIM can be shared with the community.

**Almanac**

- Ten languages, fixes and Kiwix compatibility, so the Almanac ZIM can be shared with the community.

## [1.15.5]

### Highlights

**Zimi**

- Search finds documents in PDF collections, by title and by the text inside them (#142).
- Voices work on the portable Linux build, and Settings says why when one can't be installed (#151).
- Settings pages stay inside their cards, so Capture's switches are no longer cut off (#150).
- `zimi serve /path/to/zims` works, the same as `--zim-dir` (#152).
- `zimi check` checks a ZIM the way openZIM's zimcheck does.
- Manage can clear cached catalog copies.
- The Docker image builds again with Playwright 1.65.

### Added

- **PDF collections:** search finds the documents in nautilus and zimgit libraries by their listed title, description and author and by the text inside the PDFs, from an index Zimi builds in the background beside the ZIM (#142).
- **`list_entries`:** an MCP tool and `/entries` endpoint that lists a source's entries by MIME type or path prefix, paged (#142).
- **`zimi check FILE...`:** a ZIM's checksum, metadata, icon, redirects and internal links, the checks openZIM's zimcheck makes; `--quick` skips the slow ones.
- **`zimi serve DIR`:** the ZIM folder as an argument, like `--zim-dir` (#152).
- **Clear catalog copies:** Manage's cache panel frees the cached catalog and the kept .torrent files of ZIMs that are not installed.

### Fixed

- Pages that open many connections at once no longer have some reset on fast machines: the server, and the desktop app's, listen with a backlog of 128 instead of 5.
- Voices on the portable Linux build: the helper it was missing is included, a first voice download sets up its engine with the machine's Python or uv, and a disk mounted noexec is named instead of failing (#151).
- Settings > Language says why a voice can't be installed instead of doing nothing (#151).
- Settings panes no longer grow wider than their card, so Capture's switches are no longer cut off, and they match the switches everywhere else (#150).
- Create's setup commands wrap inside their card (#150).
- Reddot, Zimipedia, ZimiTube, the PDF reader and Manage's Maps pane follow a setting changed in another window.
- A second `zimi serve -d` started while the first is still starting no longer removes its pid file.
- The portable build includes Pillow.
- With Playwright 1.65, a stalled rendered capture's browser can be stopped again, and the Docker image builds.
- Place search handles long place words, and small holes in region outlines are kept.
- Almanac: the solar system is sized by its box, so a phone's tables page no longer scrolls sideways.
- Almanac clock: picking today returns it to live time.
- Almanac clock: back to 1x by touch is easier: the speed slider's thumb is grabbed in a fingertip-tall band, and let go within a fingertip of the middle it lands on real time.

## [1.15.4]

### Highlights

**Zimi**

- Signed in, your settings follow you to every browser.
- Portable Linux: a headless x64 and arm64 build that runs from a USB stick (#137).
- A lighter Docker image: 884 MB, down from 1.11 GB.
- `near:` suggests places as you type.
- A file already downloading isn't downloaded twice (#143).

**Games**

- ZimCity keeps your cities, plus about 40 fixes across the shelf.

**Almanac**

- One clock, a cleaner 3D view, names on every world, and links that bring you back to the same moment.
- Almanac HD is its own ZIM that works in Kiwix.

### Added

- **Settings follow you:** signed in, your Almanac, app and puzzle choices follow you to every browser, live.
- **Portable Linux:** a headless build for x64 and arm64 that runs off a USB stick and keeps its settings beside it (#137).
- **Almanac HD in Kiwix:** the HD Almanac is now a complete flavour of the Almanac, one file that works on its own in Kiwix, attached to every release.
- **One clock in the Almanac:** type the month, day, year, hour or minute where it stands, and one speed slider (reverse, play and pause, minutes to years a second) runs the page, the solar system and the 3D view together, and at rest it is the plain date and time, changed with a tap.
- **Places autocomplete:** typing `near:Spri` offers Springfield, Illinois and the other Springfields with their region and country, and `near:Paris, Texas` takes the one you mean.
- **A link back to exactly where you were:** the Almanac's address keeps the moment, the speed, the scroll and the 3D view, so a reload or a shared link comes back to the same place.
- **A clean 3D view:** arriving somewhere shows just the body, with its facts behind an i (size, mass, gravity, day, year, tilt, distances now, moons, temperature and air, each with its source in the Almanac's Constants); Landmarks, Orbits and Side by side are round icons, and a phone on its side keeps the controls down the left edge.
- **Landmarks and Go to:** with the pin on, Mars, Venus, Mercury, Titan, Pluto, Ceres, the big moons of Jupiter and the Earth are named like the Moon (Olympus Mons, Gale, Sputnik Planitia, Everest), each with a card; Go to searches the towns on your maps and the Earth's landmarks, lists every landing site, and a flight to a spacecraft ends on its model.

### Fixed

- ZimCity: kept cities open with their people and can be renamed, Undo says what it took back, and Hamburg and Tokyo can no longer be won by doing nothing.
- About 40 game fixes: daily games come back as the day's, end sheets name the winner and why, Ludo no longer stops after a capture, Mahjong fits an upright phone, and German uses du.
- Almanac planets stay on their orbit lines at every speed, and probe paths with them.
- Almanac clock: a jump to another day keeps it running, the middle of the slider goes back to 1x, and AM/PM runs through the hours.
- The Earth turns smoothly under the space station, and flying from it back home is quick.
- Go to sits above the keyboard, and Map here appears only where one of your maps covers the place.
- Read aloud in a book starts at the first sentence that begins on the page.
- A second request for a file already downloading follows that download instead of starting another (#143).

## [1.15.3]

### Highlights

- **ZimCity:** a city builder made for the phone, with the classic scenarios, an AI data center, solar and wind, a toy climate and citizens with opinions.
- **Daily games and leaderboards:** today's edition of 63 games, the same for everyone on a Zimi server, with streaks, a spoiler-free share line and a board for the people on your server.
- **Games follow you:** signed in, your games, stats and ZimCity cities follow you to every browser; rooms on the shelf, one card size across card games, and Hint in Xiangqi and Shogi.
- **Apps:** a dot means something new you haven't opened and clears when you open the app; tap it to see what changed; apps show their own waiting cards instead of a blank page.
- **Search:** `near:Boston 10km` lists the towns on your maps nearby; questions find articles written in another form of their words; "Did you mean" leaves real words alone; MCP clients keep a clean stream.
- **Reader:** a wide infobox sits beside the text when there's room and above it, at its own width, when there isn't (#136).
- **Linux:** `zimi service install` sets up the systemd unit that now ships with Zimi, and `zimi serve -d` runs it in the background without one (#137).
- **Tides:** shown only where a gauge is near, now about 1,500 places worldwide (#140).

## [1.15.2]

### Highlights

- **Games feel like one app:** the same New game sheet, controls and touch sizes everywhere, an accessible grid on every board, and games in Zimi's search.
- **Polished games:** Canasta, Janggi, Mahjong, Loopy, Five Letters, Mancala and the solitaires play by the right rules and read better on a phone.
- **Read aloud:** a spinner while it gets ready, Pause and Play up front, it follows along again after you look away, and it skips foreign-script asides.
- **Always current:** an open Zimi picks up a new version when it loads or comes back to the front.
- **Library:** leave a ZIM out of auto-update, and a ZIM renamed upstream is offered as its update.
- **Phones:** curved iPhones keep the header and reader clear of the edges, and wide infoboxes fit (#136).
- **Installs:** a systemd unit runs Zimi at boot after a pip install (#137), and libzim 4.0 works.


## [1.15.1]

### Fixed

- Automatic Read aloud now gives way to a faster voice when a slow one stalls (#121).
- A faster voice no longer waits for a slower voice's chunk already being made (#121).
- An open Zimi, including the home-screen app, reloads to a new version on its own.
- The Almanac opens at once instead of waiting for everything to load.

## [1.15.0]

### Highlights

- ZimiGames: over 100 offline games and 38 of Simon Tatham's puzzles, with learn-more links into your library.
- The Almanac and the games are real ZIMs, in their own Zimi section of the library.
- Settings and library changes appear live in every open window.

### Added

- Settings and saved things changed on one device appear in the account's other open windows right away, without a reload.
- An open window or the installed app updates itself to a new version of Zimi: right away on the home page, otherwise the next time it is in the background, with an open article back where it was.
- ZIMs added or removed show up in every open window without a reload.
- Discover shows the next day's cards in a window left open overnight.
- Patience, in Settings > Language > Voices and in Read aloud's voice menu while Natural reads: Read aloud keeps a slow voice, gets ahead before it starts (the bar counts down with a closing ring) and pauses to catch up, instead of switching to a faster voice.
- ZimiGames, an Apps tile on Home: over 100 offline games from around the world, among them cards (Solitaire, Hearts, Bridge, Cribbage, Scopa, Koi-Koi), boards (Chess, Go, Xiangqi, Shogi, Backgammon, Mahjong), arcade and kids' games, each with a computer opponent where the game has one. The opponent is named Zimi.
- Simon Tatham's puzzles are first class: 38 on the shelf as a Logic puzzles family, with How to play, the puzzle's manual, Undo and Redo in the bar, the puzzle's own settings, best times and a win sheet.
- Play feel across the games: a hint and a glide on every board move, the reason for every refused tap, felt hits and clears in the arcade, full-width touch pads, and the page never shifts or zooms around a game.
- Long press (or right click) on a game's tile opens Favorite, Open in new tab, How to play, About and Reset progress.
- Games played on your library: Wiki Race, Quizzical, Five Letters, Spelling Bee, Mini Crossword, Sky Detective, Drop Pin, Telephone, Dictionary Bluff, Babel and more, from your own Wikipedia, Wiktionary, maps and the Almanac's sky; with built-in content in Kiwix, and your library on kiwix-serve.
- Learn-more links lead from a game into your library (one quiet link per round or end sheet), and are hidden when the ZIM is deleted.
- Sky Detective studies the Almanac's sky before it asks.
- Wikipedia articles get a Play button when a game matches them, and an Almanac button on a sky object.
- Every game keeps your place when you leave and come back, and two people can play on one device.
- A Zimi deck: traditional court art (French, Spanish and Hanafuda), twelve card backs, and the Zimi mark on the Ace of Spades.
- Controllers, swipe on arrow-pad games, and the games in all ten of Zimi's languages, right to left included.
- ZimiGames and the Almanac ship as real ZIM files, attached to each release for Kiwix and other readers; `ZIMI_BUILTIN_ZIMS=0` hides them.
- A Zimi section in the library holds both: delete either from Manage and add it back from the Catalog like any ZIM.
- Home: the games and the Almanac are Apps tiles with their own icons, and a new or updated ZIM shows as one solid dot at the start of the status line, and beside the app's ⋯ on its tile. App tiles have the ⋯, right-click and long-press menu cards have (Open, About, Hide from Home, Delete).
- An open article, game or Almanac reloads in place when its ZIM is replaced.
- The Almanac ZIM works on its own: the 3D Earth, satellites and tides in Kiwix, and its PDF through Zimi when hosted.

### Changed

- Discover's cards are the same on every device for the day.
- Settings has a Language tab: the languages shown and the voices, moved out of Preferences.
- Python 3.11 or newer is required (3.10 reaches end of life this month). On 3.10, pip keeps installing 1.14.1.

### Security

- Pillow 13.0 or newer in the requirements files and the Docker image, which fixes 39 advisories in the 12.x line.

### Fixed

- qBittorrent versions after 5.1 connect: Zimi read their reply to a correct login as a wrong password (#122).
- Read aloud on Automatic gives way to a faster server voice when a slow one stalls after only a title or fails twice, instead of falling to the browser's voice, and asks a voice whose speed is not measured yet for one chunk ahead instead of three (#121).
- The draft release appears only once every build is attached to it.
- The apps' update feeds and the Homebrew cask change when the release is published, not while it is a draft.
- Read aloud's speed is measured on the server once a voice is warm, in one fixed sentence that never goes ahead of a reading, so the first tap already has it (#121).
- Read aloud reads the World Factbook, Stack Exchange, devdocs and Gutenberg pages' content, not their menus, votes, code blocks or page numbers.
- Look in the Almanac no longer spins half a turn when the phone points high.
- Zimi's own ZIMs never mix old and new files after an update.
- No Reader View or tap-to-full-size image viewer inside an app ZIM's pages (ZimiGames, the Almanac).
- A game page no longer shifts, zooms or scrolls sideways on a phone.

## [1.14.1] - 2026-10-22

### Highlights

- Read aloud marks the sentence being read and follows it.
- Settings follow your account across browsers.

### Added

- Read aloud: the sentence being read is marked and followed; tap a sentence or select text to start there.
- Read aloud: back button (once: this sentence again; twice: the one before).
- Read aloud: speed slider, 0.5× to 3×.
- Settings, Voices: speed test for each voice.
- Settings follow the signed-in account to every browser; the admin has an account.
- PDFs: two pages side by side when they fit.
- Books: the chapter in the footer opens the contents.
- Discover's word of the day is voiced in advance.
- Build provenance for PyPI wheels and sdists.

### Changed

- Numbers, dates, sizes, sorting and week start follow Zimi's language.
- Read aloud skips citation marks, infoboxes, tables, captions and references.
- Read aloud loads on first use.
- Dependency floors raised for known vulnerabilities.

### Fixed

- Red and Dark: text no longer matches its background ([#119](https://github.com/epheterson/Zimi/issues/119)).
- Private mode: sign-in could refuse the right password.
- Signing in shows your own library without a reload.
- Change password could keep the old password in the field.
- Read aloud: first tap on iPhone, taps on every page, menu closes, no false "slow" message.
- Read aloud: Automatic avoids voices measured too slow.
- Arabic and Hebrew: spacing and arrow direction.
- Offline PDF library list matches the app's.
- espeak's test voices are hidden.

## [1.14.0] - 2026-10-19

### Added

- Download ZIMs to your phone or laptop and use them off-grid, from a ZIM's menu or About: they open, show their pictures and search with no server (a PDF library's list and its PDFs too), in the browser or added to your home screen. A download resumes, shows a ring on its card while it comes and a check once it is here, and its menu shows the progress with Pause and Cancel.
- Library cards carry one button, ⋯, which opens the card's menu (Favorite, Keep offline, About and the rest); on a phone it comes up from the bottom as a sheet. A favorite's star sits beside it.
- With no connection, Zimi opens on what still works: your downloaded ZIMs, saved articles and the Discover cards that open, with a small Offline pill in place of the warning bar.
- Zimi reads ZIMs from folders another program owns, in place: `ZIMI_EXTRA_ZIM_DIRS`, or Settings, Server, Storage. ZIMs added or removed there appear or leave within about a minute.
- Project NOMAD: Zimi can be NOMAD's Information Library, its downloads, updates and deletes can go through NOMAD, and old Kiwix links keep working ([guide](docs/integrations/project-nomad.md)).
- Create turns pages saved from Firefox, Chrome or Safari (including `.mhtml` and `.webarchive`) into a ZIM that looks like the original, with its pictures and the links between pages.
- The Docker image carries the capture tools (browsertrix-behaviors 0.15.0, AGPL, and the warc2zim sidecar), so every Create engine works with no install; the image is about 343 MB larger.
- Read aloud uses the server's voices (Kokoro, Piper) when it has one for the article's language, with the browser's voice as the fallback, and has its own voice in Settings, Voices. While it reads, a bar at the foot of the page shows it starting and which voice reads (tap to change it), with its speed (1×, 1.25×, 1.5×, 2×), Pause and Close ([#117](https://github.com/epheterson/Zimi/pull/117)).
- A Red theme: deep red on black that keeps your night vision, in every view.

### Changed

- Zimi is GPL-3.0-or-later from this release; 1.13.3 and earlier stay MIT.
- Home shows only the apps with something inside; the Apps page and Settings list them all.
- Reddot is on by default again, and like every app it shows on home only once a ZIM gives it something to show.
- The catalog shows its icons at once, from the copy Zimi ships, and leads each category with its most complete edition.
- A connection that accepts and never answers no longer hangs the app.

### Removed

- The app update channel (Latest or Beta) and `ZIMI_UPDATE_CHANNEL`: Zimi has one release track. An old saved choice is ignored.

### Fixed

- A search inside one ZIM found nothing for questions like "how to purify water".
- Searches beginning "when did", "what does" or "how do I" found nothing.

## [1.13.3] - 2026-10-12

### Added

- BitTorrent can use a qBittorrent or Transmission you already run, set up the way Sonarr and Radarr do: address, login, category and folders ([#53](https://github.com/epheterson/Zimi/issues/53)).
- Changing the BitTorrent engine takes effect at once: downloads carry on with the new engine and seeds follow it.
- In a client you run, Zimi's torrents follow Zimi's seed ratio, not the client's own seeding limits, and Zimi never touches a torrent outside its category.
- The password to manage Zimi can be turned off, confirmed with the current password and reversible: the password is kept for when it comes back on ([#112](https://github.com/epheterson/Zimi/issues/112)).
- The BitTorrent card closes to one line, the engine and whether its port is open or its client connected; the settings open beneath it.
- `zimi doctor` lists the optional features, whether each is ready, and how this kind of install gets the rest.

### Changed

- Settings > Users is now Access: who can manage Zimi, public access, your account (with its username), users and the API token.
- Who can manage Zimi is one switch, Require a password to manage. The switch for managing from outside your network is gone, and Zimi no longer guesses where a visitor is: behind a reverse proxy the password could not be turned off. A saved "anyone on my network" keeps working. A saved "manage only from inside my network" is no longer read: with a password, settings are reachable from anywhere, and `ZIMI_MANAGE_EXTERNAL=0` keeps the old wall.
- `ZIMI_MANAGE_EXTERNAL` is deprecated: it still applies, with a warning at startup. Keep `/manage/` off the internet at your proxy instead.
- Turning the password off asks for it, and an API token no longer stands in the way. The token row shows only while a password is on.
- While the password is off, no API token, account or password can be made.
- `source:` and `lang:` filter the library as they do the catalog; `source:` also reads file names (`source:nopic`).

### Fixed

- Cancelling a voice download during first-time setup stops the setup at once.
- An active choice in Settings shows as selected.
- Library and catalog search match titles and descriptions, not file names: "git" no longer finds zimgit ZIMs, nor "en" every English one ([#108](https://github.com/epheterson/Zimi/issues/108)).
- The access switch saves as you flip it, like every other switch in Manage.
- Discover shows the day's picks for a reader who has just signed in, not Today alone.
- The activity bar counts the ZIMs being seeded; it always said none.
- An import cancelled while its converter is silent ends as cancelled, not failed.
- With a client you run, stopping a seed never lets the client delete a library ZIM, even after its folder mapping is removed or mistyped.

## [1.13.2] - 2026-10-11

### Added

- Settings > Voices has a Speaking switch: off hides Say, the voice menus, Discover's speaker and Read aloud in this browser, and offers to remove the downloaded voices.
- `pip install zimi[voices]` adds the Dictionary's clearer voices in one step.

### Fixed

- On a pip or uv install, the first voice download sets up the voices it needs, instead of offering nothing ([#113](https://github.com/epheterson/Zimi/discussions/113)).
- The Device voice says it is silent on an iPhone while the ringer is off.
- A desktop release no longer fails when its software bill of materials is missing.

## [1.13.1] - 2026-10-09

### Added

- A new install opens on one setup page: who can change settings, from where, with a password or without ([#107](https://github.com/epheterson/Zimi/issues/107)).
- `ZIMI_MANAGE_EXTERNAL`: settings stay inside your network even with a password.
- Site captures choose their reach: the section, the site, its subdomains or anywhere, plus include and exclude patterns and extra hops.
- Site captures take a time limit, a sitemap, a user agent, a phone view and a page timeout.
- Page and site captures can leave out video, audio, PDFs, archives or images, cap the largest file, and carry a signed-in session's cookies (sent to that site only, never saved); page captures also take the user agent, phone view and page timeout.
- A ZIM's description, creator, publisher and tags from Create or the command line.
- Standing capture defaults in Manage, Creator, including the engine and language; `zimi create` reads them too.
- `--workers` for the zimit engine.

### Changed

- Create's options: one column, grouped, and grey means the default.
- Reddot is off until an admin switches it on; Settings lists the apps by name.
- Captures started from the web refuse private addresses unless an admin allows them, at every redirect, file and connection (zimit, whose browser runs in Docker, is not used for them). The command line is never restricted.
- A fresh install's setup page can be answered from your home network without the setup key for its first hour; Docker bridges, tailnets and installs that ran unclaimed before 1.13.1 still need it.
- The zimit engine takes the same options and speaks zimit 3.

### Fixed

- Library search matches every word from its start, and shows its count once ([#108](https://github.com/epheterson/Zimi/issues/108)).
- Offline mode refuses a capture in one plain sentence.
- A search started while the library is still loading is no longer replaced by the home page.

## [1.13.0] - 2026-10-06

### Added

- Dictionary: every Wiktionary as one, a word of the day, and Say on every word.
- Voices: offline voices that play with the ringer silenced; Natural and Clear download on demand.
- Say on Discover's word and quote.
- Create a ZIM from a folder on the server.
- `zimi-mcp`: the MCP server on its own, three tools by default.
- Find in page.
- Search highlights matches and groups by source.
- PDFs: Zimi's own reader, with contents, thumbnails, spreads, highlights and print.
- Wikisource and textbooks open in the book reader, math included.
- Back returns to where you came from.
- Your languages: one checklist for the whole app.
- Library sorts by size and type.
- A failed creation keeps its log ([#105](https://github.com/epheterson/Zimi/discussions/105)).
- The AppImage updates itself.

### Changed

- Save is one verb in every app; Like is separate.
- Far fewer search requests; your own network is never rate limited ([#104](https://github.com/epheterson/Zimi/issues/104)).
- Text size in five steps.
- Settings: one look throughout.
- Sign-in before Manage.
- Downloads named `Zimi-<version>-<os>-<arch>`.
- Accessibility fixes on every article, always.
- Links say "outside the ZIM" or "outside your library" ([#99](https://github.com/epheterson/Zimi/issues/99)).

### Fixed

- `-wiki` leaves out MediaWiki ([#94](https://github.com/epheterson/Zimi/issues/94)).
- Pinch zoom on phones.
- Like and Save across devices.
- Timing bugs on slow devices.
- Right-to-left paths, dark-mode formulas, wide pictures.
- PDFs opened before 1.13 reopen in the new reader.
- Off the Grid ZIMs open on the first tap.
- Video no longer holds up search; TED talks play on iPhone.
- Subreddit captures retry when Arctic Shift is busy ([#105](https://github.com/epheterson/Zimi/discussions/105)).
- Maps reopen where you left them.
- Smaller fixes across the Dictionary, apps, home and Settings.

## [1.12.0] - 2026-09-30

### Added

- Zimipedia: an app for every wiki in your library, with a Today page and a reader.
- Saving in every app: bookmarks, lists, Liked and highlights with notes, synced across devices when signed in.
- Search operators: `-word`, `"exact words"`, `OR`, `lang:`, `in:` ([#94](https://github.com/epheterson/Zimi/issues/94)).
- Search results can open in their app.
- Bookshelf: document libraries, textbooks, Wikisource, Wikibooks, EPUBs, and ZIMs you create from a folder of documents.
- ZimiTube: document library videos, audiobooks, and ZIMs you create from a folder of videos or audio.
- External links are marked in readers; Create a ZIM can remove them ([#99](https://github.com/epheterson/Zimi/issues/99)).
- Settings > Server > Internet use: every outbound connection, each with a switch.

### Changed

- History and Saved are separate panels.
- Home sort orders the apps; the Apps heading opens an Apps page ([#100](https://github.com/epheterson/Zimi/issues/100)).
- An idle Zimi makes no internet connections; `ZIMI_OFFLINE` also blocks downloads.
- Faster home page, search and article loading.

### Fixed

- Bookshelf covers overlapping ([#101](https://github.com/epheterson/Zimi/issues/101)).
- App toggles reverting on Back ([#98](https://github.com/epheterson/Zimi/issues/98)).
- Bookmark button not updating after removal ([#96](https://github.com/epheterson/Zimi/issues/96)).
- ZIMs of one collection in different languages hiding each other.
- Dark mode on pages without their own colours.
- Text size not changing article text.
- Copy link over http and in the iOS home-screen app.

## [1.11.0] - 2026-09-27

### Added

- Bookshelf, a new app: every Project Gutenberg ZIM as one shelf, by author, subject, era and language, with a reader made for phones (page turns or scrolling, reading settings, your place kept).

### Changed

- Create a ZIM has bigger defaults: a whole site takes up to 10,000 pages, 4 GB and 10 links deep; a video up to 16 GB.
- Create a ZIM, whole site: an address with a path captures only what is under that path (#93).

### Fixed

- Discover's cards work in every language, reading each wiki's own pages.
- A capture cut short by a limit says so on its card and in the ZIM's info panel, with a button to capture again without limits.
- Whole-site captures with the zimit engine run zimit.
- The apps on a phone: the header hides while you scroll, a video fills a sideways screen, and Back returns to your place in a list.
- A bookmark added with the Bookmarks list open appears in it at once (#96).
- Zimi no longer reopens every ZIM on each start after an upgrade.
- A capture with no page limit shows its progress again.
- Search snippets no longer show a page's scripts.

## [1.10.3] - 2026-09-24

### Fixed

- Search finds an article under its other names again: "العائلة اللغوية" leads to "أسرة لغات", as in Kiwix (#86). Title indexes rebuild in the background after the update; search keeps working while they do.
- Quick search answers in about a tenth of a second on a large library, including for words not searched recently. It read hundreds of rows per ZIM from disk; it now reads the title index alone, and finds matches it used to miss.
- Making a subreddit into a ZIM works again: SQLAlchemy 2.1, released 2026-09-24, broke the Reddit maker's build. It is pinned below 2.1, and a maker installed with 2.1 is reinstalled the next time it runs online.
- A search made in the first seconds after Zimi starts, before its title indexes are ready, no longer keeps its empty answer for 15 minutes.
- Manage → Server shows the background work still running under the cache sizes: title indexes, the Q-ID scan, did-you-mean and ZimiTube descriptions, each with what it is on and how far along, refreshing until it is done; then it says nothing is building.
- Create a ZIM: a site capture's **Max pages** takes any number and its size budget any size, and 0 means no limit for either. They used to be cut to 50,000 pages and 64 GB without a word.

## [1.10.2] - 2026-09-23

A fix-up release from a pass over every feature Zimi has claimed since 1.0.

### Changed

- Release files are named `Zimi-<version>-<platform>-<chip>`: `Zimi-1.10.2-macOS-AppleSilicon.dmg`, `-macOS-Intel.dmg`, `-Windows-x64-Setup.exe`, `-Windows-x64.zip`, `-Linux-x64.AppImage`, `-Linux-x64.snap`. Updates and Homebrew follow the new names.
- Nearby announces this server on the network only when it is switched on. Every install announced itself before, whatever the switch said.
- "Remember me" keeps a session, not the admin password. A password stored by an earlier version is removed from the browser. Changing the password asks for the current one.
- Preferred languages narrow search. Other languages stay as dimmed pills you can tap.
- A medicine or Wikipedia ZIM in two flavors (maxi and nopic) is served once, as the richer one, and old links to the other flavor redirect.

- The desktop app can open Zimi to other devices on the network, from a switch in Settings (off by default). It shows the address to open on a phone. A visitor reads the library; Manage still needs the admin password, which is set on the computer running Zimi (#90).

### Fixed

- The Linux snap opens its window on a real desktop (#81).
- Apps switched off in Settings stay off (#88).
- Quick search answers in a fraction of a second. Multi-word queries fell back to a slow title scan on most ZIMs, and index builds on the server stalled searches while they ran; big builds now run in a process of their own.
- Did-you-mean works from startup on every ZIM. Its vocabulary was stale, built late and partial.
- Search puts the article titled as typed first, shows the article's lead sentence as the snippet, and says when it was throttled.
- The language globe offers the same article in another language, or nothing. It offered look-alikes (English Water gave Spanish "Inodoro").
- The Q-ID badge shows from the start instead of after hours of indexing.
- Book of the Day is the same book on every visit that day.
- The On This Day card shows its date; recent history shows page titles, not file names.
- A mouse wheel scrolls the Discover strip and the pill rows.
- Reader View draws one line under the title; tap-to-zoom, Print, Share and Define work on every article; the PDF viewer follows the language setting.
- A link to a missing article shows a page with a library search, not raw JSON.
- The almanac: Hebrew dates, moon-phase marks, the meteor "Peak!" day, the time zone label, BC years, the shallow penumbral eclipses, and "beyond range" where an estimate stops holding.
- "About this data" in the almanac says where each number comes from.
- ZimiTube reads current Kiwix video ZIMs: multi-language TED (`ted_mul`) and youtube2zim 3.x channels such as CrashCourse and Blender Studio, with their subtitles (#89).
- ZimiTube shows videos Zimi made and one card per TED talk; a talk whose video is missing says so.
- ZimiTube search finds a video by its description as well as its title, for every source; multi-language TED and youtube2zim 3.x descriptions are read once in the background, so the feed opens without waiting for them, and the player shows the whole description.
- The catalog: `ZIMI_OFFLINE` stays offline, "Part of" badges stay within a project, seeding survives being switched off and on, and a small library's size is not 0 B.
- Nearby tells two servers on one host apart, and keeps its ZIM count current.
- Maps: search from a map opened by link, Enter flies to the place, and visitors can open the map picker.
- The Mac app reports its real version, so Sparkle stops offering an update that is already installed.
- Manage no longer sticks on "Loading..." after a correct password.
- A title index build interrupted by a restart no longer fails every start after it.
- `zimi serve` prints its `READY <port>` line whole; a log line from startup could split it, and a script waiting for it missed it.

## [1.10.1] - 2026-09-22

### Fixed

- An article reached through a redirect, or a section of one, opens in ZIMs whose titles are not Latin: Arabic, Cyrillic, Chinese and the rest. The redirect's address went out unencoded and the reader was told the server had failed (#86). Downloading an EPUB, or a ZIM from a peer, failed the same way when its name was not Latin; both now carry the name as RFC 6266 does.
- Starting the server no longer waits on the Creator pane's engine check, which launches a browser to find out whether a browser is installed. It ran during boot; on a slow or busy machine that delayed the moment Zimi began answering. It now runs well after startup.
- The Linux snap runs. 1.10.0's snap installed and then did nothing, silently: the app undid the GTK and WebKitGTK setup the snap's GNOME layer had done, could not open a window, and fell back to a browser a confined snap cannot open (#81). The build now installs the snap and opens its window before a release can carry it.

## [1.10.0] - 2026-09-21

Offline maps, four apps over the library, a catalog that works with no internet, and the Linux desktop app fixed.

### Maps

- Map ZIMs open in the reader: Kiwix's 193 regional maps and StreetZim builds.
- The position lives in the address, so links and bookmarks return to the same place and zoom.
- Place search in the search bar: towns, streets and addresses on StreetZim maps, place pages on Kiwix maps.
- A picker switches maps at the same spot, with the catalog's maps of here under it.
- StreetZim is a second catalog source, from the Internet Archive.
- A map's top bar: no read-aloud, Reader View or type size. Random rolls a place.

### Apps

A row of four, first among the sources. Offered per server (`ZIMI_APPS`, or Preferences) or per account.

- ZimiTube: every video ZIM as one feed. Subtitles, Up next, autoplay, a dock, theater, picture in picture.
- ZimiExchange: every Stack Exchange site as one place. Shelves, tags, paged lists, the accepted answer first.
- Reddot: subreddits as ZIMs. `zimi create r/<name>` builds one with ArcticZim. Shelves, Top and New, comment trees, follows.
- Videos, questions and posts go into history and bookmarks, and open back into their app.
- Shared links survive a sign-in. Right to left with the shell. One card when two ZIMs carry the same thing.
- App routes in the OpenAPI document, and five MCP tools.

### Catalog, Create, ops

- The catalog works offline: a snapshot in the package, the live one cached after the first fetch.
- Import .warc, .warc.gz and .wacz from the Create page.
- A site's page limit goes from 5,000 to 50,000.
- Video ZIMs take H.264 first, so they play on any iPhone.
- An env panel lists every `ZIMI_*` variable in effect.
- Podman: a rootless run line, a Quadlet unit, and a CI job.

### Fixed

- The Linux desktop app opens (#81). Every AppImage and snap since 1.8 died on launch or showed a black window.
- The desktop app keeps bookmarks, history and settings between launches.
- `zimi desktop` works from a pip install (`pip install 'zimi[desktop]'`).
- A role or allowlist change no longer resets public access to Open.
- Manage no longer sticks on "Loading…" after a sign-in.
- Create asks for the password before it opens.
- Download badges only on the gear and the Manage row (#80).
- ZIMs without a full-text index answer the search bar from their titles.
- PDFs: no read-aloud or type size, and the viewer follows the app's language.
- Catalog: a single-file entry shows its size, language counts match the view, category marks are drawn.
- Windows: a file replaced mid-read no longer fails the write.

## [1.9.6] - 2026-09-18

### Fixed

- The portable Windows zip starts. Files extracted from a downloaded zip carry Windows's mark of the web, and .NET refused to load Zimi's runtime library while it was there, so the app died before its window opened. It now clears the mark from its own libraries at launch. The installer was never affected.
- A BitTorrent download survives a restart without re-checking the whole partial file. A clean shutdown was deleting the resume data it had just written; on a NAS that meant minutes of a counter climbing from zero. While a re-check does happen, the row now says "Verifying what is already on disk" instead of looking like a download starting over.
- The Downloads tab lists downloads above seeds, shows the recent rate and a time remaining on every row, and no longer flickers its icons every few seconds.
- Opening a /w/ deep link leaves one history entry, not three, and Forward works after Back in the reader (#78).
- Search results that cannot be opened are no longer shown.
- Pages that fill themselves in after loading (the PDF viewer, maps) no longer collapse to nothing.

### Added

- The Server pane lists every ZIMI_* variable in effect, with secrets masked, so a setting that is disabled from the environment says why.

## [1.9.5] - 2026-09-14

### Fixed

- Settings stopped being deleted. Discover's cache cleanup was removing any stored key whose name began the same way its own did, which quietly reset "Darken articles", the Discover scroll position and the downloads filter every time the home screen drew (#65).
- Agents reading through MCP can pass a path with or without the source name in front of it, on every tool that takes one.

## [1.9.4] - 2026-09-13

### Added

- Article theme: articles follow Zimi's theme, or pin them dark or light on their own.

### Fixed

- "Darken articles" is now "Simulate dark mode" and does one thing: darken ZIMs that have no dark mode of their own. It no longer forces pages that DO have one back to light.
- Articles follow Zimi rather than the operating system, so a dark Zimi on a light computer no longer opens a light article (#65).
- The Create page keeps its own header instead of showing the last ZIM you read, and drops the overflow menu and library controls that had nothing to act on there (#68).
- The BitTorrent reason line sits under its own description instead of stretching the column beside it (#74), and is translated rather than English in every language.
- The BitTorrent switch reads off and refuses the click when libtorrent is unavailable, instead of showing on beside the word "unavailable".
- The Discover strip can be scrolled again on a desktop (#75).
- Installing on 32-bit ARM, including Raspberry Pi OS, no longer fails outright: libtorrent publishes no wheel there, and pip was failing the whole install rather than skipping the accelerator.
- Agents reading through MCP can use the path that search printed. Reported and fixed by @TwoRobotsinaTrenchcoat.

## [1.9.3] - 2026-09-13

### Added

- Captures keep a site's light and dark faces, and open the one matching your theme.
- Captures made with the alive and zimit engines now carry their page list, source URL, pictures and creation record — in standard fields, so other readers benefit too.
- Sort the library alphabetically, by date added, by date updated or by article count (#67).
- Controls that cannot change say why: update frequency when the environment sets it (#69), BitTorrent when libtorrent is missing (#70).
- Random article works on a captured site, which also restores its Discover card.

### Fixed

- JavaScript sites work from a ZIM — draculatheme.com's theme switch and colour tabs included (#64).
- Darken articles works on every ZIM, in both directions (#65).
- PDFs open in the reader again (#71). Reported by Joe (WB3IHY).
- "Made here" in Manage → Creator finishes loading.
- A capture's before-and-after pictures compare the right two things.
- Cancelling a capture stops the browser it started.
- A filename with spaces no longer ends a capture.
- The engine suggested for a JavaScript app is one that can capture it, and the preview says what kind of page it found.
- Alive and zimit captures keep their two pictures.
- One captured site no longer spoils search suggestions across the whole library.
- Create starts the job you asked for even if you never leave the address field, and empties the form when it finishes.
- Places on unusual clocks show their time — Eucla, the Chathams, the Marquesas.
- The step rail on a running capture, and the Discover strip, stop drawing stray lines.

### Faster

- Discover no longer holds up the rest of the app while it fills.
- Manage → Creator opens at once instead of after several seconds.
- Background jobs stopped undoing each other's work, which had the disk measuring the same files over and over.
- The picture of the page being captured appears within seconds, on every engine.

## [1.9.2] - 2026-09-07

What the first two days of 1.9 turned up, and the instruments that keep it from turning up again.

### Added

- **`manage_open`: the opt out that does not ask where you are.** Every other answer to "I do not want a password" reasons about network position, and that has now been wrong twice. `manage_open: true` (or `ZIMI_MANAGE_OPEN=1`) means management asks for nothing: no password, no setup key, no question about the address. It announces itself in the log at every boot, because anyone who can reach the server can delete the library.
- **Every capture keeps two pictures.** The live page as the web served it, and the same page as this ZIM serves it, both full page, both taken under the same treatment, stored as metadata beside the illustration (not as entries) and shown side by side on the Create card and in About. The fast engine takes them too when a browser is installed. When the packaged page comes out a fraction of the live one's height, the job log says so: not a score, a collapse detector.
- A page's `background=` picture (body, table, cell — spacejam.com/1996 tiles its starfield that way) is now carried by both engines; before, the packaged page was black where the live one had stars. The first defect the two pictures caught.
- A ZIM under a megabyte no longer shows as 0 B on its card; sizes carry 1 KB resolution.
- **A page whose interface is JavaScript says so (#64).** A capture on an engine that drops scripts counts the page's script-driven controls and, when there are enough to be the interface, says they will be inert and names the alive engine.
- **The sidecar is patched for block-scoped globals (python-scraperlib#329).** wombat wraps inline scripts in a bare block, so a `const` declared in one script never reached another and nerdfonts.com's whole glyph table sat in the ZIM unreachable. At install, the sidecar's rewriter now hoists top-level `const`/`let`/`class` names the way `var` would have.
- **Reported sites go in a suite and stay there.** `tests/sites/reported.json` lists every site a user reported; `scripts/site_suite.py` captures each, opens it through the reader, compares the two pictures, and exercises the thing that was broken. Both #64 sites pass.

### Fixed

- **Darken articles did nothing on a captured site (#65).** Left to its default the checkbox lets a capture keep its own design; ticked, it now darkens the capture too, because the person asked.
- **`/health` reported an empty library on a full server**, since 1.8.0: it counted through the caller's allowlist, so an unauthenticated monitor saw zero of 73.
- **A page that writes its attributes in capitals** lost every lazy image and, when one was woken, came out as `<img SRC=src="...">`. Three bugs, one wrong assumption.
- **A media entry fetched without a Range was silently truncated** to one window: curl, wget, an `<a download>` saved 8 MB of a 30 MB video with no error. A whole request now streams the whole item in windows, each read under the lock, none held at once.
- **The hollow-block sweep collapsed painted bands** and forced a layout per block; it now checks background colour and batches its writes.
- **`wake_lazy` rewrote tags inside script strings**; it reads markup only now.
- **A class token named `data-empty` marked a real image source as a placeholder.**
- **A stylesheet that could not be rewritten was carried naked and silently**; it is logged.
- **Auto-language video captures dropped the video's own captions**; the original-language track rides along.
- **The content breakdown's parts did not add up to the whole**; the rounding remainder goes to the largest bucket.
- **The importer's heartbeat could traceback in a daemon thread** on a cancel.
- **A test fixture with one non-ASCII character failed only on Windows**, where the platform text encoding is cp1252. Every text file operation in the tests and scripts names UTF-8 now, and a contract test keeps it that way.

## [1.9.1] - 2026-09-06

Four fixes for what the first day of 1.9.0 turned up, one of them a security fix.

### Security

- **A reverse proxy on the same machine could hand out the first admin password (GHSA-5mw2-53vv-9pw6, again).** The bootstrap window waives the setup key for the machine running Zimi, and asked the resolved client address whether it was on that machine. Behind a reverse proxy on the same host, which is the standard NAS deployment, the forwarded address is correctly refused as a trusted-tier claim and the resolved address falls back to the proxy's own: loopback. Every remote client through that proxy read as being on the host and skipped the key. Being the host is now asked of the socket, and a forwarded request is never the host whatever the socket says. Anyone who ran 1.9.0 behind a same-host proxy with no admin password should set one.

### Added

- **`lan_admin`, for running with no password at all (#59).** The advisory closed a default that let an adjacent device race the owner for the first password. It also removed a way people genuinely run Zimi: one household, one LAN, no password. `lan_admin` (or `ZIMI_LAN_ADMIN=1`) says that the private network is a boundary you trust and restores the pre-1.9.0 behaviour. Off unless you turn it on, and it applies only while no password is set. It means a direct connection from that network: a request through a reverse proxy does not qualify, since Zimi cannot tell one client of a proxy from another.

### Fixed

- **The moon was upside down for half of every month (#60).** The sprite shades from a Sun vector already flipped for a waning moon, and the bright-limb angle carries that same flip, so every waning moon was turned a further 180 degrees: lit limb on the wrong side, maria inverted. The month's other half was right, which is why it read as random. The four places that draw a moon all agreed with each other and all agreed on the wrong number, so the test that compared them could not see it; there is now one that checks the answer against the sky instead.
- **`zimi import --setup` could set up a sidecar the server never looks at (#61).** It resolves its own data dir from the shell it runs in, so run from a terminal without the service's configuration it installs into a different library's state directory, reports success, and leaves the alive engine greyed out with nothing on screen to explain it. The Create page now names this server's directory in the command it gives you, so what you paste lands where the server looks.

## [1.9.0] - 2026-09-04

Zimi runs from a folder of ZIMs with no configuration, on a stick or a NAS or a fleet, and it makes ZIMs now.

### Added

- **ZIM creation (beta).** Paste an address and get a ZIM: one page, a list of pages, a whole site, a video playlist or channel, your bookmarks, or a folder on the server. Three engines (a plain fetch, a real browser laying the page out, or a recorded browser session that keeps the site's own JavaScript working offline), and the page picks one for you. Pages come out looking like the site. Ads and trackers are refused at capture time, and every ZIM carries openZIM-conformant metadata, an icon, and a record of the tools that made it. `zimi create` and `zimi import` do the same from the command line. Marked beta in the app, with a link for reporting a site that captured badly.
- **Zero-configuration serving.** `zimi serve` in or beside a folder of ZIMs just works: the directory is discovered, state lands in a `.zimi` folder beside the content or in a per-user cache when the media is read-only. `zimi config` prints every effective setting and where it came from: flag, environment, config file, discovery, or default.
- **The config file grew up.** manage, credentials, API token, offline, hot ZIMs and index throttle join the path and bind settings in `zimi.json`, with environment variables always winning and secrets masked in `zimi config` output.
- **`ZIMI_OFFLINE=1`, a provable air gap.** No torrent stack, no NAT probing, no update checks, no catalog or thumbnail fetches, verified by a test that records every outbound socket. `scripts/make-airgap-bundle.sh` builds a wheels-only installer that refuses to include anything needing a network.
- **Ops surface.** `/metrics` in Prometheus exposition format (admin-gated). `zimi backup` and `zimi restore` round-trip settings, bookmarks, collections and user data through one 0600 file, on demand. Reference docker-compose and Kubernetes manifests in `deploy/`.
- **Making things is a permission.** An account can be given the creator role: it makes ZIMs and manages what it made, without being an admin. A Creator pane shows a sortable inventory of everything this server has made.
- **App update awareness (#76).** Manage shows the current version and checks for releases on demand, with instructions matched to how Zimi was installed. Two channels, Latest and Beta, and an update delay that holds a release until it has been public for a chosen number of days.
- **Folders are categories.** A subfolder of the library files its folder name as a library section, no configuration, with per-ZIM overrides still winning. Quarantine and staging folders are excluded by a deny list and a `.nozim` marker.
- **In-article bookmarks (#65).** The reader chrome gains a bookmark button that opens your tree over the article.
- **Sharing created and exported ZIMs.** Export cards carry a Download button, and other Zimi instances on the LAN list them under On nearby devices.
- **A release gate.** `scripts/release-gate.sh` boots real servers against a real fixture library and drives search, reading, cross-ZIM resolution, language switching, creation, export, deletion, offline silence and authentication end to end before any release is tagged.
- **Sign-in through Cloudflare Access** (optional, off until configured): Zimi verifies the tunnel's signed identity header and signs people into ordinary Zimi accounts.

### Changed

- **Same-name collisions pick the richest build.** Two editions of one source resolve by flavor (maxi over nopic over mini) then by newer date, instead of by accidental alphabetical order.
- **Media serving is bounded.** A large video is served in windows, with Range, instead of being materialized in memory while every other reader waits.
- **Deleting a ZIM is a splice,** not a re-scan of every archive under the global lock.
- **Entry mimetypes are spec-clean.** Every ZIM Zimi writes, bookmark exports included, declares a bare text/html and puts the charset in the document, satisfying the ZIM Counter grammar.
- **`/manage/stats` is cheap by default,** with the expensive per-index walk behind a detail flag.

### Security

- **First-run admin takeover closed (GHSA-5mw2-53vv-9pw6, CWE-306).** On a passwordless instance, claiming the first admin password was allowed to any private-tier client: the whole LAN, a Docker bridge, a tailnet. An adjacent device could race the owner and lock them out. Bootstrap now has two doors: the machine running Zimi sets the first password with no secret, and any other device must present a one-time setup key the server prints on first start and invalidates the moment a password is set. Reported by EQSTLab.
- **Downloads authorize by one-time ticket,** and a claimed domain never leaks into an unresolved link.

### Fixed

- **Windows.** Deleting a ZIM answered "Failed to delete file" every time. Auto-update left every superseded edition on disk, silently. A stalled capture's browser could not be killed. Every ZIM built on Windows left four index scratch files beside it, and took its entry mimetypes from the machine's registry rather than from the spec. The cause of the first three is the same: Windows will not remove or replace a file that is still open, and Zimi released the file after acting on it rather than before. The Windows test suite had never run against a release; it now runs on every pull request, next to macOS Intel, Apple silicon, and the Linux the AppImage and snap are built on.
- **The Raspberry Pi crash (#51).** A finished download re-hashed the file and re-scanned every installed archive while holding the lock readers need. Registration is incremental now: worst lock wait 10.6s down to 0.45s, archives opened 53 down to 1. The same pattern was hunted out of bookmark export and deletion.
- **Flavor identity in the catalog (#50).** MDWiki's maxi and video builds no longer collide into two cards both claiming Full, and Update can no longer quietly fetch a ten gigabyte edition you never installed.
- **Real links everywhere (#49).** Logo, source tiles, search results and cards are genuine anchors: middle-click, right-click and open-in-new-tab behave like the web.
- **The snap launches (#55).** It was built against a newer glibc than its own base, so it died at startup for everyone; the build runner is pinned to the base it ships.
- **The MCP server survives `mcp` 2.0 (#52),** and `zimi[mcp]` resolves to a package that still has FastMCP.
- **The orrery obeys the time machine (#48).**
- **Exported bookmarks never dangle.** A link to an article left out of an export becomes that article's canonical address, which resolves back into the installed source ZIM when read inside Zimi.
- **Cross-ZIM link resolution actually reaches the browser.** The domain map behind it was an import-time snapshot a normal boot never refreshed; that class of staleness is now prevented structurally.
- **Seeding shows the live upload rate** next to connected peers, with the lifetime total in one place.
- **Idle instances with torrenting enabled no longer fetch the catalog at boot,** and a disconnecting reader is a debug line rather than a stack trace.

### Credit

Creation stands on other people's work: [yt-dlp](https://github.com/yt-dlp/yt-dlp) for video, [warc2zim](https://github.com/openzim/warc2zim) and [zimit](https://github.com/openzim/zimit) from openZIM for archive conversion and browser-based crawling, [Playwright](https://playwright.dev) and Chromium for the rendered and recording engines, [SingleFile](https://github.com/gildas-lormeau/SingleFile) and [browsertrix-behaviors](https://github.com/webrecorder/browsertrix-behaviors) as optional engines, and [StevenBlack/hosts](https://github.com/StevenBlack/hosts) for the ad and tracker list. The library rests on [Kiwix](https://kiwix.org) and [libzim](https://github.com/openzim/libzim).

## [1.8.2] - 2026-08-07

Bookmarks v2 is the centerpiece: nested folders, drag and drop, context menus, rename everywhere, and export to a named ZIM with sections (#45). Zimi also becomes a markedly politer member of the Kiwix ecosystem, with idle instances making zero catalog requests and active ones revalidating conditionally with gzip, and downloads and seeding get bulk controls and honest copy about what removing a seed actually does.

### Added

- **Bookmark folders.** Nested folders with inline create, collapse, drag and drop (bookmarks and folders), and right-click or long-press menus: Open, Move to, Rename, Remove. Individual bookmarks can be renamed, with empty rename reverting to the article title. Deleting a folder asks what happens to its contents.
- **Export bookmarks to ZIM (#45).** Tree selection across any mix of top-level and sub-folders, a user-chosen sanitized name, folders as sections inside one ZIM, empty folders kept as labeled sections instead of silently dropped, proper localized plurals, and creation dates shown on generated ZIMs.
- **Activity feed depth.** Bookmark exports and health checks appear in the activity badge and downloads panel with live progress.
- **Seed controls.** Pause all and Resume all for downloads and seeds, per-seed age from the seeding ledger, and Remove semantics with honest copy: sharing stops, files stay.
- **Offline honesty.** A cached app shell with an unreachable server shows a connection banner instead of an empty library.
- **Catalog backup timestamp.** The Mirror row shows when the offline catalog copy last updated.
- **Health report** flags zero-byte and missing media entries.
- **Almanac.** A time machine docked at the bottom of the page: tap the date heading to summon it, scrub the lever to travel, or type a destination into its readout. Travel stays live at 60fps. The world map gains real timezone geometry (Natural Earth, public domain) with true-shape zone highlighting, click-anywhere location, and 173 clickable cities. Moon phase, tilt and orientation now come from one shared computation everywhere they are drawn. Messages Across Time pills are themselves the article link.

### Changed

- **Kiwix ecosystem politeness.** Idle instances make zero kiwix.org requests; the background catalog refresh only runs when Mirror mode, auto-update, or recent catalog use needs it. Conditional requests with ETag revalidation, gzip transfer, longer server cache headers honored, a proper Zimi User-Agent with version and contact URL, jittered boot checks, and cooldown after failures.
- **Almanac chrome.** The header is unconditionally dark inside the Almanac, and reloading on the Almanac boots straight into it with no library flash.
- **Catalog multi-select.** Checkmarks render in light theme (a specificity bug hid them), boxes are smaller with unchanged 40px touch targets, and card text never overlaps the checkbox.
- **Users tab** organized into Your account, Public access, and Users sections.
- **Settings consistency.** All numeric inputs share the port box width; toggle rows get consistent vertical rhythm.
- **Bookmark iconography.** Thin-stroke folder and page icons matching the app's icon family replace OS-style glyphs.
- **Export terminology.** "Export" everywhere, matching the community request wording.

### Fixed

- Settings gear now works during the initial library scan (#44).
- Downloads panel buttons share one size system and no longer overflow (#46).
- Broken video articles show a clear "not included in this ZIM" message instead of a dead player.
- Travelling to a distant enough year could hang the page: an unbounded delta-T term inverted the Chinese calendar's day ordering and left its new-moon search running forever. The astronomy is now bounded on both ends, deep-time conversions say "beyond this calendar's range" instead of printing dates that do not exist, and BCE Persian dates round-trip correctly. Nothing changes for 1900-2150.
- Timezone anchors for Tbilisi and Baku fell through to Baghdad and Tehran, and Kolkata to Dhaka, so those cities showed a clock up to an hour wrong.
- Escape inside a month grid closed the whole Almanac instead of the grid.
- "Delete folder, keep bookmarks" orphaned the bookmarks invisibly; never shipped, caught in QA.
- "Remove all from seeding" could cancel in-flight downloads and delete their partial files.
- Bookmark rename input no longer exits edit mode on arrow keys or spacebar.
- Exports no longer silently drop empty selected folders, and an all-empty selection disables the button with an explanation.
- Export progress reports the final article count before the closing phase instead of appearing to stall.
- Math formulas in dark reading mode and image captions in light theme are legible.
- Context submenus fit the viewport on mobile, dismiss on tap-away, and stack above their trigger.
- Free clicks on the world map now draw the marker and zone highlight.
- Almanac scrub performance: moon sprite generation no longer does per-frame GPU readbacks, and travel no longer says Traveling after release.
- The sky scene no longer shifts into the hero cards during travel (the layout freeze was absorbing collapsed margins).
- Changing a checked catalog item's flavor updates the selection total and the queued URL; batch download would previously have fetched the originally selected flavor.
- The My Data card explains where data lives and what saving to your account does, branched by sign-in state.
- Myanmar resolves to +6:30 instead of Bangkok's +7.
- Holidays show full country names in Worldwide scope.

## [1.8.1] - 2026-07-28

A polish-and-hardening release on top of the Community Edition. The headline is
access control: a Zimi server can now be open, limited to a chosen set of ZIMs,
or sign-in-required — with the security model tightened end to end so private
really means private. "Did you mean?" grows up into the coverage 1.8.0 promised,
"sections" become "Categories", light mode gets a real contrast pass, and
downloads gain a nightly window and bandwidth caps.

### Added

- **Public-access modes — open / limited / private.** An anonymous (not
  signed-in) visitor now sees one of three things, set by the admin: the whole
  library (**open**, the default and the legacy behaviour), a chosen allowlist
  of ZIMs (**limited**), or a **sign-in-required** gate (**private**). Anonymous
  simply gets an allow-set instead of the all-access sentinel, so every existing
  choke point (`get_zim_files` / `list_zims` / `zim_allowed` / the search-cache
  key) filters it with no new leak surface. Admin-only `GET`/`POST
  /manage/public-access`, an `ZIMI_PUBLIC_ACCESS` env override, and a picker in
  the Users pane. A corrupt policy file fails **closed** to private.
- **Per-user server-side data.** A signed-in named user can save their
  bookmarks, history and preferences to their own server account (`/userdata`
  GET/POST), stored per-user under `ZIMI_DATA_DIR/userdata/`. The blob is gated
  to the **session** user — a user can only ever touch their own data; an
  anonymous or admin-without-a-named-user visitor keeps everything in the
  browser as before. Casefolded keys, size-capped, path-traversal refused.
- **Backup & export hub, rebuilt as two cards.** "**My data**" (this browser's
  bookmarks / history / preferences) and "**Server backup**" (the admin's
  library, collections and layout, plus every user's server-side data) are now
  clearly separated, each with its own Export and Import. Imports **merge** by
  default (union by identity, incoming wins) via a two-step preview→apply, with
  an overwrite escape hatch, and are **scope-validated** so a My-data bundle
  can't be applied on the Server card or vice-versa. Signed-in users get
  Save-to-server / Restore-from-server for their own data.
- **Scheduled downloads.** An optional nightly window (server-local time,
  overnight-spanning) holds downloads started outside it as `scheduled` and
  releases them when the window opens, with a per-download **start-now**
  override. Configurable in the UI or via `ZIMI_DL_WINDOW`.
- **Download bandwidth caps.** A shared token-bucket throttle paces all
  concurrent HTTP pulls to a single global **download** cap (N streams sum to
  the cap, not N × the cap); the cap is the same number as the BitTorrent down
  limit. An **upload** cap too, plus bulk **Pause / Resume / Delete-all**
  controls over the download queue.
- **BitTorrent tunables.** Max concurrent downloads (`active`) and the global
  peer-connection limit (`conns`) are now adjustable in Settings and via
  `ZIMI_BT`; the connection limit lands on the session at startup and can be
  changed live.
- **"Did you mean?" — the widening 1.8.0 promised.** The vocabulary now uses
  lossy-counting eviction plus stride sampling, so words spread thin across many
  titles (mitochondria, photosynthesis) survive the build instead of being
  dropped; a trigram index adds **distance-2** corrections for long words
  (`fotosynthesis` → `photosynthesis`); a frequency-ratio guard corrects a
  common-typo that is itself in the vocabulary (`einstien` → `einstein`) while
  leaving genuinely common words alone; and the vocabulary is persisted to disk
  and reloaded (invalidated by index changes or a builder-version bump) so it
  isn't rescanned every boot. Still fully offline and time-budgeted.
- **App theme switch — Auto / Dark / Light** for the whole UI, plus
  **auto-darken** for raw (non-Reader-View) ZIM articles when the app is dark,
  and a **Reader View Auto** theme that renders sepia in light mode.
- **zimgit / PDF collections, first-class.** A `zimgit-*` collection now renders
  as a searchable document list (title, author, size, description) instead of a
  raw ZIM page.
- **Video-ZIM polish** — a resume ledger that restores playback position,
  correct sizing on mobile, and a random-video card.
- **Almanac** — a real bright-star field in the sky scene, a **Regional /
  Worldwide** holidays toggle, a wider city set with click-anywhere map
  selection, its own header identity, and a larger library tap-through link map
  (every added Q-ID dual-verified against Wikidata).

### Changed

- **libtorrent now installs by default** via `pip` wherever a prebuilt wheel
  exists — CPython 3.9–3.13 on manylinux **and** musllinux (incl. aarch64),
  macOS and Windows — marker-gated below Python 3.14 (no wheel there yet, and no
  sdist) so a plain install never breaks on a new interpreter. Where no wheel
  exists, Zimi runs HTTP-only and prints the one-line fix; `pip install zimi[bt]`
  forces the attempt. The Dockerfile drops its separate libtorrent step (the
  requirement now resolves from `requirements.txt`); Python 3.13 is added to the
  classifiers.
- **Reader Define** popover clamps fully to the viewport and dismisses on scroll
  like a native menu; on touch it clears more room below the selection (away
  from the iOS system callout) and flips above when near the top of the screen.
- Server backup bundle bumped to **schema v3** (carries per-user server data).
- Repo layout: desktop build entry-points moved under `desktop/`, the Playwright
  config under `tests/`.

### Fixed

- **#38 — same-page `#fragment` links.** An in-page anchor in a single-page doc
  now scrolls in place instantly; it previously routed through a full
  `location.replace()` and hung behind the 15-second safety overlay, making
  every anchor jump look like a 15s page load.
- **Health report flags broken scrapes.** A ZIM that opens and reports entries
  can still be broken — every article a 0-byte shell, or its media all empty. A
  universal text-sanity sampler and a media sampler now catch both and demote
  the ZIM to a warning; a stray `.zim.torrent` metadata file is surfaced as a
  distinct info row, never as a broken ZIM.
- **iFixit snippets.** `extract_snippet` prefers a device page's own summary
  block over the one repeated featured-guide `<meta description>` baked into
  every iFixit page, without regressing ZIMs (wikipedia / gutenberg / ted) whose
  meta description *is* the right snippet.
- **Light mode contrast pass (WCAG AA)** — toggles, badges, amber ink, and
  disabled-field / blank-icon legibility; a redesigned, deterministic tile card;
  and a fix for the Safari tab-switch theme flash.
- **Move to…** stays in place when used from Settings, and its submenu clamps to
  the viewport.
- Raw-article horizontal overflow on narrow screens.
- iOS input-zoom guard on the private-mode login field; the inert Cancel button
  is hidden in the non-dismissible login gate.

### Security

- **Private/limited mode is fail-closed.** In private mode the request gate
  401s every read/data endpoint that isn't on a tiny login-surface allowlist —
  default-deny, so a newly added read endpoint is covered automatically rather
  than leaking until someone remembers to list it. In limited mode anonymous is
  filtered by every choke point, including the `zim_allowed` bypass paths
  (`/languages`, `/article-languages`, almanac-links).
- **The service worker never caches or serves stale identity endpoints.**
  `/whoami`, `/login`, `/logout`, `/list`, `/search`, `/suggest` and `/random`
  are now network-only. This closes two field bugs: a stale cached anonymous
  `/whoami` that re-showed the login screen after a successful sign-in ("sign in
  twice"), and a cached full-library `/list` that could be served to a
  now-anonymous visitor of a private instance on a network blip.
- **Admin session cookie.** The primary admin authenticates with a password
  Bearer that only rides `/manage/*`; the data endpoints (`/list`, `/search`)
  and the `/w/` reader iframe carry no Authorization header, so a private- or
  limited-mode admin loaded an empty library and blank article frames. Login and
  `/whoami` now mint an HttpOnly `zimi_session` admin cookie that authenticates
  both transports. It is unforgeable, never resolves as a named user, and is
  revoked server-side on logout and on password rotation.
- The `zimi_session` cookie sets `Secure` only behind an HTTPS proxy (a browser
  silently drops a Secure cookie over plain http, which is what broke logins on
  the LAN); `HttpOnly` and `SameSite=Lax` are always present.

## [1.8.0] - 2026-07-28 — the Community Edition

A release shaped by the people using Zimi: the open issues, the long-standing
asks from the wider ZIM ecosystem, and a week of field testing on real phones.
Reader View, read-aloud, word lookup, "did you mean", library organization,
filter pills — and the almanac now deep-links its stars, planets and people
straight into your installed encyclopedias, with a skeuomorphic time machine
that flies the whole sky to any date. Multiple named accounts with per-user
library allowlists arrive alongside a native Windows build, and under the hood
the torrent engine is finally in-process, with a real agent-facing API and
delta updates on top.

### Added

- **`GET /chunks`** — deterministic, embedding-free chunking of any article,
  built for RAG clients. Paragraph-aware packing to a `size` budget
  (200–4000 chars, default 1200) with a configurable `overlap` (default 120),
  `start`/`end` char offsets, and stable content-addressed chunk IDs: the same
  ZIM and parameters produce identical IDs on every server, and a ZIM update
  rolls them (cache invalidation for free). Text is capped by `CHUNK_MAX_TEXT`
  with a `truncated` flag so a giant article can't blow up a client. 404 for an
  unknown ZIM or path, 400 for bad params, rate-limited like `/search`.
- **MCP `get_chunks` tool** wrapping the same logic, so an agent can pull an
  article in ready-to-embed pieces without leaving the MCP surface.
- **`GET /openapi.json`** — a hand-authored OpenAPI 3.1 description of the read
  API (`/search`, `/suggest`, `/read`, `/w/{zim}/{path}`, `/list`, `/random`,
  `/health`, `/chunks`) with real parameter and response schemas. `info.version`
  tracks the running server version.
- **`docs/api-stability.md`** — which endpoints are stable, the additive-only
  JSON policy, and the one-minor-release deprecation notice. Plus an honest
  agent-cycle benchmark and methodology in `docs/benchmarks/2026-07-agent-api.md`.
- **"Did you mean?" spelling correction.** When a search turns up almost
  nothing, Zimi offers a correction drawn from a title-word vocabulary built
  from the ZIMs you actually have — fully offline, bounded so it never slows a
  search down. Surfaced as an additive `did_you_mean` field on `/search`, passed
  through MCP search, and rendered as a clickable line in the UI.
- **Read-aloud in the reader.** A speak/stop control uses the browser's offline
  speech synthesis to read the current article; it hides itself where the API
  isn't available.
- **Reader View.** A toggle re-renders the current article as a single
  distraction-free reading column inside the reader — ZIM chrome (navboxes,
  infoboxes, edit links, TOC) stripped, wide tables wrapped to scroll, Zimi's
  dark palette by default — with no reload or server round-trip. A settings
  palette adds designed Dark/Light/Sepia themes, serif/sans fonts, an A−/A+
  text-size control (85–130%), and an AUTO mode that opens eligible articles
  straight into Reader View without the raw white page flashing first.
  Preferences stick across article navigation and between sessions; PDFs and
  thin pages skip it silently.
- **Word lookup.** Select or double-tap a word in the reader and a Define
  popover pulls the first definition from the best installed Wiktionary ZIM —
  one suggest, one fetch, fully offline. It follows your language preference,
  works in the normal reader and Reader View, and stays dormant with zero UI
  when no Wiktionary is installed.
- **Tap-to-zoom images.** A scaled-down image in an article opens to full size
  in a lightbox on tap, and closes on tap-out or Escape.
- **Almanac deep-links into your library.** Entities across the almanac — the
  planets and interstellar probes in the orrery, the stars, planets and Moon in
  the star chart, and the named people, places and events in the panels —
  resolve against your installed Wikipedia/Vikidia ZIMs by Wikidata Q-ID in one
  batch when the almanac opens. A match becomes a direct tap-through to the
  installed article (canvas taps included, via hit-testing); anything
  unresolved stays plain text, so a link is never wrong. The resolver is pure
  SQLite over each ZIM's Q-ID index — no title guessing, no per-tap fetch, no
  miss toast.
- **The almanac's time machine.** The velocity scrubber and destination panel
  are replaced by a skeuomorphic instrument: a three-row time circuit (amber
  displayed date, neutral destination, dimmed now) beside a side-mounted brass
  lever you throw — ease it for minutes, throw it for centuries — with a single
  large readout while travelling and a transform-only landing shake (disabled
  under reduced motion). The sky, orrery, moon and every calendar move with the
  chosen moment. Type any year from −270000 to 270000; at extreme epochs, a
  panel whose calendar math runs out shows a quiet "beyond this calendar's
  range" note while the sky, orrery and deep-time carry on. 13 new i18n keys,
  parity across all ten locales.
- **Multiple user accounts.** Named accounts (on top of the existing password
  admin) with per-user ZIM allowlists that filter the whole read surface —
  search, read, suggest, random, list, chunks and almanac-links — for a
  signed-in user. Login mints an HttpOnly session cookie (so iframe reads carry
  it) and a Bearer token; users are auto-rejected from `/manage/*`. Admin and
  anonymous visitors are unchanged (all-access), and single-password installs
  need zero migration. A management username is now an optional, case-insensitive
  second factor for admin login (env var or a second line in the password file);
  the login field prefills `admin`. The search cache is keyed by allowlist
  identity so one user's results can never surface another's restricted ZIMs.
  The Users panel leads with Your Account (Change password / Log out as plain
  buttons) and lists only other users below — a solo admin sees no list.
- **Library health report.** A check in Manage → library opens each installed
  ZIM in turn and reports a per-ZIM ✓/⚠ table — main page, entry count,
  title/Q-ID index status, size against the catalog, age — with a summary line,
  flagging broken (0-entry or unopenable) sources.
- **Save your bookmarks to a ZIM.** A button in the bookmarks panel exports your
  local bookmarks to a standalone, portable `.zim` (one article per bookmark
  plus an index page) that any ZIM reader can open. Disabled when you have no
  bookmarks.
- **Print, Save as PDF, and Share.** A new row in the Reader palette prints or
  saves the current article as a PDF through the browser, and offers the native
  Share sheet where the platform supports it.
- **Seeding goals.** Each seed card shows lifetime uploaded bytes against its
  goal (ratio cap × file size) with a progress bar — e.g. "1.2 GB of 4.0 GB" —
  while a mirror-mode seed shows "shared · mirror ∞" and no cap. The uploaded
  total is read from the seed ledger, so it survives restarts.
- **Manage view: storage and download controls.** A caches bar breaks down
  Zimi's data directory by category (title indexes, Q-ID indexes, catalog
  caches, staging) with the top per-ZIM contributors, so you can see what's
  using disk without ever scanning the ZIM library. A per-download "switch to
  direct" button drops a stuck BitTorrent transfer to a plain HTTP pull, and the
  settings panel now prefetches so it opens instantly.
- **Keyboard-navigable card menu.** The right-click / ⋯ card context menu is now
  fully operable from the keyboard — arrow keys, Enter and Escape — with proper
  focus handling and ARIA roles.
- **Download-this-ZIM buttons** — on the source header and on every row in
  Manage, pointing at the existing `/dl/` peer endpoint. Each button is gated by
  a capability probe, so it only appears where the raw file can actually be
  pulled and the public WAN never sees a dead control.
- **Library filter pills** — the home library view gains All · Recently added ·
  Recently updated pills (30-day window, newest first), so a new ZIM is easy to
  find in a big library without searching (#34). Recent-search chips bring back
  your last searches with one tap, and language pills filter a multilingual
  library the same way the other views already could.
- **Organize your library** — right-click any ZIM (or use the ⋯ control on its
  row in Manage) to move it into another category, including brand-new custom
  ones, and reorder the home sections — default categories and collections
  alike — from a new Reorder panel in Manage preferences (#37).
- **Native Windows app** — a per-user Inno Setup installer
  (`Zimi-windows-x64-Setup.exe`, no UAC) that self-updates via WinSparkle,
  verified with the same signed appcast key as the macOS Sparkle path; updates
  install silently and relaunch on their own. A portable `Zimi-windows-x64.zip`
  (Edge WebView2 backend, in-process libtorrent when a wheel is available) is
  shipped beside it for no-install use. Both are built by the desktop release CI
  alongside the macOS DMGs and Linux AppImage/snap.
- **Delta updates over BitTorrent.** When updating a ZIM that has a torrent,
  Zimi copies the previous version into staging under the new name first, so
  libtorrent's hash check salvages every unchanged piece and only the changed
  pieces download. Wikipedia monthlies overlap heavily, so an update can pull a
  fraction of the full size. The download shows how much was reused; if there's
  no room to copy or anything goes wrong, it falls back to a normal full
  download. Zero new infrastructure.

### Changed

- BitTorrent engine: the bundled aria2c sidecar is replaced by in-process
  libtorrent. Real per-torrent stats, fast-resume across restarts, no more
  RPC ports or orphaned sidecar processes. Where libtorrent isn't available
  (e.g. bare `pip install zimi`), downloads simply use HTTP as always.
- **Cards show the real article count** — libzim's `article_count` rather than
  the raw entry count, which includes images, redirects and metadata. It's an
  additive cache field that fills in on the next natural metadata refresh;
  sources with a stale cache keep showing the entry count until then.
- The almanac's daylight labels read "Evening" and "Morning" (capitalized),
  matching the rest of the panel.
- **The Catalog renders instantly.** It now paints from its cached copy and
  refreshes in the background (stale-while-revalidate), and reuses the fetched
  feed for the rest of the session instead of re-downloading it.
- On smaller screens the home library's filter pills (recent searches,
  languages, recency) collapse into a single filter dropdown, so the header
  stays clean in a big multilingual library. Recency pills filter the home
  sections in place, the same way language pills do.
- **Everything user-visible is translated.** A full i18n audit closed English
  leaks across all ten locales, removed orphaned keys, and tightened Chinese
  typography — every string a user sees now has a translation in every language.
- **Checking for updates is fast again.** The Kiwix catalog has grown past
  3,600 entries; a cold update check used to fetch its OPDS pages one at a
  time (~16 s of "Loading…"). Pages now download concurrently and a warm
  cache still answers instantly.
- **One pill, everywhere.** Filter, language, source and category pills share
  a single geometry across search, home and management, and each filter row
  starts with an "All" pill — two clicks resets every search filter.
- **Language badges.** Home tiles and rows show a two-letter language badge
  on non-English ZIMs, and download/seed rows name their language — six
  same-named Wikipedias are finally tellable apart. Search-result source pills
  get the same treatment: when two share a display title (wikipedia and
  wikipedia_de both read "Wikipedia"), each colliding pill carries its language
  code while unique titles stay clean. Tiles got wider titles, the inactive
  favorite star stays hidden until hover, and the New/Updated badge moved off
  the source icon.
- **The sky-scene moon glides on time travel.** A focus-time jump — scrub,
  wheel/key step, Go, or Back to Now — now eases the moon to its new altitude
  and azimuth over ~500 ms inside the existing sky loop, retargeting from
  wherever it is on screen so rapid scrubbing glides instead of snapping and
  re-launching. Illumination updates on arrival; live loads and resizes are
  unchanged.
- **Calmer article header.** On desktop the reader controls (Reader View,
  text size, read-aloud) fold into the ⋯ menu like on mobile, and close is
  always the far-right button.
- **Section reorder grew its own view** — rows drag (keyboard arrows still
  work), collections sit in their own group, and ZIM row menus keep just
  "Move to…". The health report now spells out its badges ("Title index",
  "Q-ID index") and adds thousands separators to entry counts.

### Removed

- aria2 backend and bundling (Docker package, desktop sidecar binaries,
  `ZIMI_BT_BACKEND` selection). `ZIMI_BT` configuration is unchanged.

### Security

- On an internet-exposed Zimi with no management password set, the initial
  password-setup endpoint was reachable by public clients — a stranger could
  claim the instance before its owner. Initial setup now works only from
  private (LAN) addresses, like the rest of management; changing an existing
  password with the current password keeps working from anywhere.
- **Login is rate-limited.** `POST /login` — the one unauthenticated endpoint
  that runs PBKDF2 (600k rounds) — now has its own bucket
  (`ZIMI_RATE_LIMIT_LOGIN`, default 10/min), checked before any credential
  work, so it can no longer be used for unlimited password guessing or CPU
  exhaustion.
- **Allowlist leaks closed for limited accounts.** `GET /languages` read the
  raw ZIM cache, letting a `limited` user enumerate every installed ZIM by
  name; and the Q-ID interlanguage lookup answered from the SQLite index
  without the fail-closed allowlist check the other resolution strategies run,
  leaking ZIM names and article paths outside the user's allowlist. Both now
  filter to what the signed-in user is allowed to see.
- **Sessions expire.** Session tokens now carry a 30-day server-side TTL
  (`SESSION_TTL_S`), checked on every resolve and swept at login. A captured
  token is no longer a permanent credential, and `sessions.json` stops growing
  one entry per login forever.

### Fixed

- **"Did you mean?" actually fires now.** The spelling vocabulary was being
  built from whichever title indexes sorted first alphabetically inside a
  2-second budget — on a large library it never reached Wikipedia, and the
  trigger threshold was so strict that typo-matching junk results silenced
  it. The vocabulary now scans the biggest indexes first with room to
  finish, suggestions appear alongside weak result sets, and a typo that
  happens to exist in a few titles ("einstien") is still corrected when the
  real word vastly outweighs it.
- The almanac's Messages Across Time inscriptions (Rosetta Stone, Golden
  Record, Pioneer plaque, …) deep-link into your installed encyclopedias
  like the rest of the almanac — ten entities, verified both directions
  against Wikidata.
- **Almanac deep-links were silently dead on a full library.** The curated
  entity set had grown to 406 Q-IDs while `/almanac-links` rejects any batch
  over 400, so the client sent the whole set in one request, the endpoint
  400'd, and every almanac entity fell back to plain text — zero links even
  with a full English Wikipedia installed. The client now splits the set into
  chunks under the cap and merges the responses; a failed chunk retries on the
  next open while whatever resolved still renders, and a test pins the client
  chunk size against the server cap so the two can't drift back into the cliff.
- **Region-aware holidays and season names follow the map again.** After
  location storage moved to session storage this release, the holiday-region
  and hemisphere-season readers still read the old localStorage key, so
  clicking a country on the almanac map never changed which national holidays
  or season names rendered — it silently fell back to browser locale. Both now
  read through the shared session-storage getter.
- The search box has a clear (×) button, and the Updates line no longer
  strands on "Checking…" — one summary line that always reflects the
  result, with detail only when there are updates.

- **Interrupted downloads pick up where they left off.** Quitting or crashing
  mid-download no longer turns the partial file into "junk to clean up" —
  Retry resumes from the bytes already on disk (HTTP Range, with a size check
  so a changed remote file restarts clean), and the cleanup offer only lists
  genuinely orphaned partials, never anything a download still wants.
- **A failed partial-download cleanup can't spin forever.** When a mirror
  reports a different total size than the partial on disk, the download
  discards the partial and restarts clean — but if the delete failed (read-only
  mount, NFS lock, Windows sharing violation) the retry re-sent the same Range,
  got the same mismatched response, and recursed until the stack blew. It now
  fails the download with a generic message and the real reason logged, instead
  of dying with a RecursionError.
- **The update check can't hang.** A wedged connection to the Kiwix catalog
  used to spin "Loading…" forever (most visibly in the desktop app); the
  whole check is now bounded, and a failed catalog page is skipped instead
  of sinking the rest.
- The desktop reading ⋯ menu no longer lists Random and Language twice, the
  reader's serif font choice now applies to headings too, and the settings
  gear shows a single activity badge instead of stacking two.
- Orrery hover cards stay put while you mouse over to click their article
  link, and the Sun and the heliopause now link out like the planets do.
  The night sky also got real depth: a few hundred faint background stars,
  seeded deterministically and cached instead of re-rolled every frame.
- A passwordless Zimi asked non-local visitors for a password that didn't
  exist. Management is local-network-only until a password is set — the UI
  now says exactly that instead of showing a password prompt, and library
  data readers degrade gracefully on unreadable data directories instead of
  erroring (#36).
- Tailscale (and other CGNAT/overlay) clients are no longer treated as public,
  so management no longer locks when reaching Zimi over the tailnet. The
  100.64.0.0/10 range now counts as your private network by default; set
  `ZIMI_TRUST_CGNAT=0` to opt out (#36).
- LAN peer ZIM pulls now work over Tailscale/CGNAT (100.64.0.0/10) peers: the
  outbound pull gate honors the same `ZIMI_TRUST_CGNAT` knob as inbound trust,
  so tailnet peer-sharing no longer silently fails to pull.
- The almanac's meteor-shower list no longer jams the peak marker onto the
  line ("🌕 Poor Peak!"). Peak night now gets its own localized badge, styled
  like the other meteor labels and translated across all ten locales (#23).
- In-page `#fragment` links in single-page docs (devdocs) scroll to the right
  anchor instead of 404'ing — `/w/devdocs_en_markdown/index%23backslash` used
  to report `Entry 'index#backslash' not found`; the path is now split so the
  entry loads and the browser scrolls to the fragment (#38). Stray
  `<name>.zim.torrent` companions left in the ZIM directory by the old aria2
  era are migrated into the cache directory at startup and flagged as "not a
  ZIM" by the health report, so they stop showing up as broken sources (#38).
- Almanac Q-ID resolution never falls back to a wrong-language Wikipedia
  article — an entity resolves to your preferred language or stays plain text.
- **Windows crashes fixed.** All text file I/O is forced to UTF-8 (a cp1252
  decode crash on non-ASCII data), and the atomic JSON writer guards
  `os.fchmod`, which doesn't exist on Windows.
- New/Updated badges no longer light up an entire existing library as "New":
  `first_seen` is honest on a cache rebuild (backfilled from file mtime), and a
  mass badge-in no longer swallows a whole slow scan (#34).
- Saving the management password to the keychain and "remember me" now survive
  a password change.
- Reader palette meets AA contrast, Escape no longer dead-ends inside it, and
  the filter pills carry proper ARIA roles.
- Map ZIMs (Kiwix `maps_en_*`) render more reliably — vector-tile and GeoJSON
  responses now carry correct MIME types (`application/x-protobuf`,
  `application/geo+json`) so a tile loader gets protobuf, not octet-stream.

### Notes

- **Downgrade caveat:** once a management username is set, the password file
  gains a second line holding that username. A pre-1.8 server can't read the
  two-line format — if you roll back, delete the username line (or the whole
  file) so the older server reads it as a plain single-line hash again.

## [1.7.4] - 2026-07-20

A polish drop that closes the two live issues the post-1.7.3 code audit
surfaced, and grows the almanac up: an accurate Chinese calendar, a real
high-res moon, and a solar system you can travel out to. The moon finally
looks like the Moon.

### Almanac

- **Accurate Chinese calendar.** Replaced the mean-lunation approximation with
  real astronomy — month boundaries are true new moons in China Standard Time,
  leap months placed by the solar-term rule against the winter solstice.
  Verified against the Hong Kong Observatory (New Year dates and leap months
  2014–2033). It's a browsable calendar system again, with the 闰 leap-month
  marker and the correct zodiac animal.
- **Holidays land on every calendar.** Worldwide days, regional holidays, the
  Easter cycle, solstices, meteor showers and Hindu/Sikh festivals are now
  projected onto whatever calendar you're viewing (Hebrew, Islamic, Chinese…)
  instead of vanishing when you switch away from Gregorian.
- **A real high-resolution moon**, reprojected from NASA's seamless lunar
  albedo map — genuine crater detail and subtle true colour. The animated sky
  moon shares the hero's shading now, earthshine dark side and all.
- **Travel the solar system.** The interstellar probes — Voyager 1 & 2,
  Pioneer 10 & 11, New Horizons — are plotted at their real bearings out past
  Neptune and creep outward as the clock runs, framed by labelled asteroid,
  Kuiper and heliopause markers.
- **Easier location picking** — the world map cycles through overlapping
  cities on repeated clicks, and search reaches 354 cities.

### Security

- **`/dl/` no longer serves whole ZIMs to the public internet.** On a
  host-networked deploy behind a containerized reverse proxy, every WAN
  request reached Zimi from the docker bridge gateway — a private IP with no
  real client IP propagated — so the whole internet was classified "private"
  and could pull raw `.zim` files (public content, so not a data breach, but
  unmetered use of the operator's uplink) and got the trusted rate tier.
  Zimi now honours Cloudflare's un-forgeable `CF-Connecting-IP`, trusts a
  forwarded client only from a private proxy hop (optionally an explicit
  `ZIMI_TRUSTED_PROXIES` allowlist), and refuses a forwarded value that claims
  loopback. WAN clients resolve to their real IP again.

### Fixed

- **A libzim segfault under normal use.** Opening an article kicked off a
  background thread that read a shared libzim archive with no lock, while the
  request read the same archive — two threads in a non-thread-safe library, a
  silent crash. It now uses its own handle. Added a real-ZIM concurrency
  stress test so this class of bug can't hide behind mocked archives again.
- Search results could silently drop a ZIM under concurrent load (an archive
  published before its lock); the setup order is fixed.
- LAN peer discovery advertised the wrong BitTorrent port when a custom port
  was set; it now advertises the real one.
- Malformed HTTP Range headers no longer 500 the download endpoint.
- The almanac topbar showed the underlying ZIM's icon; the breadcrumb is now
  just "Zimi" while the almanac is open (you reach it only from home).
- Picking a location on the almanac's world map no longer rebuilds the whole
  panel — it refreshes the location-dependent pieces in place, so the page
  stops jumping and flashing on each click.

### Changed

- **The moon is beautiful now.** The hero and Today-card moon are rendered as
  a single physically-shaded sphere — a soft terminator, gentle limb
  darkening, the maria showing through, and a faint earthshine glow on the
  dark side of a crescent. Gone are the hard light/dark edge, the seam down
  the middle at the quarters, and the flat too-bright disc. The hero moon now
  renders at the display's device resolution (up to 512px) so its shading
  stays crisp when you lean in.
- **Country holidays get their own colour** on the calendar, apart from the
  worldwide observances (#33).

### Added

- **"New" and "Updated" badges** on ZIM cards, so fresh or changed sources
  stand out in a large library instead of being lost in the grid (#34). A
  fresh install gets a solid "New" pill; a source whose file changed on an
  update gets a quieter "Updated" pill. A badge clears the moment you open
  that ZIM, and auto-expires after a week even if you never do — so it never
  lingers.

## [1.7.3] - 2026-07-18

Both field reports closed — the downloads page no longer throttles itself
blank, and Central Europe reads its own timezone. Alongside that, the
almanac grew up: pick any day and the whole page follows it, the star chart
became something you can actually explore, and the history feed stopped
being a NASA-only timeline.

### Highlights

- **The downloads page stays put** while downloads run (#30).
- **Pick a day, the almanac follows** — moon, sun, history, sky, all of it.
- **An interactive star chart** you can scrub through time and drag across
  the Earth.
- **BitTorrent tells the truth** about whether it is actually running.

### Added

- **Star chart** — a planisphere of the sky above you: bright stars and
  constellations, the planets in their colours, and the Moon. Scrub twelve
  hours either way to watch the sky turn, tap anything to identify it, and
  drag the chart to stand somewhere else on Earth (drag far enough south and
  Polaris sets, as it should).
- **Pick any day on the calendar** and every panel that describes a moment
  re-draws for it — the moon and its numbers, sunrise and sunset, the sky
  scene, the star chart, meteor showers, eclipses, and that day's history.
  The world clock keeps reading now, because it is a clock.
- **On This Day** — a curated, offline feed of space and science milestones,
  84 dates from Luna and Leonov to Chandrayaan-3, Hayabusa, Chang'e and
  CERN, alongside Apollo and Voyager.
- **The Analemma** — the figure-eight the Sun traces over a year, drawn from
  the same offline solar maths as the sunrise times, with today marked.
- **Next full moon**, flagged as a supermoon when it falls near perigee.
- **Moon phases on the calendar** — the four turning points of each month.
- **Many more observance days** on the Gregorian calendar: a fuller set of
  UN international days and cultural observances every month, on top of the
  worldwide set and your region's national holidays.

### Fixed

- **Downloads and settings panels clearing themselves** (#30): with a
  download running, three separate pollers together exceeded the API rate
  limit and the panel 429'd itself blank. The read-only status endpoints now
  ride a generous budget that does not depend on how the client is
  classified, so it holds behind a reverse proxy and with a password set.
- **Downloads that hung forever** on a torrent with peers but no data — they
  now fall back to HTTP instead of sitting at "0% · 0.0 MB/s".
- **A green "ready" light over a dead engine**: a crashed BitTorrent sidecar
  left the status card claiming it was running.
- **Deleting a ZIM now stops seeding it.** The torrent used to keep
  advertising the missing file until the next maintenance sweep.
- **The mirror progress line freezing** mid-count after a single failed poll.
- **Timezone routing for Central Europe** (#28 follow-up): clicking a
  location in Germany (or Poland, Austria, Czechia…) resolved to London's
  timezone. It now matches real-city anchors by geography alone; Germany
  reads +2 (CEST), an hour ahead of London.
- **Almanac accuracy throughout**: moon phase naming, distance, crescent
  tilt and altitude; sun times in the selected location's timezone with
  proper twilight; Hebrew holidays in non-leap years; eclipse geometry (no
  more phantom eclipses); and the March equinox.
- **The hero moon's lit side faces the Sun.** A screen-rotation sign error
  flipped the crescent to the wrong side of the disc, so the big moon and
  the sky scene contradicted each other after sunset.
- **The sky scene's Sun sets in the west.** An unnormalized hour angle
  mirrored the Sun's azimuth to the wrong hemisphere on western-longitude
  evenings — the sunset painted on the eastern side of the scene.
- **Seeding actually works now — and survives restarts.** Two long-standing
  defects fell together: aria2's own ratio cap measures upload against the
  session's *downloaded* bytes, which is zero for a re-seed of a file
  already on disk — so every capped seed silently died the first time a
  real peer took a piece (only uncapped mirror seeds ever survived). And a
  restart could silently drop a live seed from aria2's session. Zimi now
  runs every seed uncapped at the aria2 layer and enforces your ratio cap
  itself — cumulatively, against file size, across restarts — and keeps
  its own ledger of intended seeds, restoring any that are missing at
  startup. Upload is booked every 30 seconds and flushed at shutdown, so
  the cap is enforced within half a minute and survives restarts to the
  byte. Deliberate stops (your stop button, seeding off, mirror off,
  deleting the ZIM) remove the intent, so nothing resurrects.
- **Selections no longer grey out** under the cursor, and today's date circle
  no longer pushes its holidays below the neighbouring cells.
- **Eclipse rows no longer name a visibility region.** The label came from
  sub-solar longitude alone and was wrong more often than right (the
  August 2026 totality over Greenland, Iceland and Spain read "Americas").
  Rows now show the eclipse date instead; real ground tracks come later.
- **The zodiac animal follows the Chinese year**, not the Gregorian one, so
  it no longer contradicts the year number beside it each January.

### Changed

- **The Chinese calendar grid view is withdrawn for now.** The approximation
  behind it has no leap months, which left the grid a full month off for
  stretches of leap years. The cross-reference row stays, marked "≈". The
  grid returns when real astronomical intercalation lands.
- The almanac was split into modules (shell, orrery, sky) after outgrowing a
  single 5,900-line file. No behaviour change.

## [1.7.2] - 2026-07-17

Both open field reports fixed within a day (#30, #28), and the
distribution story finished: desktop apps that torrent out of the box,
mirror nodes that can carry the whole catalog through an internet
blackout, and an almanac that tells the truth about every date it shows.
Rounded out with a sharing panel that's rock-solid and honest, and
BitTorrent that actually seeds what it says it will.

### Highlights

- **Desktop apps torrent out of the box.** The Mac and Linux apps now
  ship their own BitTorrent engine, signed and notarized with the app.
  Every install shares the load with the Kiwix mirrors, automatically.
- **Your router opens the door.** Like every real BT client: automatic
  UPnP port-forwarding, a port open/closed indicator, and a retry button,
  right in the BitTorrent settings. DHT is on, so magnet links and
  trackerless swarms just work.
- **Mirror mode is real now.** Flip one switch and Zimi seeds your whole
  library, uncapped, and archives the torrent for every catalog item —
  a single mirror node can bootstrap ZIM distribution for an entire
  offline network. Turning it off stops the mirror seeds (ordinary
  ratio-capped seeding continues) and never deletes the backup.
- **Built for the day the internet isn't there.** Every install keeps an
  offline copy of the catalog and a magnet link per installed ZIM. The
  catalog browses, searches, and installs from LAN peers with zero
  connectivity.
- **Honest seeding.** Seeds survive restarts, and the seeding panel
  shows snagged ones in red with the reason instead of hiding them.
- **The calendar is yours, wherever you are.** Click your location on
  the almanac map: national holidays follow (17 countries + a worldwide
  set), season names match your hemisphere, and equinoxes are computed
  to the minute. A new "About this data" section states the precision of
  every date on the page, in all 10 languages.
- **The world clock is alive**: 28 cities, one per UTC offset, each card
  tinted by its local daylight with solid sun/moon marks, the selected
  city glowing, and a digital card beside the analog clock — split-flap
  seconds, date, and timezone (PST/CET) included.
- **The BitTorrent port is editable in place** — change it and the
  engine respawns on the new port with UPnP re-mapped, live. Peer names
  apply instantly too (no more restart notes), and Mirror shows its
  progress while it seeds your library and backs up the catalog.
- **Panels stopped blanking themselves** (#30): the manage UI no longer
  trips Zimi's own rate limiter, and a rate-limited response keeps
  last-known content instead of clearing the page.
- **Downloads are stubborn now**: they survive server restarts, refuse
  to start when the disk can't fit them, and flip their catalog card to
  Installed the moment they land.
- **Standing maintenance**: catalog, port mapping, seeds, and magnets
  refresh themselves every 12 hours — no visit required.
- **One control for sharing speed**: set a max up/down rate right in the
  BitTorrent card (0 = unlimited); it governs downloads, personal seeds,
  and mirror alike. The Server → Sharing panel is now rock-solid — no
  layout jump, instant toggles, and status lights that never lie.

### Added

- **Global up/down bandwidth caps** for BitTorrent, set in MB/s in the
  Sharing panel (0 = unlimited). Applied to the whole aria2 engine —
  downloads, seeds, and mirror — so one pair of numbers governs all
  sharing speed. Live-adjustable without a restart.

- **Desktop apps torrent out of the box**: the DMG and AppImage now ship
  their own aria2 sidecar (hash-verified static build on Linux, relocated
  Homebrew build on macOS, codesigned and notarized with the app). The
  BT-first default finally applies to every install, not just Docker.
- **Port health in BitTorrent settings, like a real BT client**: an
  open/closed/unknown indicator for the listen port, automatic UPnP
  port-forwarding (on by default, stdlib implementation, fails soft), and
  a retry button that re-maps and re-tests on demand.
- **True mirror mode**: turning Mirror on now seeds your whole installed
  library — aria2 hash-checks each existing file and seeds it in place,
  uncapped, using saved .torrent files (works offline) or the catalog's
  torrent URLs. Seeds whose file an update replaced are retired
  automatically. Mirrors also archive the .torrent for every catalog
  item (~40-80 MB for the full catalog), making a mirror node a complete
  offline index: any ZIM can be fetched, verified, and re-seeded with no
  internet at all.
- **Post-world resilience**: the last good Kiwix catalog persists to disk
  and stays browsable when the internet is gone (with a quiet "showing
  catalog from <date>" note), and every BT download keeps its infohash,
  magnet link, and .torrent file so ZIMs can be re-seeded into offline
  swarms later.
- **Honest seeding**: completed BT downloads re-seed from the library
  file itself (the old in-place seed died silently on restart), and the
  seeding panel shows snagged seeds — errored or file-missing — in red
  instead of hiding them. Mirrors especially.
- **Nearby warns when it can't work**: Docker bridge mode advertises an
  unreachable container address; the Nearby card now says so and the
  ZIMI_NEARBY ip= field (or host networking) fixes it.
- **The almanac states its precision like an encyclopedia**: a new
  "About this data" section covers algorithms, calendar accuracy, and
  coverage in all 10 languages. Equinoxes and solstices are now computed
  (Meeus, verified to within ~1 minute of USNO reference times) instead
  of pinned to fixed dates, with hemisphere-aware season names — October
  is spring in Sydney.
- **Every install keeps the post-world basics**: the offline catalog
  copy plus a magnet link for each installed ZIM (infohash extracted
  from the catalog's torrents); mirrors additionally keep the .torrent
  files for the whole catalog. Turning Mirror off stops the seeds but
  never deletes the archive.
- **Standing maintenance every 12 hours**, no visit required: the
  offline catalog refreshes before it goes stale, the UPnP port mapping
  renews at half-lease (it silently expired after 24h otherwise), and
  magnet manifest / mirror seeds / torrent archive stay current.
- **DHT is on by default** (opt out with the ZIMI_BT dht= field):
  trackerless peer discovery makes magnet links usable and keeps swarms
  findable if the Kiwix trackers ever disappear. The routing table
  persists across restarts.
- Thumbnails prefetch gently in the background after a catalog fetch, so
  browsing doesn't trickle images in one at a time.

### Fixed

- **Downloads and settings panels no longer blank themselves** (#30):
  Zimi's own rate limiter was counting the manage UI's polling against the
  anonymous budget. Clients with a valid manage credential — or any
  private-network client on a passwordless instance — now get 10x headroom
  (`ZIMI_RATE_LIMIT_TRUSTED`), snippet fetches ride the roomier content
  bucket, and a 429 keeps the last-known panel content instead of
  rendering an empty state. The Server pane also no longer embeds the live
  seeding list, which used to grow and shrink under you — seeds live in
  the Downloads tab.
- **BitTorrent actually seeds now.** A completed BT download re-added its
  library-path seed *before* removing the staging torrent — same info-hash,
  so aria2 rejected the add as a duplicate and no seed was ever created
  (the staging torrent then snagged "file missing"). Now it removes then
  adds. Downloads that finish over HTTP (or fall back from BT when a
  torrent has no live seeders) seed too, instead of silently not sharing.
- **No more double entries in Downloads.** An in-flight BT download used
  to surface as both a download card and a "seed" card under All; the
  seeding view now excludes still-downloading torrents, and a completed
  download that's now seeding shows only its seed card.
- **Fresh builds show up immediately.** The service worker keys its cache
  on a content hash of the app bundle, so any deploy — even within the
  same version — installs a new worker that clears the stale cache.
  Previously same-version deploys served old JavaScript from cache.
- **The random button doesn't no-op.** An unlucky ZIM pick could return
  nothing and leave the dice looking dead; it now retries across a few
  sources (and the client retries) so the first roll always opens
  something.
- **The almanac speaks world, not American** (#28): Gregorian holidays
  are an international base plus one region pack (17 countries + EU
  catch-all) picked from the browser locale/timezone — a British calendar
  shows Guy Fawkes Night and bank holidays, not Thanksgiving. Clock
  changes follow the region's real rule. The timezone picker grows from
  16 to 28 cities covering every UTC offset in common use, including
  Central Europe ("Italy uses UK time" is fixed) and the half-offset
  zones, translated in all 10 languages.
- **Your location drives the calendar**: click anywhere on the almanac
  map and the holidays follow — Italy gets Ferragosto, all offline. A
  quiet caption says whose days are showing, and each national day
  carries a country tooltip.
- **The world clock is alive**: each city card is tinted by its local
  hour (day, dawn, dusk, night) with a small glyph — the grid reads as
  a band of daylight matching the map's terminator.
- Picture of the Day no longer shows yesterday's picture (the Discover
  cache keyed on the UTC date while content used the local date).
- Closing the reader now restores the underlying view's URL — a reload
  no longer reopens the article you just closed.
- Downloads survive restarts: pending and queued items persist and
  resubmit at startup through their validated entry points, resuming
  partial files. Downloads refuse to start when they would fill the disk
  (expected size + 2 GB floor, or the disk-pressure threshold).
- Passwordless instances accept management commands from the local
  network only; public clients must set a password first. Instances with
  a password are unchanged.
- RTL article/ZIM titles (Arabic, Hebrew, Farsi) no longer reshuffle
  neighboring punctuation in LTR chrome.
- Cross-ZIM duplicate suppression is regression-tested (bundle + subset
  libraries), and every locale file is CI-locked to the English key set
  so untranslated raw key names (#25's bug class) can't recur.

- Server startup no longer blocks on the BitTorrent sidecar: backend spawn
  and LAN discovery moved off the critical path, and the aria2 RPC probe is
  deadline-bounded. A half-dead process squatting the RPC port could
  previously stall startup for minutes (hung the desktop app at launch and
  the CI release smoke test).
- `SIGTERM` (docker stop, systemd) now exits through cleanup handlers, so
  the aria2 sidecar is reaped instead of orphaned.
- Test suite no longer spawns real aria2c sidecars or makes live network
  requests; a leaked sidecar from one run poisoned every later backend
  start on the same machine.

## [1.7.1] — 2026-07-15

Fast follow to v1.7.0, fixing the first two field reports and closing the
sharpest edges before more people hit them.

### Fixed

- **Updating ZIMs returned bare 400s** (#26): stale clients can send
  `http://` catalog URLs, which the https-only trust check rejected.
  Trusted hosts are now upgraded to `https://` instead, and every
  rejected download logs its reason so a syslog is enough to diagnose.
  The same report's "Request timed out" spam is also fixed: mirror-list
  resolution moved off the request thread, so starting downloads no
  longer stalls for slow metalink fetches.
- Saving a sharing setting on a read-only config directory now returns a
  clear error instead of silently failing (or crashing the request).
- **Screen-reader text visible under the almanac sky** (#25): the
  description now hides with inline styles and falls back to English
  wording, so stale cached stylesheets or translations can never render
  it visibly or as raw key names.
- **Stale caches can't disable the PWA again**: the service worker's
  version is stamped at serve time from the running server instead of a
  hardcoded constant (the constant went stale for a full release cycle
  once). The Snap package version is likewise derived from pyproject at
  build time.
- Queued downloads show the sweeping "preparing" bar instead of a
  stalled-looking 0% bar.
- Finishing a download while a catalog page is open flips its card to
  Installed immediately (peer pills included).
- Overlapping downloads-panel refreshes no longer double-fetch the
  library list.


## [1.7.0] — 2026-07-13

The "Reach + Pro" release. Addresses issue #15 (the warlordattack feedback set
covering UX at 1000+ ZIM scale) and issue #16 (Wikipedia maxi auto-updating to
mini), and delivers the Reach track: P2P distribution + accessibility.

### Highlights

- **Your downloads now share the load.** Every Zimi that can torrent
  automatically helps distribute ZIMs instead of leaning on the Kiwix
  mirrors. On by default, seeding capped at a polite 2x, controlled by
  real switches in Server Settings.
- **Share your library with nearby machines, no internet needed.** Flip
  on Nearby and Zimi instances find each other on your network. When a
  nearby machine already has a ZIM you're browsing, a green pill lights
  up on the catalog card.
- **Corruption-proof installs.** Every downloaded file, whether torrent,
  HTTP, or LAN peer, must pass structural validation before it touches
  your library. A broken transfer can never replace a good ZIM.
- **Accessible.** If you browse by keyboard, listen by screen reader, or
  need high contrast, accessibility is built-in. 100/100 Lighthouse
  score across the app.
- **The catalog and downloads got a real overhaul.** Batch-select many
  ZIMs and grab them at once, watch real per-file progress with pause
  and resume, see what you're seeding back, and let the catalog hide
  things you already have.
- **Smarter, safer updates.** A full "maxi" Wikipedia will never
  silently downgrade to "mini" again (#16), auto-update follows Kiwix's
  new mirror URLs (#20), and the updates panel shows exactly what's
  waiting.
- **Built for big libraries.** A live activity bar shows background
  work, hot-cache pins your most-used ZIMs for instant search, and
  startup is dramatically lighter (#15).

### Critical fix: BT two-phase GID bug (2026-07-13)

- **Fixed**: BT downloads via `.torrent` URL could install a full-size but
  structurally invalid ZIM. aria2 splits such downloads into a metadata
  fetch (the GID we polled) and a `followedBy` content transfer (which we
  never looked at) — the poll saw "complete" instantly and installed
  aria2's preallocated staging file. Status now follows the content GID,
  and two guards make a repeat impossible: no install while a `.aria2`
  control file exists, and every staged file must pass a libzim open
  before the atomic rename. This was the root cause of all previously
  observed ZIM corruption.
- Download UI: indeterminate "Connecting to swarm…" bar while the torrent
  resolves, real progress after — no more instant-100% lies.

### Configuration: two env vars instead of fifteen (2026-07-14)

- **Changed**: the BT/P2P env surface collapses into two compact vars:
  `ZIMI_BT` (`off`, or `on,port=6881,ratio=2,up=2048,mirror=off`) and
  `ZIMI_NEARBY` (`off`, or `on,name=my-zimi,public=off`). Any field you
  set is env-locked in the UI; fields you leave out stay UI-controlled —
  so `ZIMI_BT=port=16881` pins the port while the on/off switch stays
  yours. The old per-feature vars keep working undocumented.
- **Changed**: Nearby (LAN sharing) is opt-in — OFF by default. Talking
  to other machines on your network is one switch away, never a surprise.

### BitTorrent-first by default (2026-07-13)

- **Changed**: BT-first downloads are now ON by default — every Zimi that
  can torrent shares distribution load with the Kiwix mirrors instead of
  adding to it. Installs without `aria2c` fall back to plain HTTP
  automatically; `ZIMI_TORRENT=0` opts out. Completed downloads keep
  seeding to a 2× ratio cap (UI toggle, `ZIMI_SEED` env override).
- Status views and the activity poll now *peek* at the BT sidecar instead
  of lazily starting (or retry-spawning) it every tick.
- Desktop app does not yet bundle aria2 — planned for v1.7.1; until then
  desktop/pip users get BT by installing aria2 (`brew install aria2`).

### Release-candidate QA pass (2026-07-13)

- **Seeding controls**: "Seed while downloading" and "Mirror mode" are now
  real toggles in Server Settings, persisted server-side; an explicitly-set
  `ZIMI_SEED`/`ZIMI_MIRROR` env var wins and locks its toggle. Previously
  the UI told desktop users to set an env var.
- **Catalog polish**: denser cards, batch-select checkbox moved to the card
  corner, the batch-download bar hides outside the Catalog tab (selection
  kept), thumbnail failures fall back to letter icons, hierarchy copy
  humanized ("Most complete edition"), size-range tooltip.
- **Almanac**: clicking the sun map (or searching a city / using GPS) now
  syncs the highlighted timezone city to the new location.
- **Fixed**: `app.js` cache-busting hash now reflects the served (rewritten)
  content, so deploys that change only lazy-loaded assets propagate to
  immutable-cached clients; service worker version bumped (a stale constant
  made it unregister itself against a 1.7.0 server, disabling the PWA
  shell); anonymous loads of password-protected servers no longer log 401
  console errors; language-agnostic ZIMs no longer show an "ALL" badge.

### LAN peer ZIM sharing (Reach)

- **New**: download a ZIM directly from another Zimi instance on your LAN —
  no internet, no Kiwix. A peer serves its raw `.zim` over HTTP+Range at a
  new `/dl/<name>` endpoint; clicking the 📡 peer pill on an uninstalled
  catalog item pulls it straight from that peer (`/manage/download-from-peer`).
  Works fully offline. The puller reuses the existing download machinery
  (range/resume/atomic-rename) and verifies the transfer against the peer's
  advertised exact byte size.
- **Design**: HTTP is the universal transport; the LAN path needs no extra
  binary, so it works identically across Docker, `pip install`, and the
  desktop app. BitTorrent (aria2) remains an optional accelerator for
  internet/Kiwix-swarm downloads only. This replaces the previous peer pill,
  which *claimed* to pull from the LAN peer but actually downloaded from
  Kiwix over the internet (and failed offline).
- **Safety**: `/dl/` serves only to private/loopback clients by default
  (`ZIMI_PEER_SHARE`, on); `ZIMI_PEER_SHARE_PUBLIC=1` opts into serving the
  public internet. The download URL is built server-side from discovered
  peer state, so a client can't coerce a fetch of an arbitrary host.
- **Packaging fix**: `zeroconf` is now a real install dependency (was only
  in `requirements.txt`, so `pip install zimi` had no peer discovery), and
  the desktop PyInstaller spec now bundles `zeroconf` + the `p2p`/
  `p2p_discovery` modules (previously omitted).

### Auto-update host allowlist (#20)

- **Fix**: auto-update rejected ~40 ZIMs with "URL must be from
  download.kiwix.org" because Kiwix now serves catalog URLs from
  `lbo.download.kiwix.org` (load-balanced origin). The validator now
  accepts any `*.kiwix.org` subdomain plus the
  `dumps.wikimedia.org/kiwix/` mirror. Still requires `https://`; rejects
  third-party hosts to prevent attacker-injected metadata. Affects
  `/manage/download` and the `.torrent` companion resolver.

### Background activity bar (#15)

- **New**: a thin status row below the topbar surfaces what the server
  is doing in the background — indexing, downloads, queued items, and
  seeding count — on one line. Reported by warlordattack (#15) who runs
  Zimi with 1067 ZIMs and described the post-startup churn as invisible
  ("perhaps there could be some way to show small information on what is
  happening in the background"). Auto-hides when nothing is happening;
  slides down on appear, slides up when idle. Polls `/manage/activity`
  every 5s while active, every 30s while idle. Doesn't permanently die
  on network blips; client paths that trigger work (`/manage/cache-action`,
  `/manage/download`, `/manage/download-batch`) nudge the poller so the
  bar surfaces within ~250ms. Designed precision-density / Linear style:
  `var(--text2)` labels, single `var(--amber)` accent on the actively-
  building ZIM name, no icons or shadows, `role=status aria-live=polite`
  with re-announce only on content change.

### Startup performance & memory bound (efficient-startup)

- **Startup is sequential and lazy by default.** Two changes drop peak
  startup memory dramatically:
  1. The five parallel warmer threads (one with a 4-way ThreadPool inside)
     collapsed into one named worker (`zimi-startup-worker`) running
     phases in order.
  2. With no `hot.json` configured, Archive handles open lazily on first
     use rather than being eagerly pooled at startup. Search is unaffected
     — title indexes are SQLite, not libzim, and the worker still builds
     them before search is offered.
  Synthetic measurement with 70 stub ZIMs × 10MB payload: peak RSS delta
  dropped from ~700 MB to ~0 MB. Hot-list users (env `ZIMI_HOT_ZIMS` or
  `hot.json`) still get pre-warming for the listed ZIMs only.
- **Index staleness check is content-addressed with mtime fast-path.**
  Stored ZIM mtime is checked first (matches → no libzim open). On
  mismatch (e.g., redownload), the ZIM's stable UUID from libzim's
  archive header is the tiebreaker — same content = same UUID, so a
  redownload of the same release no longer triggers a full rebuild.
  mtime is refreshed on UUID match so subsequent checks hit the fast
  path. Legacy mtime-only indexes are honored on match.
- **Concurrent index-build calls are serialized.** A completed download
  used to trigger `_build_all_qid_indexes` on a fresh thread that could
  race the startup worker (two threads opening the same Archive). Both
  `_build_all_title_indexes` and `_build_all_qid_indexes` now serialize
  through their own lock; late callers wait, then run with a fresh ZIM
  list so newly-arrived ZIMs are picked up.
- **`_loadavg_throttle()`** sleeps briefly between per-ZIM index builds
  when 5-min loadavg / nproc exceeds 0.8. Covers title-index build,
  Q-ID build, and FTS5 auto-build. Yields to a busy host (e.g., NAS
  during RAID rebuild). Disable with `ZIMI_INDEX_THROTTLE=0`.
- **Orphan `.tmp` cleanup.** `_clean_stale_title_indexes` and the
  Q-ID cleanup loop now remove `<name>.db.tmp` and
  `<name>.qid.db.tmp` artifacts left behind by interrupted builds
  (SIGKILL during write).
- **Docker `HEALTHCHECK --start-period` 30s → 10m.** First cold start
  may build SQLite title indexes from scratch for every ZIM
  (Wikipedia EN can take 5+ min on a fragile host). The longer grace
  prevents crash-looping during initial build.

### Added

- **Pro hot-cache** — Pin selected ZIMs in memory at startup so cold ones stay
  lazy. `ZIMI_HOT_ZIMS` env var (csv) overrides `ZIMI_DATA_DIR/hot.json`. New
  `GET/POST /manage/hot` endpoints. UI in Server settings with search box,
  select-all/none, and threshold-based collapse for small libraries (#15-5b)
- **Download queue** — Concurrent-download cap (default 3, env-overridable via
  `ZIMI_MAX_CONCURRENT_DOWNLOADS`); extras queue smallest-first to maximize
  early throughput (#15-2c)
- **Multi-select downloads** — Floating action bar with selection count, total
  size, Clear, and Download Selected. Uses new `POST /manage/download-batch`
  with size hints feeding the queue order (#15-2a)
- **Pause / resume on downloads** — `/manage/pause` and `/manage/resume`
  toggle a per-download flag the read loop respects. Slot stays held so
  pausing some downloads redirects bandwidth to others (#15-2f)
- **Filter pills on Downloads tab** — All / Downloading / Queued / Completed
  with counts, persisted in localStorage (#15-2g)
- **Catalog hierarchy detection** — Heuristic detects bundle/subset
  relationships across catalog items (e.g. wikipedia_en_top is part of
  wikipedia_en_all). Surfaced as badges: green "Already covered by ..." on
  installed bundles, gray "Part of ...", amber "Includes N smaller variants",
  green "Strictly contains all parts" coverage signal, orange "N fresher
  subset(s)" freshness signal. `?include_hierarchy=1` on /manage/catalog
  (#15-3)
- **SearXNG integration** — `/search` results now include a `category` field
  (general/images/video) so SearXNG can route hits to the right tab. Engine
  template + setup guide at `docs/integrations/searxng.md` (#15-4)
- **OpenWebUI / generic-AI** — MCP integration docs at
  `docs/integrations/openwebui.md` (#15-7)
- **Updates detail panel** — Click "N available" in Library card to expand a
  list with installed-date → latest-date and full filename diff per ZIM. New
  `/manage/updates` endpoint backs the UI (#15-7b, #16-2)
- **Top-search analytics** — `/manage/usage` reports `top_searches` with
  bounded LRU counter (5000 keys cap). Grafana-scrapeable as plain JSON
  (#15-8)
- **Cache management UI** — Server-settings buttons: Clear search cache,
  Clear suggest cache, Rebuild title indexes, Rebuild Q-ID indexes. Backed
  by `POST /manage/cache-action` (v1.6.1 follow-up)
- **Languages preference** — Pill multi-select in Preferences (13 common
  languages + multi). Catalog filter respects the choice when no per-tab
  language pill is set (#15-6)
- **Default download flavor preference** — Pill radio: Full (with images),
  No images, Mini. The user's preference becomes the default in every
  flavor-selector dropdown (#15-6c)
- **Updates Available section** — Pending updates bubble to the top of the
  Installed view in their own amber-headed group instead of mixing with
  category sections
- **Plan docs** — `docs/plans/2026-04-26-p2p-torrent-sharing.md` and
  `docs/plans/2026-04-26-accessibility.md` for the Reach track
- **BitTorrent transport (opt-in)** — `ZIMI_TORRENT=1` enables the
  bundled aria2 sidecar. Downloads with a Kiwix `.torrent` companion
  use BT first; HTTP mirrors are tried on no-peers / hash mismatch.
  Completed files seed by default (capped at 2× ratio, disk-pressure
  auto-pause, `ZIMI_SEED=0` to disable). Active downloads show a small
  amber `BT · Np` pill on their card.
  - Server-settings shows live aria2 status (port, backend, ready/off
    state) and a per-torrent list with peer count, uploaded bytes,
    ratio, and a ratio progress bar
  - `GET /manage/bt-status`, `GET /manage/seeding` expose the data
  - Backend abstraction (`BTBackend`) keeps room for qBittorrent /
    Transmission / Deluge as drop-in implementations (the *arr-stack
    pattern: reuse the existing client's UI for power users)
- **LAN peer discovery (opt-in)** — `_zimi._tcp.local` advertised via
  Zeroconf with TXT records (version, zim_count, port, bt_port). New
  `GET /manage/peers` returns discovered peers. `ZIMI_PEER_DISCOVERY=0`
  disables. Note: in Docker bridge mode, mDNS multicast doesn't reach
  the LAN — use `network_mode: host` to expose discovery beyond the
  container
- **Become-a-mirror toggle (#19, W3.6)** — `ZIMI_MIRROR=1` flips
  Zimi from "personal seeder" (default 2× ratio cap) to "public
  mirror" with effectively-uncapped ratio (1000×) and raised upload
  bandwidth (default 10 MB/s, both env-overridable). New
  `effective_seed_options()` returns mirror-or-personal aria2 caps;
  `_try_bt_download` uses it transparently. New `/manage/mirror`
  endpoint exposes `{enabled, ratio_cap, upload_kb}`. Server
  settings shows a "📡 Mirror active" row when on, with the active
  ratio + upload-cap visible. 12 unit tests cover env parsing,
  default caps, override fallback, status dict shape, and the
  effective-options branching
- **Custom peer name (`ZIMI_PEER_NAME`)** — override the auto-
  detected `zimi-<hostname>` advertised on mDNS with a friendly
  string ("Eric Home Mirror"). Sanitized to `[a-zA-Z0-9-_ ]`,
  capped at 63 chars, falls back to hostname if empty after
  sanitization. Server settings BT/Seeding panel now shows
  "Advertising as ___ · N peers" so users can confirm what name
  the LAN sees.
- **Catalog peer pills (clickable)** — when a discovered LAN peer
  already has a ZIM, a small green "📡 peer-name" pill appears on
  its catalog card. Phase 1 (informational) and phase 2 (clickable)
  both shipped this release.
  - Phase 1: clients fetch each peer's `/list` via the cached
    `GET /manage/peers/list?peer=NAME` endpoint and match by
    stripped filename stem
  - Phase 2: the pill is now a real button that triggers the
    download for the user's preferred flavor (full → nopic → mini,
    or whatever the Preferences default is). BT swarm naturally
    pulls bytes from the LAN peer — TCP RTT is an order of
    magnitude lower than WAN, so the swarm prefers the LAN path
    automatically; we just trigger the download and surface a
    toast: "Starting download — elpnas on your LAN should serve
    the bytes."
  - Pill is keyboard-focusable with a green focus ring; touch
    target is 24×24 (WCAG 2.5.5)
- **Accessibility track (#19)** — Reach goal: build once and benefit
  every screen-reader, keyboard, and low-vision user, forever.
  - Skip-to-main-content link, first tab-stop, hidden until focused
  - `role="dialog" aria-modal="true" aria-labelledby="pw-title"` on
    the password modal, with Esc-to-close and Tab focus-trap that
    cycles within the modal so keyboard users can't accidentally
    escape into the background page. Focus is restored to the
    previously-focused element on close
  - `role="search"` + visually-hidden `<label>` on the topbar search,
    plus `aria-autocomplete="list"` and `aria-controls="suggest-dropdown"`
    so suggestions announce correctly
  - `role="status" aria-live="polite"` toast region. `_showToast()`
    now mirrors text into the live region so non-sighted users hear
    the same feedback sighted users see
  - High-contrast amber `:focus-visible` ring across the SPA (2px,
    offset 2px). Buttons and inputs that style their own focus opt
    out via `:not(:focus-visible)`
  - `<label for>` association added to onboarding ZIM-folder field
    and password input (was placeholder-only)
  - **ZIM article HTML rewriter** (opt-in via Preferences →
    "Improve ZIM article accessibility"): when on, every `/w/*`
    article is run through `zimi.a11y.rewrite_html()`, which adds
    missing `alt=""` to images (decorative-by-default per WCAG
    1.1.1), promotes the first `<div class="title">` to `<h1>` when
    no real `<h1>` exists, and fills `<html lang>` from the ZIM's
    language metadata. 21 unit tests cover each transform plus
    idempotency and malformed-input safety. Default off so byte-
    purist users get the original HTML; toggle persists in
    localStorage. Activated per-request via `?a11y=1` query param.
    Live measurement on the Wikipedia Albert Einstein article: 25
    additional images announced (was 17/42 with alt; now 42/42)
  - **`forced-colors` (Windows High Contrast) support** — system
    colors (`Highlight`, `ButtonText`, `ButtonFace`, `ButtonBorder`)
    applied to focus rings, buttons, and pills so the user's chosen
    OS scheme is honored end-to-end
  - **Almanac sky scene now described for screen readers** — the
    canvas-based sky animation gets a sibling `<div class="sr-only">`
    populated from the same astronomical data we render visually.
    Reads like: "Almanac sky for Monday April 27, 1:45 PM. Sun 47°
    above the horizon. Moon 83% illuminated, 23° above the horizon.
    412 stars visible above the horizon." Updates once per render
    (the per-frame visuals are decorative)
  - `prefers-reduced-motion: reduce` already gated transitions
    globally; left as-is
  - **Topbar icon buttons** — every icon-only button (random,
    library, language, manage, open-in-browser, save, more) now
    has both an `aria-label` and a `data-i18n-aria` so screen
    readers announce the action in the user's chosen UI language.
    Decorative SVGs and emoji glyphs marked `aria-hidden="true"`
  - **Keyboard navigation audit (Task 2)** — programmatically walked
    Tab order across home, manage, and reader views. Findings:
    - 171 focusable elements on home, 114 in manage panel — **0
      unnamed** (every interactive element has aria-label, title,
      visible text, or a wrapping/associated label)
    - First Tab stop is the skip-to-main-content link
    - Esc cascades correctly: closes library panel → hides suggest
      dropdown → closes almanac → exits reader → clears search
      input → exits source/manage view, in that order, never trapping
    - Two-step Esc on search (1st: hide dropdown, 2nd: clear input)
      is intentional so users can see results before discarding
  - **Two-machine LAN test** — spun up a second Zimi instance on a
    LAN host (`:9000`), bound to 0.0.0.0 with 3 ZIMs. Verified:
    - `dns-sd -B _zimi._tcp local.` from a third device on the LAN
      sees both instances simultaneously
    - NAS `/manage/peers` lists the second host with the right
      host/port/zim-count
    - Mac `/manage/peers` lists `zimi-elpnas` (69 ZIMs)
    - 8 catalog cards on the Mac show clickable "📡 elpnas" pills
      after drilling into the wikipedia category — first time
      real-world peer pills rendered
    - During the test, found and fixed one bug: peer-stem keys kept
      the flavor suffix (`_nopic`) but catalog `name` doesn't.
      Now indexing both flavor-stripped and dated stems
  - **Lighthouse a11y score: 84 → 100/100** in three deploys; every
    weighted audit passes. Specific fixes:
    - `--text2` color bumped from `#6e6e7a` (3.85:1) to `#8a8a94`
      (5.75:1) — passes WCAG AA against `--bg`. `--text3` reserved
      for large-text only with the contract documented in the CSS
    - JS-rendered images get `alt=""` (decorative — the source label
      next to them already conveys the same info): discover-card
      thumbnails, `dc-zim-icon`, source-pill icons, manage-card
      icons, drilldown grid icons. Closes 88 `image-alt` violations
    - WCAG 2.5.5 minimum touch targets: `.star-btn`, `.flavor-pill`,
      `.dl-pause-btn`, `.dl-cancel-btn`, `.dl-retry-btn` all bumped
      to `min-height: 24px` with proper padding so click/tap is
      reliable on touch devices
    - WCAG 1.4.1: footer links get a dotted underline so they don't
      rely on color alone to be distinguishable from surrounding text
- **Networking** — Default Docker compose flips to `network_mode: host`
  so mDNS + BT seeding work out of the box. New
  `docs/deployment-networking.md` covers tradeoffs (host / bridge /
  macvlan), Synology Avahi coexistence, Cloudflare Tunnel WAN-seeding
  limits

### Changed

- **Downloads is its own manage subtab** alongside Installed / Catalog /
  Collections / Activity instead of rendering above them. Active-count
  badge on the tab label. Subtab order optimized for frequency-of-use
  (#15-2b)
- **Catalog + Downloads use a responsive grid layout**
  (`grid-template-columns: repeat(auto-fill, minmax(320px, 1fr))`) so wide
  screens fit 2-3 cards per row, narrow screens fall back to 1. Catalog
  cards stack icon + info + actions vertically inside grid cells for a
  compact card aesthetic (#15-2d, #15-2d')
- **Installed and already-covered catalog items** are dimmed and pushed to
  the back of the sort so actionable items rise to the top (#15-3b)
- **Catalog item-installed matching** now also tries the prefix derived from
  the OPDS download_url. Recovers cases where Kiwix returns a truncated
  `name` field (`canadian_prep_*` vs `canadian_prepper_*`) (#15-8a)
- **Auto-version rewriter** now also processes inline `/static/X?v=N` refs
  inside app.js, served from memory. Prevents Cloudflare-immutable cache
  staleness on lazy-loaded sub-bundles (almanac.js)
- 25+ new i18n keys localized in all 10 supported languages

### Fixed

- **Wikipedia maxi auto-updating to mini** (#16) — `_check_updates` now
  filters catalog candidates to the SAME flavor as the installed file. A
  newer mini will never silently replace a maxi. New `_detect_flavor()`
  helper handles maxi/nopic/mini/None cases. Six new tests including the
  exact bug scenario verbatim
- **Almanac crash on render** — `_METEOR_SHOWERS` table only had `key`
  fields, but two callers passed `s.name` (undefined) to `_th()`. New
  `_showerName(s)` translator + defensive `_th()` against undefined input
- **Bitwarden / 1Password ignoring the manage password input** —
  `data-1p-ignore` was on the password modal field; removed. Form now
  uses the standard `current-password` autocomplete contract (#15-1a)
- **"Remember me" did not persist across tab close** — was using
  `sessionStorage`. Now uses `localStorage` when checked, `sessionStorage`
  when unchecked. Logout clears both (#15-1b)
- **Pre-existing TestSearchAllContract no-op patches** — surfaced when new
  test files imported zimi early; replaced with proper string-form
  `@patch("zimi.server.get_zim_files")` so the patches actually patch

### Performance

- Search now searches only the user's preferred languages by default when
  set, avoiding per-ZIM Xapian work on irrelevant ZIMs
- Search-query counter for top-N is bounded so distinct-query patterns
  can't grow it unboundedly

### Tooling

- `package.json`'s default `npm test` placeholder now runs `pytest -q`
- `pyproject.toml` excludes the data-dependent `test_article_languages.py`
  from default pytest runs (run explicitly when investigating ZIM-data
  drift)
- `deploy.sh` order is now `down → build → up` (was `build → down → up`,
  which raced the container-name cleanup) and ships the entire `zimi/`
  package via tar so new modules deploy automatically

## [1.6.5] — 2026-04-28

CI bite fix. Pure infrastructure — no user-facing changes from 1.6.4.

### Fixed

- **`READY <port>` not emitted by `zimi serve`** — the macOS / Linux
  desktop release smoke test in CI grep'd stdout for `READY <port>`
  to capture the bound port (needed when `--port 0` lets the OS
  choose). Server never emitted that line, so every desktop release
  build (v1.6.1 / v1.6.2 / v1.6.3 / v1.6.4) failed its push-trigger
  smoke and required a manual `workflow_dispatch` re-run. Now `serve`
  prints `READY <port>` immediately after the HTTP server binds —
  with `flush=True` so stdout buffers don't hide it.

### Tooling

- **`tests/test_serve_smoke.py`** — five-test suite that subprocesses
  `python -m zimi serve --port 0` with an empty ZIM dir and verifies
  the contract end-to-end (READY emit, /health, /list, /search, /).
  Runs in regular `pytest` so the failure that bit v1.6.4 surfaces
  on the PR rather than after merge in the release pipeline.

## [1.6.4] — 2026-04-28

A "hold-you-over" patch release with the most impactful bug fixes
from the in-progress v1.7.0 Reach release. Cherry-picked individually,
each one validated. Larger Reach work (P2P, mDNS, mirror toggle,
accessibility, BT seeding, peer pills) ships separately when v1.7.0
finishes its full validation pass.

### Fixed

- **`/docs/docs/` doubling on zimit-scraped ZIMs** (#17, ma-javaqueen)
  — ZIMs scraped by `zimit` ship with wombat.js, which rewrites
  `<a href>` ATTRIBUTES to look like the original archived URL
  (e.g. `https://ersatztv.org/docs/`) AND installs its own click
  handler that re-resolves them — doubling the path on every nested
  navigation. The iframe click chaperon now uses Kiwix's
  `_no_rewrite=true` trick to ask wombat for the actual in-archive
  URL, and registers with `capture: true` so it runs before wombat's
  interceptor. Verified end-to-end on the reporter's
  `ersatztv_2026-04.zim`. Regression test in
  `tests/test_iframe_link_chaperon.py` asserts the JS source keeps
  the four invariants (`_no_rewrite=true`, prev-flag restore,
  `capture:true`, the explanatory comment).

- **Wikipedia maxi auto-updating to mini** (#16) — `_check_updates`
  now filters catalog candidates to the SAME flavor as the installed
  file. A newer mini will never silently replace a maxi. New
  `_detect_flavor()` helper handles maxi/nopic/mini/None cases. Six
  new tests including the exact bug scenario verbatim.

- **Bitwarden / 1Password ignoring the manage password input**
  (#15-1a) — `data-1p-ignore` was on the password modal field;
  removed. Form now uses the standard `current-password` autocomplete
  contract.

- **"Remember me" did not persist across tab close** (#15-1b) — was
  using `sessionStorage`. Now uses `localStorage` when checked,
  `sessionStorage` when unchecked. Logout clears both.

- **Catalog item-installed matching** (#15-8a) — now also tries the
  prefix derived from the OPDS `download_url`. Recovers cases where
  Kiwix returns a truncated `name` field (`canadian_prep_*` vs
  `canadian_prepper_*`).

- **Missing `_updateDownloadsTabBadge` function definition** —
  internal call existed but the function body was missing on certain
  code paths.

### Added

- **Search results carry a `category` field** (#15-4) — each result
  is tagged general/images/video so SearXNG (and any future router)
  can route hits to the right tab.

- **Top-search analytics** (#15-9) — `/manage/usage` reports
  `top_searches` with a bounded LRU counter (5000-key cap).

### Changed

- **Auto-version rewriter** now also processes inline `/static/X?v=N`
  refs inside `app.js`. Prevents Cloudflare-immutable cache staleness
  on lazy-loaded sub-bundles (e.g. `almanac.js`).

- **`pyproject.toml`** excludes `tests/test_article_languages.py`
  from default `pytest` runs (data-dependent suite; run explicitly
  when investigating ZIM-data drift).

## [1.6.3] — 2026-04-05

### Fixed
- MCP server now warms search indexes on startup (search was returning empty results)

### Changed
- Extracted `warm_indexes()` from `serve()` so MCP and HTTP servers share the same startup path

## [1.6.2] — 2026-04-04

### Fixed
- Fresh Docker installs locked behind password prompt with no password to enter (#12)
- Removed `Sec-Fetch-Site` header dependency from all auth decisions
- Token generation and password removal errors now show user-facing messages

### Changed
- Auth accepts password or API token as Bearer on all requests (no header sniffing)
- API token requires a password to be set first
- Password can't be removed while an API token is active

### Removed
- 15 unused screenshots from repository
- Stale RELEASE_NOTES_v1.6.md

## [1.6.1] — 2026-03-27

### Fixed
- Ctrl+click and middle-click now open articles in new browser tabs everywhere
- Search/catalog filter pills left-aligned when overflowing (highest count visible first)
- devdocs name collision: CSS and Git no longer parsed as language codes
- Empty password file no longer triggers false auth prompt
- Discover cards more reliable on cold start (15s timeout + auto-retry)
- Auth unchanged: browser requests use password, API requests require token

### Changed
- Removed in-app tab bar (deferred to future release)
- Browser tabs open with full Zimi UI (`?view=1`)
- Cmd+click on Today card opens Almanac in new tab
- Cache info section in Server settings (title/Q-ID index sizes)
- 15 remaining hardcoded strings localized in all 10 languages

## [1.6.0] — 2026-03-19

The Language Release.

### Added
- 10-language UI (en, fr, de, es, pt, ru, ar, hi, zh, he) with auto-detection and full RTL layout
- Cross-language article navigation via Wikidata Q-IDs and exact title matching
- Q-ID badge on source cards showing cross-language linking support
- Language filtering in search (`/search?lang=XX`), catalog, and homepage source labels
- Tab bar with Cmd/Ctrl+click to open articles in background tabs
- PWA: service worker with offline fallback, web app manifest
- Messages Across Time: 10 historical inscriptions spanning 3,700 years in up to 10 languages
- Golden Record gallery with 49 NASA Voyager images
- Real star catalog (59 stars from Yale BSC) with 10 constellations in simulated sky
- 4 new MCP tools: `article_languages`, `read_with_links`, `deep_search`, language-filtered `search`
- API token system for programmatic access (generate/revoke tokens)
- Stable 4-icon topbar layout (close button replaces gear when reader is open)

### Changed
- Split server.py into 7 focused modules (980-line core + 6 specialized modules)
- Extracted CSS and JS from index.html into separate static files
- Separated browser auth (password) from API auth (tokens)
- Catalog language filtering is now instant (cached client-side, no server round-trips)
- Search filter pills sorted by result count in compact scrollable rows
- Orrery speed slider extended to 100M× with 3-phase acceleration
- Almanac calendar systems ordered chronologically
- Real star positions replace random dots; corrected moon parallactic angle
- Kiwix catalog thumbnails proxied server-side with 24-hour caching
- Sanitized all 500 error responses

### Fixed
- Desktop app white flash on startup
- Language pills disappearing after deep search completes
- Three-letter language codes showing as raw abbreviations in catalog
- Hebrew Wikipedia not matching for cross-language interlinking
- Partial Discover cards caching all day
- Cross-language article matching false positives (character overlap guard)
- Language dropdown async/await race conditions
- Discover card flash/pop on re-render
- PDF download from viewer showing white page instead of saving file
- Catalog language filter not drilling down into full results
- PDF.js locale suffix for English

### Security
- Rate limiting on /manage/ endpoints
- Hardened thumbnail proxy: blocked redirects, rejected non-image content
- Salted password hashing
- X-Content-Type-Options and Referrer-Policy headers

### Removed
- Translation feature (Zimi is offline-first; use multilingual ZIMs instead)
- Article map (deferred to future release)
- Eclipse simulation from almanac

## [1.5.0] — 2026-03-04

Discover, bookmarks, cross-ZIM links, and the Space almanac.

### Added
- Added Discover section with 9 daily editorial cards (Picture of the Day, On This Day, Quote, Word, Book, Destination, Talk, Comic, Country)
- Added bookmarks, search history, and browse history with Library slide-out panel
- Added cross-ZIM link highlighting with dotted underline for installed sources
- Added search result thumbnails and right-click context menu (Open in New Tab, Copy Link, Copy Title)
- Added Cmd/Ctrl+click and middle-click to open articles in new browser tabs
- Added Space almanac: hero moon, simulated sky, orrery, Tonight's Sky, meteors, events, deep time
- Added interactive calendar browser with 7 calendar systems and timezone picker
- Added macOS-style tabbed settings panel, manual ZIM import, and mirror downloads
- Added persistent suggest cache across server restarts

### Changed
- Rewrote search to use parallel B-tree title index (3,000x faster suggestions, eliminated FTS5)
- Added 6-layer startup warmup for near-instant first search
- Replaced hand-drawn canvas map with Natural Earth SVG in almanac
- Separated `ZIMI_DATA_DIR` from `ZIM_DIR` for independent configuration

### Fixed
- Fixed Wikiquote attribution parsing for multi-word names
- Fixed cross-ZIM resolution for MediaWiki `?title=` permanent link URLs
- Fixed PDF viewer through Cloudflare CDN with `?raw=1` parameter
- Fixed deadlock in lock contention under concurrent requests
- Fixed download reliability and temp file cleanup

## [1.4.0] — 2026-02-21

PDF viewer, navigation history, packaging, and auto-updates.

### Added
- Added embedded PDF viewer using pdf.js for zimgit documents
- Added navigation history with back button trail and long-press menu
- Added Sparkle auto-updater for macOS desktop app
- Added Homebrew cask, Linux AppImage, and Snap distribution
- Added macOS code signing, notarization, and arch-specific builds (Apple Silicon + Intel)
- Added gzip compression for static file serving

### Changed
- Restructured codebase into Python package for PyPI and Snap distribution

### Fixed
- Fixed PDF title showing "PDF.js viewer" instead of article name
- Fixed iframe polluting browser history (back button inconsistency)
- Fixed in-ZIM navigation for sites with original-domain baseURI

## [1.3.0] — 2026-02-17

Browse Library, desktop app, and mobile polish.

### Added
- Added Browse Library category gallery view with grouped catalog items
- Added desktop app via pywebview with `zimi desktop` subcommand
- Added `serve --ui` flag for launching with native window
- Added iOS web app support

### Fixed
- Fixed mobile Manage view layout
- Fixed "Other" category display and scroll-to-top behavior

## [1.2.0] — 2026-02-16

Progressive search and collections.

### Added
- Added progressive search with SQLite title index
- Added collections for organizing and scoping searches

## [1.1.0] — 2026-02-14

Security, auto-updates, and UI polish.

### Added
- Added rate limiting, server metrics, and safe download system with integrity checks
- Added auto-update checking and flavor picker for ZIM variant selection
- Added deep link routing

### Fixed
- Fixed cache invalidation, X-Forwarded-For security validation, and thread safety issues

## [1.0.0] — 2026-02-12

Initial release — offline knowledge server for ZIM files.

### Added
- Added HTTP API with JSON endpoints for search, read, suggest, list, and random
- Added single-page web UI with dark theme and cross-source search
- Added MCP server for Claude Code and AI agent integration
- Added Docker support
- Added support for regular ZIMs, zimgit PDF collections, and OPDS catalog

[Unreleased]: https://github.com/epheterson/zimi/compare/v1.6.3...HEAD
[1.6.3]: https://github.com/epheterson/zimi/compare/v1.6.2...v1.6.3
[1.6.2]: https://github.com/epheterson/zimi/compare/v1.6.1...v1.6.2
[1.6.1]: https://github.com/epheterson/zimi/compare/v1.6.0...v1.6.1
[1.6.0]: https://github.com/epheterson/zimi/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/epheterson/zimi/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/epheterson/zimi/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/epheterson/zimi/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/epheterson/zimi/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/epheterson/zimi/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/epheterson/zimi/releases/tag/v1.0.0
