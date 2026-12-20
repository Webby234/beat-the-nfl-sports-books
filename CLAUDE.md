# NFL Betting Board

Python 3.11 + pandas / scikit-learn / Streamlit. Predicts NFL games and player props from free nflverse data and
compares them with sportsbook lines. Streamlit entry point: `model.py` (sportsbook layout: Games lobby -> game page
via `?game=<game_id>`; markup in `ui/render.py` + `ui/sportsbook.py`, game simulation in `ui/sim.py`).
CLI: `python -m nfl_model <command>`.

## Commands
- All tests: `python -m nfl_model test` (custom runner; pytest is NOT installed). One module: `python -m tests.test_ui`.
  `tests.test_no_leakage` takes ~30s; the others ~1s.
- Phone layout: after a `ui/` markup or CSS change, start the app with `NFL_BOARD_HOSTED=1` on port 8502 and run
  `python -m tests.ui_audit` (real Chrome, every page at six widths, ~1.5 min; `--shots DIR` saves screenshots).
- Reports: `python -m nfl_model backtest | bets | ablation | lines | props`, then `python -m nfl_model.ui.calibrate`.
- Data is cached in `data/` (git-ignored) and refreshed as games finish.

## Rules that matter most
- **No future information.** Every feature must be computable before kickoff: snapshot state, then update with the
  result (`features/team_features.py`, `features/qb.py`). Same-week games must not see each other. Tag every new
  feature in `features/availability.py` (`early` / `gameday` / `market`). `tests/test_no_leakage.py` must pass.
- **Walk-forward only.** Every reported number comes from models trained on earlier seasons (first test season
  2015, `config.FIRST_TEST`). Never tune a constant on the seasons it is then scored on.
- **Evidence standard for model changes:** paired log-loss (or MSE) difference vs the current model on the same
  games, with its standard error. Adopt only if |z| > 2; also report the gap to the sportsbook. Use `/experiment`.
- **Reports are generated, never hand-edited.** `reports/*.csv` come from the commands above; the README's
  "How accurate is it" table must match them (use `/refresh-reports`).
- **Trust** (`ui/board.py` `TRUST`) = how far the board believes the model over the book. Set from
  `python -m nfl_model.ui.calibrate`, which measures it walk-forward; a market keeps trust only if blending beat
  the book out of sample (currently Moneyline 0, Spread 0, Total 0.54, props 0 from the bet-log prices).

## Findings so far (2026-10)
- The game models trail the closing moneyline by ~0.015 log-loss; standard tweaks (EWMA reset, opponent
  adjustment, Elo tuning, recency weights, margin-based win prob, pass/rush matchup features) were all within noise.
- Play-by-play features (success rate, early-down EPA; garbage time = wp outside 10-90% or last 2 min of a half;
  EWMA half-life 6) tested 2026-10-11: no gain for moneyline or spread (all |z| < 2), worse for totals (z +2.2 to
  +3.0, also as summed both-team ratings). Not adopted.
- Early-week totals (5-8 days out) are where an edge shows: with *actual* gameday weather (an upper bound) bets
  >=1 pt off the line returned +9.4% (CI +1.6 to +17.1) with 0.56 pts CLV, vs +6.0% / 0.23 without weather. Real
  Open-Meteo forecasts (previous-runs API, only from 2024) on 2024-26: totals MSE -0.97 (z -1.56), no CLV gain.
  Not adopted; Open-Meteo keeps the archive, so re-run when 2026-27 add games.
- Tested 2026-12-20, none adopted: recent home-field advantage (league home margin, prior 2 seasons; win prob
  z -0.3/-0.2, margin MSE *worse* z +2.6); market power ratings fitted to earlier closing spreads (z 0.0/+0.2);
  stacking the book's ML with the no-market QB model (vs book +0.0026, z +1.7); key-number-aware score
  distribution (resampling past games with similar lines) for alt-line cover chances: worse than the ridge-residual
  method for spreads and totals at most offsets. So `ui/sim.py` uses paired ridge residuals.
- Training window (2026-12-20): last 3/5/8/12 seasons instead of 2006+ is *worse* or equal for every model
  (moneyline z +3.5/+2.4/+1.3/+0.2; totals MSE z +4.2/+3.6/+0.9/0.0); league recent-scoring feature for totals
  z +1.0. The models need the long history; keep TRAIN_START.
- Props on real prices (bet-log, 2026 wk 6-14): rebuilt as-of, the model prices DK lines ~50/50 (no pipeline bug),
  but where it disagrees the book wins: chosen sides claimed ~63%, won ~48%, ROI -10% on 1,244 bets; walk-forward
  prop trust 0 (gain -1.7 +/- 2.7 x1e-3). The log keeps only the model's preferred side per line, so never read
  over/under hit rates off it as unbiased. Unders hit ~53% at DK (about break-even at -115): watch, don't build.
- The market prices QB changes ~fully (lines_move_attribution: 99%), so backup-QB ratings are low value for betting.
- Bet tracking (`ui/tracker.py`) logs CLV and the inputs prop trust needs (`calibrate.prop_trust`, >=300 props).
  The hosted app writes nothing; `.github/workflows/log-picks.yml` runs `python -m nfl_model log` Wed + Sun and
  commits to the `bet-log` branch (props via a free `ODDS_API_KEY` secret); the hosted app reads its record there.

## Style
Dense code: short helpers, several statements per line are normal here. Match the surrounding code; don't
reformat files. Docstrings explain *why* (timing, leakage), not what.
