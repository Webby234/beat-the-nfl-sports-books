"""Layout check of the running app in a real browser, at phone, tablet and desktop widths:

    NFL_BOARD_HOSTED=1 streamlit run model.py --server.port 8502      (hosted mode: the check leaves lines/ alone)
    python -m tests.ui_audit [--url http://localhost:8502] [--widths 320,360,390,768,1024,1280] [--shots DIR]

Opens every tab, every Accuracy view and a game page, and reports what a person would call broken:
  page      the page itself scrolls sideways
  offpage   text past the edge of the screen that no scroller can reach
  cut       text hidden by a box that does not scroll (a table cut off at its panel's edge)
  ellipsis  text shortened to "..."
  overlap   two pieces of text drawn on top of each other
  broken    one word split over two lines
  tiny      text too small to read (chart labels shrink with the chart)
Not part of `python -m nfl_model test`: it needs a running server and an installed Chrome or Edge. It talks to the
browser over its debugging protocol with tornado (a Streamlit dependency), so there is nothing extra to install.
"""
from __future__ import annotations
import argparse, asyncio, base64, json, os, shutil, subprocess, sys, tempfile, urllib.request
from pathlib import Path

BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "chromium", "microsoft-edge"]
TABS = ["Games", "Best Bets", "Player Props", "Touchdowns", "Parlays", "Teasers", "Accuracy"]
VIEWS = ["Best Bets", "Game lines", "Player Props", "Touchdowns", "Parlays", "Teasers"]      # the Accuracy select box
GAME_TABS = ["Game lines", "Player props", "Touchdowns", "Simulation"]

# Every visible piece of text, with the box it can actually be seen in. Text beyond a box that scrolls is fine.
AUDIT = r"""(() => {
  const W = document.documentElement.clientWidth, out = [], seen = new Set(), items = [];
  const add = (kind, text, where) => { const k = kind + '|' + text + '|' + where; if (!seen.has(k)) { seen.add(k); out.push({kind, text, where}); } };
  const name = e => { for (; e; e = e.parentElement) { const c = [...(e.classList || [])].find(c => /^(nb|sb)-|^st[A-Z]/.test(c)); if (c) return c; } return '?'; };
  const main = document.querySelector('[data-testid="stMain"]') || document.documentElement;
  for (const e of [main, document.documentElement]) if (e.scrollWidth > e.clientWidth + 1) add('page', `${e.scrollWidth}px wide on a ${e.clientWidth}px screen`, name(e));
  const walk = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const n = walk.currentNode, t = n.textContent.trim(), p = n.parentElement;
    if (!t || p.closest('style,script,title') || !p.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    const rows = [...r.getClientRects()].filter(q => q.width > 1);
    if (new Set(rows.map(q => Math.round(q.top))).size > 1) for (const m of n.textContent.matchAll(/\w+/g)) {
      const c = document.createRange(); c.setStart(n, m.index); c.setEnd(n, m.index + m[0].length);
      if (new Set([...c.getClientRects()].filter(q => q.width > 1).map(q => Math.round(q.top))).size > 1) add('broken', m[0], name(p));
    }
    if (rows.length && rows[0].height < 10) add('tiny', t.slice(0, 50), name(p));
    for (const q of rows) {
      if (q.width < 2 || q.height < 2) continue;
      let L = q.left, R = q.right, T = q.top, B = q.bottom, scrolls = false, cut = null;
      for (let a = p; a && a !== main; a = a.parentElement) {
        const s = getComputedStyle(a), b = a.getBoundingClientRect();
        if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
        const over = L < b.left - 1.5 || R > b.right + 1.5;
        if (over && !scrolls) { if (/auto|scroll/.test(s.overflowX)) scrolls = true; else if (!cut) cut = [a, s.textOverflow === 'ellipsis' ? 'ellipsis' : 'cut']; }
        L = Math.max(L, b.left); R = Math.min(R, b.right); T = Math.max(T, b.top); B = Math.min(B, b.bottom);
      }
      if (cut) add(cut[1], t.slice(0, 50), name(cut[0]));
      else if (!scrolls && (q.right > W + 1 || q.left < -1)) add('offpage', t.slice(0, 50), name(p));
      if (R - L > 2 && B - T > 2) items.push({n, p, t, L, R, T, B});
    }
  }
  items.sort((a, b) => a.T - b.T);
  for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length && items[j].T < items[i].B; j++) {
    const a = items[i], b = items[j]; if (a.n === b.n) continue;
    const w = Math.min(a.R, b.R) - Math.max(a.L, b.L), h = Math.min(a.B, b.B) - Math.max(a.T, b.T);
    if (w > 3 && h > 0.35 * Math.min(a.B - a.T, b.B - b.T)) add('overlap', a.t.slice(0, 30) + ' / ' + b.t.slice(0, 30), name(a.p) + ' / ' + name(b.p));
  }
  return out;
})()"""

