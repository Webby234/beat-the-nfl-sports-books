"""The betting board.  Run:  streamlit run model.py

Laid out like a sportsbook, for someone placing bets, not studying the model:
  Games          every game with spread, total and moneyline; tap one for its own page (?game=<game_id>):
                 main lines with book vs model, alt lines, team totals, winning margin, player props,
                 touchdowns and a simulation of the final margin
  Best Bets      the ten best prices of the week, any market
  Player Props   passing, rushing and receiving projections for the whole week
  Touchdowns     anytime-touchdown chances and passing touchdowns
  Parlays        two and three-leg parlays from value legs in different games
  Teasers        underdog teaser legs that have paid historically
  Accuracy       how each of those pages did in past weeks

All numbers come from nfl_model.ui.board (and ui.sim for the game page); markup from ui.render and ui.sportsbook.
Backtests and diagnostics live in the command line (python -m nfl_model ...), not here.
"""
from __future__ import annotations

import threading
import time

import pandas as pd
import streamlit as st

from nfl_model.config import HOSTED, REPORT_DIR, ROOT
from nfl_model.ui import board as B, lines_store, render as R, sim as S, sportsbook as SB, tracker

st.set_page_config(page_title=f"{R.BRAND} | NFL picks", page_icon=str(ROOT / "assets" / "logo_mark.png"), layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(SB.style_tag(), unsafe_allow_html=True)
st.markdown(R.brand_bar(), unsafe_allow_html=True)

SHOW = 25      # players listed before "show all"
# On a shared host, typed-in lines live in the visitor's own session; on your computer they are saved to lines/.
STORE = st.session_state if HOSTED else None
KEPT = " Your lines stay in this browser tab only and are cleared when you close it." if HOSTED else ""


def html(s: str) -> None:
    st.markdown(s, unsafe_allow_html=True)


REFRESH_SECONDS = 3600     # rebuild the board at most once an hour
RETRY_SECONDS = 600        # after a failed rebuild, keep showing the last good board and try again in 10 minutes


@st.cache_resource
def _shared() -> dict:
    """One copy for every visitor: the current board, the Accuracy tables, and a lock so only one visitor builds."""
    return {"lock": threading.Lock(), "board": None, "hist": None, "at": 0.0}


def load_board_and_history():
    """The week's board and the Accuracy tables. Shows a centered progress screen while they are being built."""
    box = _shared()
    fresh = lambda: box["board"] is not None and time.time() - box["at"] < REFRESH_SECONDS
    if fresh():
        return box["board"], box["hist"]
    slot = st.empty()
    with slot.container():
        html(R.loading("Setting up this week's board",
                       "Downloading the latest games and running the numbers. This takes a minute or two."))
        mid = st.columns([1, 2, 1])[1]
        bar = mid.progress(0.0)
        step = mid.empty()

    def say(fraction: float, text: str) -> None:
        bar.progress(min(max(float(fraction), 0.0), 1.0))
        step.markdown(R.loading_step(text), unsafe_allow_html=True)

    say(0.0, "Getting started")
    with box["lock"]:
        if not fresh():                    # another visitor may have finished the build while we waited
            try:
                board = B.build_board(progress=lambda f, t: say(0.65 * f, t))
                hist = None
                if board["games"]:
                    try:
                        from nfl_model.ui import history
                        hist = history.load_or_build(lambda f, t: say(0.65 + 0.35 * f, t))
                    except Exception:
                        hist = None            # the Accuracy tab says so; the rest of the app still works
                box.update(board=board, hist=hist, at=time.time())
            except Exception:
                if box["board"] is None:
                    slot.empty()
                    raise
                box["at"] = time.time() - REFRESH_SECONDS + RETRY_SECONDS
    slot.empty()
    return box["board"], box["hist"]


@st.cache_data(ttl=3600, show_spinner=False)
def get_record() -> str:
    """How the Home list has done so far (empty until logged picks have been played)."""
    from nfl_model.data import load_games, load_skill_games
    picks = tracker.load()
    return tracker.record_line(tracker.grade(picks, load_games(), load_skill_games())) if len(picks) else ""


def find(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """Search box plus a show-all switch; returns the rows to list."""
    c1, c2 = st.columns([3, 1])
    q = c1.text_input("Find a player or team", key=f"q_{key}", placeholder="Find a player or team",
                      label_visibility="collapsed").strip().lower()
    if q:
        hit = df.player_display_name.str.lower().str.contains(q, regex=False) | \
              df.team.map(lambda t: q in B.nick(t).lower() or q == str(t).lower())
        return df[hit]
    show_all = c2.checkbox(f"Show all {len(df)}", key=f"all_{key}") if len(df) > SHOW else True
    return df if show_all else df.head(SHOW)


def line_editor(stat: str, df: pd.DataFrame, saved: pd.DataFrame, yes_only: bool = False, where: str = "all") -> None:
    """Type in sportsbook lines for one market. Saved lines are priced and can reach the Best Bets list.
    `df` may be one game's players (`where` = that game): other players' saved lines are kept when saving."""
    mine = saved[saved.stat == stat].drop_duplicates("player").set_index("player") if len(saved) else pd.DataFrame()
    look = lambda col: df.player_display_name.map(mine[col]) if len(mine) else pd.Series([None] * len(df), index=df.index)
    table = pd.DataFrame({"Player": df.player_display_name, "Team": df.team.map(B.nick)})
    if yes_only:
        table["Odds"] = look("over_odds")
    else:
        table["Line"], table["Over odds"], table["Under odds"] = look("line"), look("over_odds"), look("under_odds")
    with st.expander("Add your sportsbook's lines"):
        st.caption("Type the odds your sportsbook offers for a touchdown (for example -130 or +145), then save." + KEPT
                   if yes_only else
                   "Type your sportsbook's line next to a player, then save. Leave the odds blank to use -110." + KEPT)
        num = {c: st.column_config.NumberColumn(c, step=0.5 if c == "Line" else 1) for c in table.columns[2:]}
        edited = st.data_editor(table.reset_index(drop=True), hide_index=True, disabled=["Player", "Team"],
                                column_config=num, use_container_width=True, key=f"ed_{where}_{stat}")
        if st.button("Save lines", key=f"save_{where}_{stat}"):
            rows = pd.DataFrame({"player": edited["Player"],
                                 "line": None if yes_only else edited["Line"],
                                 "over_odds": edited["Odds"] if yes_only else edited["Over odds"],
                                 "under_odds": None if yes_only else edited["Under odds"]})
            others = saved[(saved.stat == stat) & ~saved.player.isin(df.player_display_name)] if len(saved) else None
            if others is not None and len(others):
                rows = pd.concat([others[["player", "line", "over_odds", "under_odds"]], rows], ignore_index=True)
            n = lines_store.save(board["season"], board["week"], stat, rows, store=STORE)
            st.session_state["saved_msg"] = f"Saved {n} line{'s' if n != 1 else ''}."
            st.rerun()


def game_line_editor(board: dict, games: list[dict], only: str | None = None) -> None:
    """Type in the lines your own sportsbook offers. A better number than the listed one shows up as extra edge.
    `only`: show just that game (its page); the other games' current numbers are saved back unchanged."""
    names = {"away_ml": "Away moneyline", "home_ml": "Home moneyline", "home_spread": "Home spread",
             "away_spread_odds": "Away spread odds", "home_spread_odds": "Home spread odds", "total": "Total",
             "over_odds": "Over odds", "under_odds": "Under odds"}
    current = pd.DataFrame([{"Game": g["matchup"], **{names[k]: g.get("lines", g["listed"])[k] for k in names}} for g in games])
    listed = pd.DataFrame([{"game_id": g["game_id"], **g["listed"]} for g in games])
    shown = current[listed.game_id.values == only] if only else current
    with st.expander("Enter your sportsbook's lines"):
        st.caption("These start as the listed lines. Change any number to what your sportsbook offers, then save. "
                   "Home spread is the home team's number, for example -2.5. Half a point in your favor is worth a lot." + KEPT)
        cfg = {v: st.column_config.NumberColumn(v, step=0.5 if k in ("home_spread", "total") else 1) for k, v in names.items()}
        edited = st.data_editor(shown, hide_index=True, disabled=["Game"], column_config=cfg,
                                use_container_width=True, key=f"ed_games_{only or 'all'}")
        if only:
            edited = pd.concat([current[listed.game_id.values != only], edited]).loc[current.index]
        c1, c2 = st.columns([1, 5])
        if c1.button("Save lines", key=f"save_games_{only or 'all'}"):
            out = edited.rename(columns={v: k for k, v in names.items()}).assign(game_id=listed.game_id.values)
            n = lines_store.save_game_lines(board["season"], board["week"], out, listed, store=STORE)
            st.session_state["saved_msg"] = f"Using your lines for {n} game{'s' if n != 1 else ''}."
            st.rerun()
        if any(g.get("yours") for g in games) and c2.button("Go back to the listed lines", key=f"reset_games_{only or 'all'}"):
            lines_store.save_game_lines(board["season"], board["week"], listed, listed, store=STORE)
            st.session_state["saved_msg"] = "Back to the listed lines."
            st.rerun()


board, hist = load_board_and_history()
if not board["games"]:
    html(R.header(board, sub="No upcoming games have posted lines yet. Lines usually appear early in the week."))
    st.stop()

props = board["props"]
games = B.apply_book_lines(board["games"], lines_store.load_game_lines(board["season"], board["week"], store=STORE))
saved = lines_store.load(board["season"], board["week"], store=STORE)


@st.cache_data(ttl=3600, show_spinner=False)
def get_feed(season: int, week: int) -> pd.DataFrame:
    return lines_store.load_feed(season, week)


feed = get_feed(board["season"], board["week"])
prop_bets = B.price_prop_lines(props, lines_store.with_feed(saved, feed), games)
mine = set(zip(saved.stat, saved.player.str.lower().str.strip())) if len(saved) else set()
BOOKS = {(r.stat, str(r.player).lower().strip()): str(r.book).title() for r in feed.itertuples(index=False)
         if (r.stat, str(r.player).lower().strip()) not in mine}
of = lambda stat: [b for b in prop_bets if b.get("stat") == stat]
if "saved_msg" in st.session_state:
    st.toast(st.session_state.pop("saved_msg"))

PROP_TABS = (("qb_pass_yds", "Passing yards"), ("rush_yds", "Rushing yards"), ("rec_yds", "Receiving yards"),
             ("receptions", "Receptions"), ("pass_tds", "Passing touchdowns"))


def open_game(game_id: str) -> None:
    st.query_params["game"] = game_id


def close_game() -> None:
    st.query_params.clear()


def game_page(g: dict) -> None:
    """One game, every market. The URL (?game=<id>) can be bookmarked or shared."""
    st.button("‹  All games", on_click=close_game, key="back")
    page = S.game_page(g)
    html(SB.banner(g))
    lines_t, props_t, td_t, sim_t = st.tabs(["Game lines", "Player props", "Touchdowns", "Simulation"])
    with lines_t:
        html(SB.h("Main lines", "Green marks a price that pays more than the board's chance requires. "
                                "The percentage under each price is the board's chance that bet wins."))
        html(SB.main_lines(g))
        html(SB.h("Book vs model", "Every side of every market: what the price needs, what the sportsbook's own odds "
                                   "say, what the model says, and the blend the board uses."))
        html(SB.model_vs_book(g))
        game_line_editor(board, games, only=g["game_id"])
        html(SB.h("Alternate lines", "Fair prices from the simulation, centred on the board's chances at the main "
                                     "lines. A sportsbook paying more than the fair price is a price worth a look."))
        html(SB.alt_lines(g, page))
        html(SB.h("Team totals", "Points for each team. No free source has team-total prices, so compare these fair "
                                 "prices with your sportsbook's."))
        html(SB.team_totals(g, page))
        html(SB.h("Winning margin", "Which team wins, and by how much."))
        html(SB.winning_margin(g, page))
    with props_t:
        frames = {stat: SB.game_players(props.get(stat), g) for stat, _ in PROP_TABS}
        any_book = any(b.get("game_id") == g["game_id"] for b in prop_bets)
        html(SB.note("Buttons show the sportsbook's line and price when there is one (typed in below, or fetched by the "
                     "scheduled job). On 2026's real prop prices the model's disagreements with the book lost, so the "
                     "chance shown is the book's own; the projection is the model's. Without a line, yardage props show "
                     "the model's fair line and counting props are priced at the nearest line." if any_book else
                     "No sportsbook prop lines for this game yet: yardage props show the model's fair line and counting "
                     "props are priced at fair odds. Type your sportsbook's lines below to see the edge."))
        for stat, title in PROP_TABS:
            df = frames[stat]
            if df is None or not len(df):
                continue
            html(SB.h(title))
            html(SB.prop_list(stat, df, of(stat), BOOKS))
            line_editor(stat, df, saved, where=g["game_id"])
        html(SB.note("Player lists come from who has played recently. Check injury reports and inactives before you bet."))
    with td_t:
        td = SB.game_players(props.get("anytime_td"), g)
        html(SB.h("Anytime touchdown", "Each player's chance to score a rushing or receiving touchdown, and the fair price."))
        html(SB.td_list(td, of("anytime_td"), BOOKS))
        if td is not None and len(td):
            line_editor("anytime_td", td, saved, yes_only=True, where=g["game_id"])
    with sim_t:
        pr = page["projected"]
        html(SB.h(f"{page['n']:,} simulated finishes",
                  f"Final margins drawn from the model's misses on past games, centred on the board's chances at the "
                  f"main lines ({g['home_name'] if pr['margin'] >= 0 else g['away_name']} by {abs(pr['margin']):.1f}, "
                  f"{pr['total']:.1f} total points)."))
        html(SB.histogram(g, page))
        html(SB.h("Winning margin"))
        html(SB.winning_margin(g, page))
        html(SB.note("Single exact scores are not shown: the simulation spreads results smoothly and does not reproduce "
                     "the NFL's favourite margins of 3 and 7, so its chance of one exact score is not reliable. Bands and "
                     "lines a few points apart are."))


chosen = {g["game_id"]: g for g in games}.get(st.query_params.get("game"))
if chosen:
    game_page(chosen)
    html(R.footer())
    st.stop()

games_tab, home, props_tab, td_tab, parlay_tab, tease_tab, acc_tab = st.tabs(
    ["Games", "Best Bets", "Player Props", "Touchdowns", "Parlays", "Teasers", "Accuracy"])


def season_record() -> str:
    """The Home list's record this season from the Accuracy tables, e.g. '34-28 (55%)'; '-' when not available."""
    try:
        t = hist["Home"]
        return str(t[t[""] == "This season"]["Top 10 record"].iloc[0])
    except Exception:
        return "-"


with home:
    top = B.top_bets(B.game_bets(games) + prop_bets)
    clear = [b for b in top if b["ev"] > 0]
    html(R.hero(f"NFL · {board['season']} season", f"Week {board['week']}", "picks",
                "The model's best-priced bets this week across every market, from a model that is only ever "
                "tested on seasons it had never seen.",
                [(str(len(games)), "games on the board"),
                 (f"{len(clear)} of {len(top)}", "top bets clear break-even"),
                 (f"{100 * top[0]['edge']:+.1f}" if top else "-", "biggest edge, in win-chance points"),
                 (season_record(), "Best Bets record this season")],
                stamp=f"Lines and projections updated {board.get('built', '')}"))
    html(R.section("Top three", "The best-priced bets of the week. These have held up best on past seasons."))
    html(R.featured(top[:3], games))
    if len(top) > 3:
        html(R.section("The next seven", "Smaller edges than the three above."))
        html(R.top_list(top[3:], games, start=4))
    try:                                   # keep a record of what was recommended; never let it break the page
        if not HOSTED:                 # a shared host has no private disk to keep a log on
            tracker.log(board, top, prop_bets)
        record = get_record()
    except Exception:
        record = ""
    if record:
        html(R.note(f"<b>Track record.</b> {record}"))
    html(R.note("<b>How to read it.</b> The orange line is how often a bet has to win to break even at that price. "
                "The dot is how often the model expects it to win. Blue past the line is edge; grey means it falls short."))
    html(R.note("Player props are priced at the sportsbook's own chance (on 2026's real prices the model's prop "
                "disagreements lost), so they only make this list when your sportsbook's price beats the market."))
    html(R.note("Moneyline underdogs are left off this list. You can still see them on each game's page."))
    html(R.section("Explore the board", "Every tab along the top, in a sentence."))
    html(R.explore([("Games", "Every game like a sportsbook. Tap one for all its markets, props and a simulation."),
                    ("Player Props", "Passing, rushing and receiving projections with a likely range for each player."),
                    ("Touchdowns", "Each player's chance to score, and the fair price for it."),
                    ("Parlays", "Two and three-leg parlays built only from bets that clear break-even."),
                    ("Teasers", "The one teaser pattern that has paid on past seasons."),
                    ("Accuracy", "How every page would have done on past weeks it had not seen.")]))

with games_tab:
    html(SB.lobby_header(board, games, sum(b["ev"] > 0 for b in B.game_bets(games))))
    n_props = lambda g: sum(len(f) for f in (SB.game_players(props.get(k), g) for k, _ in PROP_TABS + (("anytime_td", ""),))
                            if f is not None)
    day = None
    for g in games:
        d = pd.Timestamp(g["gameday"])
        if d != day:
            day = d
            html(SB.day_label(f"{d:%A}, {d:%B} {d.day}"))
        with st.container(key=f"gm_{g['game_id']}"):
            html(SB.game_row(g, n_props(g)))
            st.button("Open game", key=f"open_{g['game_id']}", on_click=open_game, args=(g["game_id"],))
    html(R.note("Green prices pay more than the board's chance requires. Moneylines and spreads lean on the sportsbook "
                "because the model has not beaten closing lines there; open a game to see the model's own numbers."))
    game_line_editor(board, games)

with props_tab:
    passing, rushing, receiving = st.tabs(["Passing", "Rushing", "Receiving"])
    YARDS_LEAD = ("Projection is the average outcome. The bar shows the likely range, and the fair line is the number "
                  "the model sees as a coin flip: lean over if your sportsbook's line is lower, under if it is higher.")
    for tab, stat, title in ((passing, "qb_pass_yds", "Passing yards"), (rushing, "rush_yds", "Rushing yards"),
                             (receiving, "rec_yds", "Receiving yards")):
        with tab:
            df = props.get(stat)
            html(R.section(title, YARDS_LEAD))
            if df is None or not len(df):
                html(R.yards_table(None, []))
            else:
                html(R.yards_table(find(df, stat), of(stat)))
                line_editor(stat, df, saved)
            if stat == "rec_yds" and props.get("receptions") is not None:
                rc = props["receptions"]
                html(R.section("Receptions", "Projected catches and the chance of going over the nearest line."))
                html(R.count_table(find(rc, "receptions"), of("receptions"), "catches"))
                line_editor("receptions", rc, saved)
    html(R.note("Player lists come from who has played recently. Check injury reports and inactives before you bet."))

with td_tab:
    td = props.get("anytime_td")
    html(R.section("Anytime touchdown",
                   "Chance each player scores a rushing or receiving touchdown. Fair price is the break-even odds: "
                   "a sportsbook paying more than that is a price the model likes."))
    if td is None or not len(td):
        html(R.td_table(None, []))
    else:
        html(R.td_table(find(td, "anytime_td"), of("anytime_td")))
        line_editor("anytime_td", td, saved, yes_only=True)
    ptd = props.get("pass_tds")
    if ptd is not None and len(ptd):
        html(R.section("Passing touchdowns", "Projected touchdown passes for each starting quarterback."))
        html(R.count_table(ptd, of("pass_tds"), "touchdown passes"))
    html(R.note("Player lists come from who has played recently. Check injury reports and inactives before you bet."))

@st.cache_data(ttl=3600, show_spinner=False)
def parlay_record() -> pd.DataFrame | None:
    """Long-run record from reports/parlays_backtest.csv (python -m nfl_model parlays)."""
    try:
        return pd.read_csv(REPORT_DIR / "parlays_backtest.csv")
    except Exception:
        return None


with parlay_tab:
    html(R.section("Parlays",
                   "Two and three-leg parlays built only from bets the model prices above break-even, one leg per game. "
                   "Each set below shares no legs, so you could bet all of them."))
    html(R.parlay_facts(parlay_record()))
    all_bets = B.game_bets(games) + prop_bets
    for n in (2, 3):
        html(R.section(f"{n}-leg parlays", "Pays is the parlay price. Needed is how often it must hit to break even."))
        html(R.parlay_list(B.best_parlays(all_bets, n), games, n))
    html(R.note("<b>Read this first.</b> A parlay multiplies each leg's edge, and also each leg's house cut. On past "
                "seasons these parlays did no better than betting the same legs one at a time, and they swing far more: "
                "long losing runs are normal. Treat them as a smaller-stake, higher-variance way to play the same picks."))
    html(R.note("<b>Why one leg per game.</b> Bets in the same game move together (a team's spread and its game's over, "
                "a quarterback's yards and his team's total). The model cannot measure how much, so it never pairs them."))
    html(R.note("Win chances assume the legs win or lose independently, which is close to true for different games."))

with tease_tab:
    t = board["teasers"]
    html(R.section("Teaser legs worth a look",
                   "A teaser moves the spread six points your way, and both teams must cover. Short underdogs in "
                   "lower-scoring games are the one kind of leg that has paid: six points takes them past both 3 and 7, "
                   "the two most common winning margins."))
    html(R.teaser_facts(t))
    legs = B.teaser_legs(games)
    html(R.teaser_list(legs))
    if len(legs) == 1:
        html(R.note("Only one game qualifies this week, and a teaser needs two legs. Pairing it with a leg that "
                    "does not qualify gives up the advantage."))
    html(R.note(f"<b>Check the price first.</b> Take a two-team, six-point teaser only at -120 or better. If the real "
                f"win rate is at the low end of its range ({100 * t['low']:.0f}%), -120 only breaks even and -130 loses. "
                "Many sportsbooks now charge -130 or more, or change the rules for ties, so read the terms."))
    html(R.note("This page does not use the model. It is a pricing pattern in the sportsbook's own lines, "
                "measured on closing spreads."))

with acc_tab:
    html(R.section("How the model has done",
                   "Past weeks, rebuilt the way this app would have shown them. The model only learned from earlier "
                   "seasons, so it had not seen any of the results it is graded on."))
    label = {"Home": "Best Bets", "Moneyline & Spread": "Game lines"}
    view = st.selectbox("Show accuracy for", ["Home", "Moneyline & Spread", "Player Props", "Touchdowns", "Parlays",
                                              "Teasers"], key="acc_view", format_func=lambda v: label.get(v, v))
    if not hist:
        html(R.note("Past weeks could not be loaded this time. The other tabs are unaffected."))
    if hist and view == "Home":
        html(R.section("Best Bets list", "The best-priced game bets each week, 1 unit on each, at the sportsbook's closing price."))
        html(R.simple_table(hist["Home"]))
        html(R.note("Past Home lists cover moneylines, spreads and totals only. Player props need a sportsbook line to "
                    "be ranked, and there is no free record of past prop lines."))
        if get_record():
            html(R.note(f"<b>Picks logged by this app.</b> {get_record()}"))
    elif hist and view == "Moneyline & Spread":
        html(R.section("Model's pick in every game", "Wins and losses for the blue-box pick in each market. Pushes are left out."))
        html(R.simple_table(hist["Moneyline & Spread"]))
        html(R.note("A spread or total bet at the usual -110 has to win about 52.4% of the time to break even."))
    elif hist and view == "Player Props":
        for title in ("Passing yards", "Rushing yards", "Receiving yards"):
            html(R.section(title, "Average miss is how far the projection was from the real number, in yards."))
            html(R.simple_table(hist[title]))
        html(R.section("Receptions", "Over/under call is against the nearest line to the player's recent average."))
        html(R.simple_table(hist["Receptions"]))
        html(R.note("Props are graded on what players actually did, not against sportsbook prices."))
    elif hist and view == "Parlays":
        html(R.section("Parlays", "The Parlays page's picks each past week (up to three of each size), at closing "
                                  "prices, 1 unit on each. Expected is how many the model thought would hit."))
        html(R.simple_table(hist.get("Parlays")))
        html(R.note("Most parlay legs are totals: they are the only game bets the model prices above break-even."))
    elif hist and view == "Teasers":
        html(R.section("Qualifying teaser legs", "Underdogs of +1.5 to +2.5 in games with a total of 49 or less, moved up six points."))
        html(R.simple_table(hist["Teasers"]))
        html(R.note("Returns assume two qualifying legs per teaser that win or lose independently."))
    elif hist:
        html(R.section("Anytime touchdown", "Expected scorers is the sum of the model's chances. If it is close to the "
                                            "actual count, the chances are about right."))
        html(R.simple_table(hist["Touchdowns"]))
        html(R.section("Passing touchdowns", "Average miss is in touchdown passes per quarterback."))
        html(R.simple_table(hist["Passing touchdowns"]))
    if hist:
        html(R.note("A single week is mostly luck. The season and last-season rows are the ones to read."))

html(R.footer())
