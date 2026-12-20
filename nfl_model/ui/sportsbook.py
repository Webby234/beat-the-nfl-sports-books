"""HTML for the sportsbook-style pages: the game lobby and one game's page. Pure strings, no Streamlit (like render.py,
whose helpers and look it shares).

Odds buttons never mark a side as "the pick" just because it is the likelier winner: that is only the book's
favourite again (the board believes the book on moneylines and spreads, see board.TRUST). A side is highlighted only
when its price pays more than the board's chance requires (ev > 0).
"""
from __future__ import annotations
from html import escape
import pandas as pd
from ..features.team_features import TEAM_CODE_FIX
from .board import TRUST, nick
from .render import CSS, _one_line, fmt_odds, logo, pct

BOOK_CSS = """
.sb *{box-sizing:border-box}
.sb{font-family:var(--body);color:var(--ink);line-height:1.35}
.sb-top{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin:4px 0 14px}
.sb-top h1{font-family:var(--display);font-weight:700;font-size:2.6rem;line-height:1;margin:0;color:var(--ink)}
.sb-top h1 span{color:var(--cyan)}
.sb-top p{color:var(--muted);margin:6px 0 0;font-size:.95rem;max-width:70ch}
.sb-chips{display:flex;gap:8px;flex-wrap:wrap}
.sb-chips span{background:var(--card);border:1px solid var(--rule);border-radius:999px;padding:5px 12px;font-size:.85rem;color:var(--muted)}
.sb-chips b{color:var(--ink);font-weight:600}
.sb-day{font-family:var(--display);font-weight:600;font-size:1.05rem;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:18px 0 8px}
.sb-game{background:var(--card);border:1px solid var(--rule);border-radius:14px;padding:10px 14px 10px;transition:border-color .15s,background .15s}
.sb-grid{display:grid;grid-template-columns:minmax(0,1fr) repeat(3,104px);gap:8px;align-items:center}
.sb-head{font-size:.74rem;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;margin-bottom:6px}
.sb-head span{text-align:center;white-space:nowrap}
.sb-head .t{text-align:left;color:var(--ink);text-transform:none;letter-spacing:0;font-size:.85rem;font-weight:500}
.sb-grid + .sb-grid{margin-top:6px}
.sb-team{display:flex;align-items:center;gap:10px;min-width:0}
.sb-team img{width:30px;height:30px;object-fit:contain;flex:none}
.sb-team b{font-family:var(--display);font-weight:600;font-size:1.35rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sb-team small{color:var(--muted);font-size:.8rem;white-space:nowrap}
.sb-odd{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:52px;padding:5px 4px;border-radius:9px;background:var(--odd);border:1px solid var(--rule)}
.sb-odd .l{font-weight:600;font-size:.95rem;color:var(--ink);white-space:nowrap}
.sb-odd .p{font-family:var(--display);font-weight:600;font-size:1.12rem;color:var(--cyan);line-height:1.1}
.sb-odd .m{font-size:.7rem;color:var(--muted);margin-top:1px}
.sb-odd.value{border-color:var(--green);box-shadow:inset 0 0 0 1px var(--green)}
.sb-odd.value .p{color:var(--green)}
.sb-odd.value::after{content:"VALUE";position:absolute;top:-7px;right:6px;font-size:.58rem;font-weight:700;letter-spacing:.06em;background:var(--green);color:#06130A;border-radius:3px;padding:0 4px}
.sb-odd.none{opacity:.45}
.sb-foot{display:flex;justify-content:space-between;gap:12px;align-items:center;margin-top:8px;padding-top:8px;border-top:1px solid var(--rule);font-size:.84rem;color:var(--muted)}
.sb-foot b{color:var(--ink);font-weight:600}
.sb-more{color:var(--cyan);font-weight:600;white-space:nowrap}
[class*="st-key-gm_"]{position:relative}
[class*="st-key-gm_"]:hover .sb-game{border-color:var(--brand);background:var(--card-hi)}
[class*="st-key-gm_"] .stElementContainer:has(.stButton){position:absolute;inset:0;z-index:4;margin:0;width:100% !important;height:100% !important}
[class*="st-key-gm_"] .stButton,[class*="st-key-gm_"] .stButton button{width:100% !important;height:100% !important;opacity:0;cursor:pointer}
.sb-banner{position:relative;overflow:hidden;border-radius:18px;padding:22px 24px 18px;margin:6px 0 18px;background:linear-gradient(118deg,#0A1A44 0%,#0F2F80 55%,#1653C9 100%);border:1px solid rgba(255,255,255,.08)}
.sb-banner::after{content:"";position:absolute;right:-90px;top:-70px;width:420px;height:300px;transform:skewX(-24deg);pointer-events:none;background:repeating-linear-gradient(-14deg,transparent 0 16px,rgba(25,180,240,.18) 16px 18px,transparent 18px 30px,rgba(255,122,26,.14) 30px 31px)}
.sb-bgrid{position:relative;z-index:1;display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;gap:12px}
.sb-bteam{display:flex;align-items:center;gap:14px;min-width:0}
.sb-bteam.home{flex-direction:row-reverse;text-align:right}
.sb-bteam img{width:64px;height:64px;object-fit:contain;flex:none;filter:drop-shadow(0 2px 6px rgba(0,0,0,.35))}
.sb-bteam b{display:block;font-family:var(--display);font-weight:700;font-size:2rem;line-height:1;color:#fff}
.sb-bteam span{font-size:.78rem;color:#A9C2F0;text-transform:uppercase;letter-spacing:.1em}
.sb-bteam strong{font-family:var(--display);font-weight:700;font-size:2.6rem;color:#fff;margin:0 4px}
.sb-bmid{text-align:center;color:#C9D8F5;font-size:.85rem}
.sb-bmid .at{display:block;font-family:var(--display);font-size:1.6rem;color:#fff;font-weight:600}
.sb-wp{position:relative;z-index:1;margin-top:16px}
.sb-wp .bar{display:flex;height:10px;border-radius:999px;overflow:hidden;background:rgba(255,255,255,.12)}
.sb-wp .bar i{display:block;height:100%}
.sb-wp .lbl{display:flex;justify-content:space-between;font-size:.8rem;color:#C9D8F5;margin-top:6px}
.sb-wp .lbl b{color:#fff}
.sb-h{font-family:var(--display);font-weight:600;font-size:1.45rem;margin:22px 0 4px;color:var(--ink)}
.sb-lead{color:var(--muted);margin:0 0 12px;font-size:.92rem;max-width:78ch}
.sb-panel{background:var(--card);border:1px solid var(--rule);border-radius:14px;padding:12px 14px}
.sb-two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.sb-t{font-size:.92rem}
.sb .sb-t{width:100%;border-collapse:separate;border-spacing:0;border:0;margin:0}
.sb .sb-t th,.sb .sb-t td{border-left:0;border-right:0;border-bottom:0}
.sb .sb-t th{border-top:0}
.sb-t th{font-size:.74rem;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;text-align:right;padding:6px 8px;white-space:nowrap}
.sb-t th:first-child,.sb-t td:first-child{text-align:left;position:sticky;left:0;z-index:1;background:var(--card)}
.sb-t td{padding:8px;border-top:1px solid var(--rule);text-align:right;white-space:nowrap}
.sb-t tr.main td{background:linear-gradient(var(--brand-soft),var(--brand-soft)),var(--card);font-weight:600}
.sb-t .pos{color:var(--green);font-weight:600}
.sb-t .neg{color:var(--muted)}
.sb-t .big{font-family:var(--display);font-weight:600;font-size:1.15rem}
.sb-prop{display:grid;grid-template-columns:minmax(0,1fr) 92px 112px 112px;gap:8px;align-items:center;padding:8px 0;border-top:1px solid var(--rule)}
.sb-prop:first-child{border-top:0}
.sb-prop.td{grid-template-columns:minmax(0,1fr) 92px 112px}
.sb-pl{display:flex;align-items:center;gap:10px;min-width:0}
.sb-pl img{width:26px;height:26px;object-fit:contain;flex:none}
.sb-pl>div,.sb-bteam>div{min-width:0}
.sb-pl b{display:block;font-weight:600;line-height:1.15}
.sb-pl span{color:var(--muted);font-size:.8rem}
.sb-proj{text-align:center}
.sb-proj b{display:block;font-family:var(--display);font-weight:700;font-size:1.3rem;line-height:1}
.sb-proj span{font-size:.72rem;color:var(--muted)}
.sb-fair{grid-column:span 2;text-align:center;font-size:.85rem;color:var(--muted);border:1px dashed var(--rule);border-radius:9px;padding:8px}
.sb-fair b{color:var(--ink)}
.sb-bands{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.sb-band{display:flex;justify-content:space-between;align-items:center;background:var(--odd);border:1px solid var(--rule);border-radius:9px;padding:8px 10px;font-size:.9rem}
.sb-band b{font-family:var(--display);font-weight:600;font-size:1.1rem}
.sb-band span{color:var(--muted);font-size:.8rem;margin-left:6px}
.sb-hist svg{width:100%;height:auto;display:block}
.sb-key{display:flex;gap:16px;flex-wrap:wrap;color:var(--muted);font-size:.84rem;margin:6px 0 2px}
.sb-key i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.sb .sb-note{color:var(--muted);font-size:.86rem;margin:10px 2px 0;max-width:80ch}
.sb-note b{color:var(--ink)}
.sb-empty{color:var(--muted);padding:14px 4px}
@media (max-width:1000px){.sb-two.alt{grid-template-columns:minmax(0,1fr)}}
@media (max-width:760px){
.sb-game{padding:10px 12px}
.sb-grid{grid-template-columns:minmax(0,1fr) repeat(3,58px);gap:4px}
.sb-head{font-size:.7rem;letter-spacing:0;text-transform:none}.sb-head .t{font-size:.8rem}
.sb-odd .l{font-size:.8rem}.sb-odd .p{font-size:.98rem}.sb-odd.value{padding-top:9px}
.sb-team{gap:6px}.sb-team b{font-size:1.05rem}.sb-team small{display:none}.sb-team img{width:24px;height:24px}
.sb-foot{flex-wrap:wrap;gap:2px 12px}
.sb-banner{padding:18px 14px 14px}
.sb-bteam,.sb-bteam.home{flex-direction:column;text-align:center;gap:6px}
.sb-bteam img{width:44px;height:44px}.sb-bteam b{font-size:1.25rem}.sb-bteam strong{font-size:2.2rem;line-height:1}
.sb-two,.sb-bands{grid-template-columns:minmax(0,1fr)}
.sb-t{font-size:.88rem}.sb-t th,.sb-t td{padding-left:6px;padding-right:6px}.sb-t th{letter-spacing:0}
.alt .sb-t th,.alt .sb-t td{padding-left:4px;padding-right:4px}.alt .sb-t th{font-size:.7rem}
.sb-prop{grid-template-columns:repeat(4,minmax(0,1fr));padding:12px 0}
.sb-prop .sb-pl{grid-column:span 3}.sb-prop .sb-odd{grid-column:span 2}.sb-prop .sb-fair{grid-column:1 / -1}
.sb-prop.td{grid-template-columns:minmax(0,1fr) 56px 92px;padding:8px 0}
.sb-prop.td .sb-pl,.sb-prop.td .sb-odd{grid-column:auto}
.sb-hist text{font-size:21px}
.sb-top h1{font-size:2rem}
}
@media (max-width:345px){
.sb-grid{grid-template-columns:minmax(0,1fr) repeat(3,54px);gap:3px}
.sb-team img{display:none}.sb-team b{font-size:1rem}.sb-head{font-size:.66rem}
.sb-wp .lbl{font-size:.7rem}
.sb-prop.td{grid-template-columns:repeat(2,minmax(0,1fr))}.sb-prop.td .sb-pl{grid-column:1 / -1}
}
"""


