# PlateauBreaker

**Your Hevy coach that shows its work.**

Most lifters do not quit because training is hard. They quit because a lift
stops moving and nobody tells them why, or what to change. PlateauBreaker
reads your Hevy history, finds the lifts that are stuck, proves it with
numbers, and drafts your next session. You approve every change before
anything is written back to Hevy.

Built for **Hevy Labs, first edition** (Best AI & Agents / Best Insight).

![PlateauBreaker dashboard](screenshots/1-dashboard.png)

| Plateau evidence | Volume landmarks + draft plan |
| --- | --- |
| ![Plateau evidence](screenshots/2-plateau-evidence.png) | ![Volume and plan](screenshots/3-volume-and-plan.png) |

## What it does

- **Per-lift verdicts** — progressing, plateau, regressing, or honestly
  "insufficient data". Estimated 1RM (Epley, reps capped at 12 because the
  formula stops being trustworthy above that), trend in kg/week over your
  last 6 sessions, best vs latest, top set.
- **Evidence, not vibes** — every call ships with the sessions and numbers
  behind it. No black-box "AI says deload".
- **Prescriptions that change the stimulus** — a plateaued lift gets a
  variation swap or a rebuild block, not more junk sets at the same weight.
  Progressing lifts get double progression. Sliding lifts get a deload.
- **Volume landmarks** — hard sets per muscle per week against
  conservative MEV–MAV style ranges, so "just add volume" becomes a
  measured decision.
- **Approval-gated agent** — the agent drafts a routine and shows the exact
  `POST /v1/routines` payload. Nothing touches your account until you tap
  approve. That is the whole point: an agent with write access should ask.

- **Empty-history starter** — a brand-new Hevy account with no workouts
  gets a starter session built from real exercise-template IDs in the
  Hevy catalogue (5 lifts, 3x8, no guessed weights), still approval-gated.
  Proven end to end on 20 Dec 2026: Connect, analysis, and one approved
  routine written back to Hevy.

## Try it in 10 seconds (demo mode)

```bash
python3 app.py          # http://localhost:8787
```

No dependencies, no keys. Demo mode runs the full analysis on 12 weeks of
generated sample training in exact Hevy API shape, clearly labelled as
demo data in the UI. In the sample: Bench Press, Overhead Press and
Lateral Raise are plateaued, Deadlift is regressing, Squat is flying.

## Connect your Hevy account (live mode)

1. Create an OAuth app at <https://developers.hevy.com/apps> with scopes
   `read-workout`, `read-exercise`, `modify-routine` and redirect URI
   `https://your-host/oauth/callback`. Hevy Pro is **not** required for
   OAuth apps during Hevy Labs; your app works for up to 10 connected
   accounts immediately, then goes through integration review.
2. Run the server with your credentials in the environment (never in code):

```bash
HEVY_CLIENT_ID=... HEVY_CLIENT_SECRET=... \
HEVY_REDIRECT_URI=https://your-host/oauth/callback \
python3 app.py
```

3. Open the page, click **Connect Hevy**, approve on Hevy's consent screen.
   Tokens live in a private server-side session file (mode 600, 7-day expiry) — never logged, sold, or shared.
4. Review the analysis, inspect the routine payload, approve to write it.

Personal API key mode (Hevy Pro, your own data only) is also supported by
the client library via the `HEVY_API_KEY` environment variable.

## How the analysis works

| Signal | Method |
| --- | --- |
| Strength per session | Epley e1RM of the best working set, reps capped at 12 |
| Trend | Least-squares slope (kg/week) over the last 6 sessions |
| Plateau | \|slope\| < 0.5 kg/week with 4+ sessions spanning 21+ days |
| Regressing | Slope at or below −0.5 kg/week → deload prescription |
| Volume | Hard sets/muscle/week, last 4 weeks, vs landmark ranges |
| Honesty | Under 4 sessions or 21 days the verdict is "insufficient data" |

## Tests

```bash
python3 -m unittest discover -s tests -v   # 16 tests, offline
```

## Architecture

```text
Hevy OAuth/API ──> plateaubreaker/hevy_client.py ──> engine.analyse()
                                                        │
Demo data (same API shape) ─────────────────────────────┤
                                                        v
                              web/index.html  +  approval-gated routine payload
```

Stdlib-only Python server (`app.py`); `docs/index.html` is a static,
account-free demo build suitable for GitHub Pages. Live mode keeps tokens in a private server-side session file (mode 600).

## Privacy

Read scopes by default; the single write (creating a routine) happens only
after explicit in-app approval. User data is never sold, never used to
train models, and tokens are held in a private server-side session file (mode 600, 7-day expiry). Demo data is generated
locally with a fixed seed and labelled as such everywhere it appears.

## Roadmap

- Webhook-driven re-analysis the moment a workout is saved
  (`workout.created` app webhook, HMAC-verified)
- Variation library per lift for plateau swaps
- RPE-drift fatigue signal when RPE logging is consistent

## License

MIT