# Streamlit is idle when its root says so and nothing is marked stale; two frames later the layout has settled.
IDLE = """(() => { const a = document.querySelector('[data-testid="stApp"]');
  return !!a && a.getAttribute('data-test-script-state') !== 'running' && !document.querySelector('[data-testid="stStatusWidget"]')
    && !document.querySelector('.nb-load') && !!document.querySelector('[role="tab"]') && document.fonts.status === 'loaded'; })()"""
CLICK_TAB = """(label => { const t = [...document.querySelectorAll('[role="tab"]')].find(e => e.textContent.trim() === label && e.checkVisibility());
  if (!t) return false; t.click(); return true; })(%s)"""


class Page:
    """One browser tab over the debugging protocol."""
    def __init__(self, ws): self.ws, self.n = ws, 0

    async def call(self, method: str, **params):
        self.n += 1; me = self.n
        await self.ws.write_message(json.dumps(dict(id=me, method=method, params=params)))
        while True:
            m = await self.ws.read_message()
            if m is None: raise RuntimeError("the browser closed the connection")
            m = json.loads(m)
            if m.get("id") == me:
                if "error" in m: raise RuntimeError(f"{method}: {m['error']}")
                return m["result"]

    async def js(self, code: str):
        r = await self.call("Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r: raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", "script error"))
        return r["result"].get("value")

    async def until(self, code: str, timeout: float = 30, what: str = "the page"):
        for _ in range(int(timeout / 0.1)):
            if await self.js(code): return
            await asyncio.sleep(0.1)
        raise TimeoutError(f"waited {timeout:.0f}s for {what}")

    async def settle(self, timeout: float = 60):
        await self.until(IDLE, timeout, "the app to finish running")
        await self.js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 60))))")

    async def goto(self, url: str, timeout: float = 600):
        await self.call("Page.navigate", url=url); await self.settle(timeout)

    async def tab(self, label: str):
        if not await self.js(CLICK_TAB % json.dumps(label)): raise RuntimeError(f"no visible tab called {label!r}")
        await self.settle()

    async def click(self, selector: str, i: int = 0):
        """A real mouse click (Streamlit's select box ignores scripted ones)."""
        x, y = await self.js(f"""(() => {{ const e = document.querySelectorAll({json.dumps(selector)})[{i}]; e.scrollIntoView({{block: 'center'}});
          const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }})()""")
        for typ in ("mousePressed", "mouseReleased"):
            await self.call("Input.dispatchMouseEvent", type=typ, x=x, y=y, button="left", clickCount=1)

    async def choose(self, i: int):
        """Pick option `i` of the Accuracy select box. A click that lands during a rerun is lost, so try again."""
        for attempt in range(5):
            # it is a toggle: click only while closed, or a slow list gets shut again
            if not await self.js("!!document.querySelector('[data-testid=\"stSelectbox\"] [aria-expanded=\"true\"]')"):
                await self.click('[data-testid="stSelectbox"] [data-baseweb="select"]')
            try: await self.until("document.querySelectorAll('[role=\"option\"]').length > 0", 4, "the list of views"); break
            except TimeoutError:
                if attempt == 4: raise
        body = """[...document.querySelectorAll('.nb-h2, .nb-table')].filter(e => e.checkVisibility()).map(e => e.textContent).join()"""
        was = await self.js(body); same = await self.js(f"document.querySelectorAll('[role=\"option\"]')[{i}].getAttribute('aria-selected') === 'true'")
        await self.click('[role="option"]', i)
        if not same: await self.until(f"{body} !== {json.dumps(was)}", 20, "the chosen view")     # the box changes before the page does
        await self.settle()

    async def shot(self, path: Path):
        h = await self.js("Math.ceil(document.querySelector('[data-testid=\"stMain\"]').scrollHeight)")
        w = await self.js("document.documentElement.clientWidth")
        await self.call("Emulation.setDeviceMetricsOverride", width=w, height=min(h, 6000), deviceScaleFactor=1, mobile=w < 768)
        await asyncio.sleep(0.15)
        png = await self.call("Page.captureScreenshot", format="png")
        path.write_bytes(base64.b64decode(png["data"]))
        await self.size(w)

    async def size(self, w: int):
        await self.call("Emulation.setDeviceMetricsOverride", width=w, height=844, deviceScaleFactor=1, mobile=w < 768)