def style_tag() -> str:
    return f"<style>{CSS}{BOOK_CSS}</style>"


def _fix(code) -> str:
    return TEAM_CODE_FIX.get(code, code)


def _num(x: float) -> str:
    return "PK" if x == 0 else f"{x:+g}"


def odd(top: str, b: dict | None, sub: str | None = None) -> str:
    """One odds button: the line, the price, and the board's chance underneath. Green only when the price is value."""
    if not b:
        return '<div class="sb-odd none"><span class="l">-</span></div>'
    value = " value" if b["ev"] > 0 else ""
    sub = pct(b["p_win"]) if sub is None else sub
    top_html = f'<span class="l">{escape(top)}</span>' if top else ""
    return f'<div class="sb-odd{value}">{top_html}<span class="p">{fmt_odds(b["odds"])}</span><span class="m">{escape(sub)}</span></div>'


def _team_points(g: dict) -> tuple[float, float]:
    """The model's own projected score (away, home), from its margin and total."""
    m, t = g["model_margin"], g["model_total"]
    t = t if t == t else 44.0
    return (t - m) / 2, (t + m) / 2


def _lines(g: dict) -> dict:
    sp_a, sp_h = g["spread"]
    s = sp_h["line"]                                     # + = home favoured
    ov, un = g["total"] if g["total"] else (None, None)
    t = f"{ov['line']:g}" if ov else ""
    return dict(away=[odd(_num(s), sp_a), odd(f"O {t}", ov), odd("", g["moneyline"][0])],
                home=[odd(_num(-s), sp_h), odd(f"U {t}", un), odd("", g["moneyline"][1])])


