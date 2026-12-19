# Hevy Labs submission draft — PlateauBreaker
# Rizal: paste into the official Typeform yourself before
# 16 Jan 2027 23:59 PST = 17 Jan 2027 14:59 WIB. Do not include any
# API key, client secret or token anywhere in the form.

## Project name
PlateauBreaker

## Main award category
Best AI & Agents Project
(also automatically considered for Staff Favorite and Community Choice)

## One-line description
An agent coach for Hevy that finds your plateaued lifts, shows the numbers
behind every call, and drafts your next session — writing a routine back
to Hevy only after you approve it.

## What it does (long description)
Most lifters do not quit because training is hard. They quit because a
lift stops moving and nobody tells them why, or what to change.

PlateauBreaker connects to Hevy with OAuth (read-workout, read-exercise,
modify-routine), reads your workout history, and gives every lift a
verdict: progressing, plateau, regressing, or honestly "insufficient
data". Estimated 1RM uses Epley with reps capped at 12, the trend is a
least-squares slope in kg/week over your last 6 sessions, and every call
ships with its evidence — sessions, dates, best vs latest e1RM.

Prescriptions change the stimulus instead of adding junk volume: a stuck
lift gets a variation swap or a rebuild block, a progressing lift gets
double progression, a sliding lift gets a deload. A volume panel compares
hard sets per muscle per week against conservative landmark ranges.

The agent part is deliberately approval-gated: PlateauBreaker drafts the
next routine and shows the exact POST /v1/routines payload. Nothing is
written to your account until you tap approve. An agent with write access
should ask first — that is the design, not a limitation.

Demo mode needs no account: 12 weeks of generated sample training in exact
Hevy API shape, clearly labelled, where Bench Press, Overhead Press and
Lateral Raise are plateaued, Deadlift is regressing and Squat is flying.

## Live link / installation
<DEPLOY URL — fill after deploy>
Or run locally: python3 app.py  (stdlib only, no dependencies)
Demo mode works immediately with no keys.

## Repo
<PUBLIC REPO URL — fill after push>

## Testing instructions for judges
1. Open the live link. Demo mode loads instantly — no account needed.
2. Check the Bench Press card: plateau verdict, e1RM trend, evidence lines.
3. Scroll to volume landmarks and the draft routine. Click
   "Inspect payload" to see the exact routine JSON.
4. To test with your own account: click Connect Hevy, approve the OAuth
   consent (read-workout, read-exercise, modify-routine), and the same
   analysis runs on your history. Approve writes one routine named
   "PlateauBreaker - next session" to your account; delete it in Hevy
   any time.

## Screenshots (3, in repo /screenshots)
1. 1-dashboard.png — lift verdicts with e1RM sparklines
2. 2-plateau-evidence.png — Bench Press plateau evidence + prescription
3. 3-volume-and-plan.png — volume landmarks + approval-gated draft routine

## Integration / technical notes
- OAuth authorization-code flow per developers.hevy.com/authentication,
  state checked, tokens in server memory only, never logged or persisted.
- GET /v1/workouts paginated (pageSize 10) for history;
  POST /v1/routines only after explicit user approval.
- No user data sold, shared, or used to train models.
- AI-assisted development was used, as the rules allow.

## Remaining steps before submit (Rizal)
1. Create Hevy account (free) if you do not have one, then create the
   OAuth app at developers.hevy.com/apps: scopes read-workout,
   read-exercise, modify-routine; redirect URI = <deploy URL>/oauth/callback.
   Client secret goes into the server environment only — never chat,
   never the form, never the repo.
2. Deploy app.py to a public host (any small Python host) with
   HEVY_CLIENT_ID / HEVY_CLIENT_SECRET / HEVY_REDIRECT_URI set.
3. Push this folder to a public GitHub repo and fill the two URLs above.
4. Connect your own Hevy account once, log or import a few workouts,
   approve one routine to prove the write path end to end.
5. Apply for integration review in the Developer Portal if prompted,
   then submit this form before 17 Jan 2027 14:59 WIB.
6. If you win: ID, tax residence and bank details are your steps;
   prize is EUR by international bank transfer within 30 days.
