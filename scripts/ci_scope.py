"""What a pull request's tests cover: the part of the suite its diff can change.

Two groups of tests are slow and reach only their own area: the Almanac's (its 3D views, sky and tables) and the
Games'. A pull request that touches no path of a group skips that group's tests; a push to main, a manual run, and a
pull request that touches the group's paths (or the test harness itself) run it. Everything else, the quick tier and the
core browser tests, always runs.

CI's `scope` job runs this file against the pull request's diff and passes the answer on: ZIMI_SKIP_GROUPS (read by
tests/conftest.py, which deselects the group's test files), the browser shard count, and whether the local gate (the 3D
movement tests, run on a machine with a GPU) is required for the pull request.
"""

import fnmatch
import subprocess
import sys

#: group -> (the test files in it, the paths that make a pull request run it)
GROUPS = {
    "almanac": (
        ("test_almanac_*", "test_moon_*", "test_orrery_*"),
        (
            "zimi/static/almanac*", "zimi/static/earth/*", "zimi/static/zone-places.js", "zimi/builtin/almanac/*",
            "zimi/builtin/zimi_almanac_*", "zimi/almanac*.py", "zimi/satellites.py", "zimi/satcatalog.py",
            "zimi/placedata.py", "zimi/snapcache.py", "tests/test_almanac_*", "tests/test_moon_*", "tests/test_orrery_*",
            "tests/browser_env.py", "scripts/local_gate.py",
        ),
    ),
    "games": (
        ("test_games_*", "test_game_*"),
        (
            "zimi/builtin/games/*", "zimi/builtin/zimi_games_*", "zimi/gamelinks.py", "zimi/static/games*",
            "tests/test_games_*", "tests/test_game_*", "scripts/games_*",
        ),
    ),
}

#: A change to any of these can change any test: every group runs.
EVERYTHING = (
    "tests/conftest.py", "scripts/ci_scope.py", "tests/shard_weights.json", ".github/workflows/ci.yml",
    "zimi/builtin/pins.json", "pyproject.toml", "requirements*.txt",
    # code both groups run through: the client, the server, the stores, the shared styles, the translations
    "zimi/static/app.js", "zimi/static/app.css", "zimi/static/sw.js", "zimi/static/i18n/*", "zimi/static/tokens.css",
    "zimi/static/kit.css", "zimi/static/apps.*", "zimi/templates/*", "zimi/http.py", "zimi/server.py", "zimi/users.py",
    "zimi/changes.py", "zimi/ownzims.py", "zimi/almanacstage.py", "zimi/search.py",
)

#: A pull request into one of these is a release: it never narrows (the full run after the tag is too late).
RELEASE_BASES = ("main",)

#: Browser shards: the core browser tests in 4, with the Games' in 8, with the Almanac's in 32 (tests/shard_weights.json).
SHARDS = {"core": 4, "games": 8, "almanac": 32}


def matches(path, patterns):
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)


def groups_for(paths, base=None):
    """The groups a diff reaches. All of them for no diff (a push, a manual run) and for a pull request into a release base."""
    if paths is None or base in RELEASE_BASES or any(matches(p, EVERYTHING) for p in paths):
        return set(GROUPS)
    return {name for name, (_tests, touched) in GROUPS.items() if any(matches(p, touched) for p in paths)}


def skipped_test(filename, groups):
    """True when a test file belongs to a group this run leaves out."""
    return any(matches(filename, GROUPS[name][0]) for name in GROUPS if name not in groups)


def shard_count(groups):
    return SHARDS["almanac"] if "almanac" in groups else SHARDS["games"] if "games" in groups else SHARDS["core"]


def changed_paths(base):
    out = subprocess.run(["git", "diff", "--name-only", f"origin/{base}...HEAD"], capture_output=True, text=True, check=True)
    return out.stdout.split()


def outputs(groups):
    """The `scope` job's outputs, one `name=value` per line."""
    shards = shard_count(groups)
    return {
        "skip": " ".join(sorted(set(GROUPS) - groups)),
        "shards": str(shards),
        "matrix": "[" + ",".join(str(n) for n in range(1, shards + 1)) + "]",
        "gate": "true" if "almanac" in groups else "false",
    }


if __name__ == "__main__":
    # python scripts/ci_scope.py [BASE_BRANCH]: a pull request's diff against its base, or everything with no base
    base = sys.argv[1] if len(sys.argv) > 1 else ""
    for key, value in outputs(groups_for(changed_paths(base) if base else None, base)).items():
        print(f"{key}={value}")