def lobby_header(board: dict, games: list[dict], n_value: int) -> str:
    return _one_line(f'''<div class="sb"><div class="sb-top"><div><h1>NFL <span>Week {board["week"]}</span></h1>
<p>Tap any game for every market: game lines, alt lines, team totals, player props, touchdowns and a 20,000-game simulation.</p></div>
<div class="sb-chips"><span><b>{len(games)}</b> games</span><span><b>{n_value}</b> value prices</span>
<span>Updated <b>{escape(board.get("built", ""))}</b></span></div></div></div>''')


def day_label(text: str) -> str:
    return f'<div class="sb"><div class="sb-day">{escape(text)}</div></div>'


def game_row(g: dict, n_props: int = 0) -> str:
    """A lobby row: both teams with spread, total and moneyline buttons. The whole row opens the game page."""
    ln = _lines(g)
    pa, ph = _team_points(g)
    team = lambda code, name, pts: (f'<div class="sb-team">{logo(code, "")}<b>{escape(name)}</b>'
                                    f'<small>proj {pts:.1f}</small></div>')
    m = g["model_margin"]
    lean = "even" if abs(m) < 0.25 else f"{g['home_name'] if m > 0 else g['away_name']} by {abs(m):.1f}"
    tot = f", {g['model_total']:.1f} total" if g["total"] else ""
    props = f"{n_props} player props · " if n_props else ""
    yours = '<span class="nb-tag">Your lines</span>' if g.get("yours") else ""
    return _one_line(f'''<div class="sb"><div class="sb-game">
<div class="sb-grid sb-head"><span class="t">{yours}{escape(g["kickoff"])}</span><span>Spread</span><span>Total</span><span>Moneyline</span></div>
<div class="sb-grid">{team(g["away"], g["away_name"], pa)}{"".join(ln["away"])}</div>
<div class="sb-grid">{team(g["home"], g["home_name"], ph)}{"".join(ln["home"])}</div>
<div class="sb-foot"><span>Model: <b>{escape(lean)}</b>{tot}</span><span class="sb-more">{props}All markets &rsaquo;</span></div>
</div></div>''')


