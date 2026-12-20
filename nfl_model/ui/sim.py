"""Simulated final scores for one game, for the game page: alt spreads and totals, team totals and winning margins.
Plain data, no Streamlit.

No new model. Each draw is the board's own margin and total projection plus the misses those same projections made
on ONE past game (board.score_games keeps them paired), so a lopsided miss and a high-scoring miss arrive together as
they do in real games. A walk-forward check (2026-12-20) found this residual method gives better alt-line cover chances
than resampling the scores of past games with similar lines (key-number aware), for spreads and totals alike.

Centres are set so the simulation reproduces the board's own chance at the main spread and total (which already
carry the TRUST pull toward the book), so the game page never argues with the main lines; the past misses only supply
the shape of the outcomes around them. Exact final scores are not shown: this method has no key numbers (3, 7), so
single scores are not realistic, while bands and lines a few points apart are.
"""
from __future__ import annotations
import zlib
import numpy as np
from ..betting.odds import prob_to_american

N = 20000
LEAGUE_TOTAL = 44.0          # only when a game has no posted total


def _centre(res: np.ndarray, line: float, p_over: float) -> float:
    """The centre that puts chance `p_over` above `line` given these misses."""
    return float(line - np.quantile(res, 1 - min(max(p_over, 0.01), 0.99)))


def simulate(game: dict, n: int = N) -> dict:
    """`n` final scores. Seeded by game, so the page shows the same numbers on every reload."""
    pairs = np.asarray(game["sim"]["pair_res"], float)
    home_side = game["spread"][1]                                          # line: + = home favoured
    cm = _centre(pairs[:, 0], home_side["line"], home_side["p_win"])
    if game["total"]:
        over = game["total"][0]; ct = _centre(pairs[:, 1], over["line"], over["p_win"])
    else:
        mt = game["sim"].get("total"); ct = LEAGUE_TOTAL if mt is None or np.isnan(mt) else float(mt)
    rng = np.random.default_rng(zlib.crc32(str(game["game_id"]).encode()))
    r = pairs[rng.integers(0, len(pairs), n)]
    m, t = cm + r[:, 0], ct + r[:, 1]
    home = np.clip(np.round((t + m) / 2), 0, None).astype(int)
    away = np.clip(np.round((t - m) / 2), 0, None).astype(int)
    return dict(home=home, away=away, centre_margin=cm, centre_total=ct, n=n)


def fair(p: float) -> int:
    return int(prob_to_american(min(max(float(p), 0.005), 0.995)))


def _over(x: np.ndarray, line: float) -> dict:
    o, u = float((x > line).mean()), float((x < line).mean())
    p = o / (o + u) if o + u else 0.5
    return dict(p_over=p, p_under=1 - p, push=1 - o - u, fair_over=fair(p), fair_under=fair(1 - p))


def win_prob(s: dict) -> float:
    """Ties after regulation go to overtime; they are split evenly."""
    return float((s["home"] > s["away"]).mean() + 0.5 * (s["home"] == s["away"]).mean())


def projected(s: dict) -> dict:
    return dict(home=float(s["home"].mean()), away=float(s["away"].mean()), margin=s["centre_margin"],
                total=s["centre_total"])


def alt_spreads(s: dict, home_spread: float, offsets=(-6, -4, -3, -2, -1, 0, 1, 2, 3, 4, 6)) -> list[dict]:
    """Home spread as a sportsbook shows it (-3.5 = home gives 3.5). Home covers when margin + spread > 0."""
    margin = s["home"] - s["away"]
    out = []
    for k in offsets:
        h = home_spread + k
        o = _over(margin + h, 0.0)
        out.append(dict(home_line=h, main=k == 0, p_home=o["p_over"], p_away=o["p_under"], push=o["push"],
                        fair_home=o["fair_over"], fair_away=o["fair_under"]))
    return out


def alt_totals(s: dict, total: float, offsets=(-6, -4, -3, -2, -1, 0, 1, 2, 3, 4, 6)) -> list[dict]:
    pts = s["home"] + s["away"]
    return [dict(line=total + k, main=k == 0, **_over(pts, total + k)) for k in offsets]


def team_totals(s: dict) -> dict:
    """Per team: average points, a fair line (the half point closest to 50/50) and chances at nearby lines."""
    out = {}
    for side in ("home", "away"):
        x = s[side]
        mid = float(np.floor(np.median(x)))
        line = min((mid - 0.5, mid + 0.5), key=lambda l: abs((x > l).mean() - 0.5))   # the half point nearest a coin flip
        out[side] = dict(mean=float(x.mean()), line=line,
                         lines=[dict(line=line + k, main=k == 0, **_over(x, line + k)) for k in (-3, 0, 3)])
    return out


MARGIN_BANDS = ((1, 6), (7, 12), (13, 18), (19, 99))


def winning_margin(s: dict) -> list[dict]:
    """The 'winning margin' market: which team, by how much. A tie after regulation is listed on its own."""
    d = s["home"] - s["away"]
    rows = []
    for side, sign in (("away", -1), ("home", 1)):
        for lo, hi in MARGIN_BANDS:
            p = float(((sign * d >= lo) & (sign * d <= hi)).mean())
            rows.append(dict(side=side, label=f"{lo}-{hi}" if hi < 99 else f"{lo}+", p=p, fair=fair(p)))
    rows.append(dict(side="tie", label="Tied after regulation", p=float((d == 0).mean()), fair=fair(float((d == 0).mean()))))
    return rows



def margin_histogram(s: dict, lo: int = -35, hi: int = 35) -> list[tuple[int, float]]:
    """Share of simulations ending at each home margin; wider margins are left off rather than piled on the edge."""
    d = s["home"] - s["away"]
    return [(m, float((d == m).mean())) for m in range(lo, hi + 1)]


def game_page(game: dict, n: int = N) -> dict:
    """Everything the game page's simulation and alt-line sections show, in one call."""
    s = simulate(game, n)
    return dict(projected=projected(s), p_home=win_prob(s), n=n,
                alt_spreads=alt_spreads(s, -float(game["spread"][1]["line"])),
                alt_totals=alt_totals(s, float(game["total"][0]["line"])) if game["total"] else [],
                team_totals=team_totals(s), margins=winning_margin(s),
                histogram=margin_histogram(s))
