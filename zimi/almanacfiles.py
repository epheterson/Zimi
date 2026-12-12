"""The Almanac's files, listed once.

Everything that needs to know which files make up the Almanac reads this list:
the stage that builds its own ZIM (almanacstage.py) and the build hash the
service worker's cache is keyed on (http.py). A file missing from here ships
behind a stale cache, so tests/test_almanac_files.py fails when a file under
static/ is not listed.
"""

#: What the Almanac loads when it opens, in order (they share one global scope).
#: index.html's head names the first ones (_ALMANAC_MODULES), app.js adds the rest.
SCRIPTS = (
    "capability.js",
    "almanac-links.js",
    "almanac-orrery.js",
    "almanac-sky.js",
    "almanac-skygl.js",
    "almanac-onesky.js",
    "zone-places.js",
    "almanac-skyfacts.js",
    "almanac-skyscene.js",
    "almanac.js",
    "almanac-3dmath.js",
    "almanac-3dinput.js",
    "almanac-earth.js",
)
#: Loaded later, on first use, by the Almanac itself (by relative URL).
LAZY = (
    "almanac-sun.js",
    "almanac-staticglobe.js",
    "almanac-look.js",
    "almanac-oneland.js",
    "almanac-skyland.js",
    "almanac-skyfind.js",
    "almanac-terrain.js",
    "almanac-terrainshade.js",
    "almanac-standlook.js",
    "almanac-standhost.js",
    "almanac-standgl.js",
    "almanac-stand.js",
    "almanac-oneair.js",
    "almanac-weight.js",
    "almanac-sites.js",
    "almanac-sites-ground.js",
    "almanac-sites-drive.js",
    "almanac-sites-launch.js",
    "almanac-sites-trail.js",
    "almanac-devils.js",
    "almanac-plumes.js",
    "almanac-giants.js",
    "almanac-rings.js",
    "almanac-missions.js",
    "almanac-missions-plan.js",
    "almanac-3dui.js",
    "almanac-sent.js",
    "almanac-places.js",
    "almanac-spin.js",
    "almanac-hd.js",
    "almanac-craft.js",
    "almanac-craft-types.js",
    "almanac-worldorbits.js",
    "almanac-info.js",
    "almanac-minor.js",
    "almanac-small.js",
    "almanac-padview.js",
    "almanac-sats.js",
    "almanac-moments.js",
    "almanac-orrery3d.js",
    "almanac-fly.js",
    "almanac-debug3d.js",
    "almanac-tides.js",
    "almanac-tides.css",
    "almanac-reference.css",
    "almanac-reference.js",
    "almanac-navdata.js",
    "almanac-tables.js",
)
STYLES = ("almanac.css",)
#: Files only Zimi's own server uses: the Almanac's ZIM does not carry them.
SERVER_ONLY = (
    "almanac-gamesky.js",  # ZimiGames' Sky Detective study
    "almanac-maps.js",  # the Home map picker's world and place maps
)

#: Every Almanac file served from static/ (what the build hash covers).
ALL = SCRIPTS + LAZY + STYLES + SERVER_ONLY