# ------------------------------------------------------------------ game page ----
def banner(g: dict) -> str:
    """Logos, the model's own projected score, and the board's moneyline chance for each team."""
    pa, ph = _team_points(g)
    p_home = g["moneyline"][1]["p_win"]
    side = lambda code, name, where, pts, cls: (f'<div class="sb-bteam{cls}">{logo(code, "")}<div><span>{where}</span>'
                                                 f'<b>{escape(name)}</b></div><strong>{pts:.0f}</strong></div>')
    return _one_line(f'''<div class="sb"><div class="sb-banner"><div class="sb-bgrid">
{side(g["away"], g["away_name"], "Away", pa, "")}
<div class="sb-bmid"><span class="at">@</span>{escape(g["kickoff"])}<br>model score</div>
{side(g["home"], g["home_name"], "Home", ph, " home")}</div>
<div class="sb-wp"><div class="bar"><i style="width:{100 * (1 - p_home):.1f}%;background:#8FB3FF"></i><i style="width:{100 * p_home:.1f}%;background:var(--cyan)"></i></div>
<div class="lbl"><span>{escape(g["away_name"])} <b>{pct(1 - p_home)}</b></span><span>win chance</span><span><b>{pct(p_home)}</b> {escape(g["home_name"])}</span></div></div>
</div></div>''')


def h(title: str, lead: str = "") -> str:
    return f'<div class="sb"><div class="sb-h">{escape(title)}</div>' + (f'<p class="sb-lead">{escape(lead)}</p>' if lead else "") + "</div>"