async def check(url: str, widths: list[int], shots: Path | None, game: str | None) -> dict:
    """{(width, page): problems}"""
    from tornado.websocket import websocket_connect
    exe = next((b for b in BROWSERS if os.path.exists(b) or shutil.which(b)), None)
    if not exe: raise SystemExit("No Chrome or Edge found.")
    found, profile = {}, tempfile.mkdtemp(prefix="ui_audit_")
    proc = subprocess.Popen([exe, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}", "--no-first-run",
                             "--hide-scrollbars", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        port = Path(profile) / "DevToolsActivePort"
        for _ in range(200):
            if port.exists() and port.read_text().strip(): break
            await asyncio.sleep(0.1)
        targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port.read_text().split()[0]}/json"))
        ws = await websocket_connect(next(t for t in targets if t["type"] == "page")["webSocketDebuggerUrl"], max_message_size=2 ** 28)
        pg = Page(ws)
        await pg.call("Page.enable")

        async def look(w: int, name: str):
            found[(w, name)] = await pg.js(AUDIT)
            if shots: await pg.shot(shots / f"{w}_{name.replace(' ', '-').replace('/', '_')}.png")

        for w in widths:
            await pg.size(w); await pg.goto(url)
            for t in TABS:
                await pg.tab(t)
                if t == "Player Props":
                    for sub in ("Passing", "Rushing", "Receiving"): await pg.tab(sub); await look(w, f"{t}/{sub}")
                elif t == "Accuracy":
                    for i in range(len(VIEWS)):
                        await pg.choose(i); await look(w, f"{t}/{VIEWS[i]}")
                else:
                    await look(w, t)
            gid = game or await pg.js("""[...document.querySelectorAll('[class*="st-key-gm_"]')].map(e => [...e.classList].find(c => c.startsWith('st-key-gm_')).slice(10))[0]""")
            await pg.goto(f"{url}/?game={gid}")
            for t in GAME_TABS:
                await pg.tab(t)
                await pg.js("document.querySelectorAll('details:not([open]) > summary').forEach(e => e.checkVisibility() && e.click())")
                await pg.settle(); await look(w, f"Game/{t}")
        ws.close()
    finally:
        proc.terminate(); proc.wait(10); shutil.rmtree(profile, ignore_errors=True)
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8502"); ap.add_argument("--widths", default="320,360,390,768,1024,1280")
    ap.add_argument("--shots", type=Path); ap.add_argument("--game"); ap.add_argument("--max", type=int, default=6)
    a = ap.parse_args()
    if a.shots: a.shots.mkdir(parents=True, exist_ok=True)
    async def every_width():                          # one browser per width, side by side
        return await asyncio.gather(*(check(a.url.rstrip("/"), [int(x)], a.shots, a.game) for x in a.widths.split(",")))
    found = {k: v for part in asyncio.run(every_width()) for k, v in part.items()}
    bad = 0
    for (w, name), probs in found.items():
        bad += len(probs)
        print(f"{'ok  ' if not probs else 'FAIL'} {w:5d}px  {name}" + (f"  ({len(probs)})" if probs else ""))
        for p in probs[:a.max]: print(f"          {p['kind']:8s} {p['text']!r}  in {p['where']}")
    print(f"\n{len(found)} pages checked, {bad} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
