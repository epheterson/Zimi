"""The environment a browser test's pages run in, when the local gate draws one (scripts/local_gate.py).

Each variable is read once; with none set, install() changes nothing.

    ZIMI_AT_ISO=2026-03-01T04:12:00Z   every page's clock starts at that instant and runs on from it
    ZIMI_CPU_THROTTLE=4                every page's CPU slowed that many times (Chromium's devtools throttle)
    ZIMI_SPARSE_RAF_MS=600             animation frames come that far apart; the main thread stays free between them
    ZIMI_VIEWPORT=1366x768             the size of a page whose test does not choose one
    ZIMI_DPR=2                         the pixel ratio of a page whose test does not choose one

A test that sets its own viewport or pixel ratio keeps it: those tests measure a layout at that size.

A test marked `satellites` draws positions from the shipped orbital elements, which are only good for weeks around
the day they were fetched. Its pages get the drawn time of day on a date at most SATELLITE_CLOCK_DAYS from today
(tests/conftest.py sets `near_clock` for each test).
"""

import datetime
import os

#: Every variable this module applies, in the order scripts/local_gate.py prints them.
VARS = ("ZIMI_AT_ISO", "ZIMI_CPU_THROTTLE", "ZIMI_SPARSE_RAF_MS", "ZIMI_VIEWPORT", "ZIMI_DPR")
#: How far from today a satellite test's clock may be drawn.
SATELLITE_CLOCK_DAYS = 30
_ISO = "%Y-%m-%dT%H:%M:%SZ"

#: True while a `satellites` test runs (tests/conftest.py); the pages it opens get the near clock.
near_clock = False

# A function, not `class extends Date`: `Date()` without `new` returns a string, and a class constructor throws on
# that call. Reflect.construct keeps a subclass of Date working, and the prototype is Date's own, so `instanceof` and
# every method behave as before. `now` is not enumerable, as the native one is: Playwright's own clock (a test's
# pg.clock.set_fixed_time) copies the enumerable statics of the Date it replaces, and an enumerable `now` would carry
# the drawn clock into the test's fixed one, so Date.now() and new Date() would disagree.
# Once Playwright's clock is in the page (globalThis.__pwClock) the shim reads the real time: that clock takes this Date
# as its native one and replays the test runner's own wall time against it, so a shifted one leaves its timers and
# animation frames waiting months. The test's clock is the page's clock then.
CLOCK_JS = """(() => { const R = Date, shift = new R(%r).getTime() - R.now();
  const now = () => R.now() + (globalThis.__pwClock ? 0 : shift);
  function D(...a) {
    if (!new.target) return new R(now()).toString();
    return Reflect.construct(R, a.length ? a : [now()], new.target);
  }
  D.prototype = R.prototype; Object.setPrototypeOf(D, R);
  Object.defineProperty(D, "now", { value: now, writable: true, configurable: true });
  window.Date = D; })();"""

# Callbacks wait in a map under their own ids, so cancelAnimationFrame takes back exactly the one it names, even
# inside the batch that is running. A callback that throws is reported and the rest of the batch still runs, as
# the browser's own frames do.
SPARSE_RAF_JS = """(() => { const raf = window.requestAnimationFrame.bind(window);
  let due = 0, next = 0, armed = false, q = new Map(), run = null;
  window.requestAnimationFrame = function (cb) { const id = ++next; q.set(id, cb);
    if (!armed) { armed = true; setTimeout(() => raf((t) => { armed = false; due = performance.now() + %d;
      run = q; q = new Map();
      run.forEach((f) => { try { f(t); } catch (e) { setTimeout(() => { throw e; }); } }); run = null; }),
      Math.max(0, due - performance.now())); }
    return id; };
  window.cancelAnimationFrame = function (id) { q.delete(id); if (run) run.delete(id); }; })();"""


def settings(env=os.environ):
    """{variable: value} for the variables set (and not empty)."""
    return {name: env[name] for name in VARS if env.get(name)}


def near(at_iso, now=None, days=SATELLITE_CLOCK_DAYS):
    """The drawn instant moved to within `days` of `now`: its time of day kept, its distance in days capped."""
    at = datetime.datetime.strptime(at_iso, _ISO).replace(tzinfo=datetime.timezone.utc)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    off = (at.date() - now.date()).days
    capped = max(-days, min(days, off))
    return (at - datetime.timedelta(days=off - capped)).strftime(_ISO)


def scripts(s, near_today=False):
    out = []
    if "ZIMI_AT_ISO" in s:
        out.append(CLOCK_JS % (near(s["ZIMI_AT_ISO"]) if near_today else s["ZIMI_AT_ISO"]))
    if int(s.get("ZIMI_SPARSE_RAF_MS", 0)) > 0:
        out.append(SPARSE_RAF_JS % int(s["ZIMI_SPARSE_RAF_MS"]))
    return out


def _defaults(s, kwargs):
    """A context's arguments with the drawn viewport and pixel ratio where the test chose none."""
    if "ZIMI_VIEWPORT" in s and "viewport" not in kwargs and "no_viewport" not in kwargs:
        w, h = (int(n) for n in s["ZIMI_VIEWPORT"].lower().split("x"))
        kwargs["viewport"] = {"width": w, "height": h}
    if "ZIMI_DPR" in s and "device_scale_factor" not in kwargs:
        kwargs["device_scale_factor"] = float(s["ZIMI_DPR"])
    return kwargs


def install(env=os.environ):
    """Wrap Playwright's sync Browser and BrowserContext so new pages get the drawn environment. Once only."""
    s = settings(env)
    if not s:
        return
    try:
        from playwright.sync_api import Browser, BrowserContext
    except Exception:
        return
    if getattr(Browser.new_context, "_zimi_env", False):
        return
    rate = float(s.get("ZIMI_CPU_THROTTLE", 0))

    def throttle(page):
        if rate > 1:
            page.context.new_cdp_session(page).send("Emulation.setCPUThrottlingRate", {"rate": rate})
        return page

    new_context, context_page = Browser.new_context, BrowserContext.new_page

    def prepared(context):
        for js in scripts(s, near_clock):
            context.add_init_script(js)
        return context

    def ctx(self, *a, **k):
        return prepared(new_context(self, *a, **_defaults(s, k)))

    def page_of_browser(self, *a, **k):
        # Browser.new_page makes its own context without passing through new_context: a context made here, the page
        # in it, and the context closed with the page, as Playwright's own does.
        context = ctx(self, *a, **k)
        page = context.new_page()
        page.on("close", lambda *_: context.close())
        return page

    def page_of_context(self, *a, **k):
        return throttle(context_page(self, *a, **k))

    ctx._zimi_env = True
    Browser.new_context, Browser.new_page, BrowserContext.new_page = ctx, page_of_browser, page_of_context