def main_lines(g: dict) -> str:
    ln = _lines(g)
    row = lambda code, name, cells: (f'<div class="sb-grid"><div class="sb-team">{logo(code, "")}<b>{escape(name)}</b></div>'
                                     f'{"".join(cells)}</div>')
    return _one_line(f'''<div class="sb"><div class="sb-game">
<div class="sb-grid sb-head"><span class="t"></span><span>Spread</span><span>Total</span><span>Moneyline</span></div>
{row(g["away"], g["away_name"], ln["away"])}{row(g["home"], g["home_name"], ln["home"])}</div></div>''')


def _edge_cell(b: dict) -> str:
    cls = "pos" if b["ev"] > 0 else "neg"
    return f'<td class="{cls}">{100 * b["edge"]:+.1f}</td>'


def model_vs_book(g: dict) -> str:
    """Every side with the book's own chance (vig removed), the raw model, and the blend the board uses. This is
    where 'why is it a coin flip' is answered: the blend sits on the book wherever the model has not beaten it."""
    rows = []
    for mk in ("moneyline", "spread", "total"):
        for b in g[mk]:
            rows.append(f'<tr><td>{escape(b["pick"])}</td><td>{fmt_odds(b["odds"])}</td><td>{pct(b["breakeven"], 1)}</td>'
                        f'<td>{pct(b["fair"], 1)}</td><td>{pct(b["p_raw"], 1)}</td><td class="big">{pct(b["p_win"], 1)}</td>'
                        f'{_edge_cell(b)}</tr>')
    head = ("<tr><th>Bet</th><th>Price</th><th>Need</th><th>Book</th><th>Model</th><th>Board</th><th>Edge</th></tr>")
    trust = ", ".join(f"{k.lower()} {round(100 * v)}%" for k, v in TRUST.items() if k != "prop")
    return _one_line(f'''<div class="sb"><div class="sb-panel"><div class="sb-scroll"><table class="sb-t"><thead>{head}</thead><tbody>{"".join(rows)}</tbody></table></div></div>
<p class="sb-note"><b>Book</b> is the sportsbook's chance with its cut removed. <b>Model</b> is DeepRoute's own number. <b>Board</b> blends them by how much of the model's disagreement has held up on seasons it never saw ({trust} model). Moneylines and spreads sit on the book because the model has not beaten closing lines there, which is why they look like coin flips.</p></div>''')


def alt_spread_table(g: dict, rows: list[dict]) -> str:
    body = "".join(
        f'<tr class="{"main" if r["main"] else ""}"><td>{_num(r["home_line"])}</td><td>{pct(r["p_home"])}</td>'
        f'<td class="big">{fmt_odds(r["fair_home"])}</td><td>{_num(-r["home_line"])}</td>'
        f'<td>{pct(r["p_away"])}</td><td class="big">{fmt_odds(r["fair_away"])}</td></tr>' for r in rows)
    return (f'<div class="sb-panel"><div class="sb-scroll"><table class="sb-t"><thead><tr><th>{escape(g["home_name"])}</th><th>Chance</th><th>Fair</th><th>{escape(g["away_name"])}</th>'
            f'<th>Chance</th><th>Fair</th></tr></thead><tbody>{body}</tbody></table></div></div>')


def alt_total_table(rows: list[dict]) -> str:
    if not rows:
        return '<div class="sb-panel"><div class="sb-empty">No total posted for this game yet.</div></div>'
    body = "".join(
        f'<tr class="{"main" if r["main"] else ""}"><td>{r["line"]:g}</td><td>{pct(r["p_over"])}</td><td class="big">{fmt_odds(r["fair_over"])}</td>'
        f'<td>{pct(r["p_under"])}</td><td class="big">{fmt_odds(r["fair_under"])}</td></tr>' for r in rows)
    return (f'<div class="sb-panel"><div class="sb-scroll"><table class="sb-t"><thead><tr><th>Total</th><th>Over</th><th>Fair</th><th>Under</th>'
            f'<th>Fair</th></tr></thead><tbody>{body}</tbody></table></div></div>')


def alt_lines(g: dict, page: dict) -> str:
    return _one_line(f'<div class="sb"><div class="sb-two alt">{alt_spread_table(g, page["alt_spreads"])}'
                     f'{alt_total_table(page["alt_totals"])}</div></div>')


def team_totals(g: dict, page: dict) -> str:
    cards = []
    for side in ("away", "home"):
        t = page["team_totals"][side]
        body = "".join(f'<tr class="{"main" if r["main"] else ""}"><td>{r["line"]:g}</td><td>{pct(r["p_over"])}</td>'
                       f'<td class="big">{fmt_odds(r["fair_over"])}</td><td class="big">{fmt_odds(r["fair_under"])}</td></tr>'
                       for r in t["lines"])
        name = g[f"{side}_name"]
        cards.append(f'<div class="sb-panel"><div class="sb-pl" style="margin-bottom:6px">{logo(g[side], "")}<div><b>{escape(name)}</b>'
                     f'<span>averages {t["mean"]:.1f} points in the simulation</span></div></div><div class="sb-scroll"><table class="sb-t"><thead><tr><th>Line</th>'
                     f'<th>Over</th><th>Over fair</th><th>Under fair</th></tr></thead><tbody>{body}</tbody></table></div></div>')
    return _one_line(f'<div class="sb"><div class="sb-two">{"".join(cards)}</div></div>')


def winning_margin(g: dict, page: dict) -> str:
    cols = []
    for side in ("away", "home"):
        cells = "".join(f'<div class="sb-band"><span style="margin:0">{escape(g[f"{side}_name"])} by {escape(r["label"])}</span>'
                        f'<div><b>{fmt_odds(r["fair"])}</b><span>{pct(r["p"])}</span></div></div>'
                        for r in page["margins"] if r["side"] == side)
        cols.append(f'<div style="display:grid;gap:8px">{cells}</div>')
    tie = page["margins"][-1]
    return _one_line(f'<div class="sb"><div class="sb-bands">{"".join(cols)}</div>'
                     f'<p class="sb-note">Tied after regulation: {pct(tie["p"], 1)} (goes to overtime). Fair is the break-even price; '
                     f'a sportsbook paying more than it is a price the simulation likes.</p></div>')


def histogram(g: dict, page: dict) -> str:
    """Bars of the final margin, away wins left, home wins right, with the spread marked."""
    hist = page["histogram"]
    W, H, pad = 640, 170, 22
    top = max(p for _, p in hist) or 1
    n = len(hist); bw = (W - 2 * pad) / n
    lo = hist[0][0]
    x = lambda m: pad + (m - lo) * bw
    bars = "".join(
        f'<rect x="{x(m) + 1:.1f}" y="{H - pad - (H - 2 * pad) * p / top:.1f}" width="{bw - 2:.1f}" '
        f'height="{(H - 2 * pad) * p / top:.1f}" rx="1.5" fill="{"var(--cyan)" if m > 0 else "#8FB3FF" if m < 0 else "var(--muted)"}">'
        f'<title>{"Tie" if m == 0 else (g["home_name"] if m > 0 else g["away_name"]) + f" by {abs(m)}"}: {100 * p:.1f}%</title></rect>'
        for m, p in hist)
    s = g["spread"][1]["line"]
    sx = x(s) + bw / 2
    ticks = "".join(f'<text x="{x(m) + bw / 2:.1f}" y="{H - 6}" text-anchor="middle" font-size="10" fill="var(--muted)">{abs(m)}</text>'
                    for m in range(lo, hist[-1][0] + 1, 7))
    svg = (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Simulated final margins">{bars}'
           f'<line x1="{sx:.1f}" x2="{sx:.1f}" y1="{pad - 6}" y2="{H - pad}" stroke="var(--accent)" stroke-width="2" stroke-dasharray="4 3"/>'
           f'<text x="{sx + 4:.1f}" y="{pad}" font-size="11" fill="var(--accent)">spread</text>{ticks}</svg>')
    key = (f'<div class="sb-key"><span><i style="background:#8FB3FF"></i>{escape(g["away_name"])} win by</span>'
           f'<span><i style="background:var(--cyan)"></i>{escape(g["home_name"])} win by</span>'
           f'<span><i style="background:var(--accent)"></i>the spread</span></div>')
    return _one_line(f'<div class="sb"><div class="sb-panel sb-hist">{svg}{key}</div></div>')


# ------------------------------------------------------------------ props on the game page ----
UNIT = {"qb_pass_yds": "pass yds", "rush_yds": "rush yds", "rec_yds": "rec yds", "receptions": "catches", "pass_tds": "pass TDs"}


def game_players(df: pd.DataFrame | None, g: dict) -> pd.DataFrame | None:
    """This game's players in one prop table."""
    if df is None or not len(df):
        return None
    teams = {_fix(g["home"]), _fix(g["away"])}
    out = df[df.team.map(_fix).isin(teams)]
    out.attrs = df.attrs
    return out


def _bet_index(bets: list[dict]) -> dict:
    idx = {}
    for b in bets:
        idx[(b.get("stat"), str(b.get("player", "")).lower().strip(), b["side"])] = b
    return idx


def _pl(r) -> str:
    pos = getattr(r, "position", "")
    pos = f"{pos} · " if isinstance(pos, str) and pos else ""
    return (f'<div class="sb-pl">{logo(r.team, "")}<div><b>{escape(str(r.player_display_name))}</b>'
            f'<span>{escape(pos)}{escape(nick(r.team))}</span></div></div>')


def prop_list(stat: str, df: pd.DataFrame | None, bets: list[dict], books: dict | None = None) -> str:
    """Players in one market. With a sportsbook line: over and under buttons at the book's price with the board's chance.
    Without one: yardage props show the model's fair line; counting props price the nearest line at fair odds."""
    if df is None or not len(df):
        return '<div class="sb"><div class="sb-panel"><div class="sb-empty">No players projected for this market.</div></div></div>'
    idx, books = _bet_index(bets), books or {}
    rows = []
    for r in df.itertuples(index=False):
        key = str(r.player_display_name).lower().strip()
        o, u = idx.get((stat, key, "over")), idx.get((stat, key, "under"))
        proj = f'<div class="sb-proj"><b>{r.pred:.1f}</b><span>projection</span></div>'
        if o and u:
            book = books.get((stat, key))
            sub = lambda b: f"{pct(b['p_win'])}" + (f" · {book}" if book else "")
            cells = odd(f"O {o['line']:g}", o, sub(o)) + odd(f"U {u['line']:g}", u, sub(u))
        elif hasattr(r, "p_over") and hasattr(r, "line") and r.line == r.line:
            fo = dict(odds=_fair_odds(r.p_over), p_win=r.p_over, ev=0.0)
            fu = dict(odds=_fair_odds(1 - r.p_over), p_win=1 - r.p_over, ev=0.0)
            cells = odd(f"O {r.line:g}", fo, f"{pct(r.p_over)} · fair") + odd(f"U {r.line:g}", fu, f"{pct(1 - r.p_over)} · fair")
        else:
            fair = round(r.q50 - 0.5) + 0.5
            cells = (f'<div class="sb-fair">Fair line <b>{fair:.1f}</b><br>likely {r.q25:.0f} to {r.q75:.0f} '
                     f'{escape(UNIT.get(stat, ""))}</div>')
        rows.append(f'<div class="sb-prop">{_pl(r)}{proj}{cells}</div>')
    return _one_line(f'<div class="sb"><div class="sb-panel">{"".join(rows)}</div></div>')


def _fair_odds(p: float) -> int:
    from .sim import fair
    return fair(p)


def td_list(df: pd.DataFrame | None, bets: list[dict], books: dict | None = None) -> str:
    if df is None or not len(df):
        return '<div class="sb"><div class="sb-panel"><div class="sb-empty">No touchdown chances for this game yet.</div></div></div>'
    idx, books = _bet_index(bets), books or {}
    rows = []
    for r in df.sort_values("p_td", ascending=False).itertuples(index=False):
        key = str(r.player_display_name).lower().strip()
        b = idx.get(("anytime_td", key, "yes"))
        btn = odd("Yes", b, f"{pct(b['p_win'])}" + (f" · {books.get(('anytime_td', key))}" if books.get(("anytime_td", key)) else "")) if b \
            else odd("Yes · fair", dict(odds=r.fair_odds, p_win=r.p_td, ev=0.0))
        rows.append(f'<div class="sb-prop td">{_pl(r)}<div class="sb-proj"><b>{pct(r.p_td)}</b><span>to score</span></div>{btn}</div>')
    return _one_line(f'<div class="sb"><div class="sb-panel">{"".join(rows)}</div></div>')


def note(html: str) -> str:
    return f'<div class="sb"><p class="sb-note">{html}</p></div>'
