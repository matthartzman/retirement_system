Status: implemented

# Financial Insight: phone icon and passkey (fingerprint) sign-in

## Intent

Tap an icon on an Android phone, touch the fingerprint sensor, and be in the remote Financial Insight app
(the Tailscale Funnel link, listener 5058), with no username, password or authenticator code to type.

## Goals

- A home screen icon that opens the app full screen.
- Sign-in with a passkey: the server verifies a signature from the phone. The fingerprint never leaves the phone.
- Passkeys can be listed and removed, by the person and by the owner in the Admin app.

## Non-goals

- The multi-user gateway (8443) and the owner's local listener (5057) do not change.
- No offline use and no service worker: no financial data is cached on the phone.
- No Android native app.

## Anti-goals (failure even if it works)

- Any way to reach data that is weaker than today's password plus code.
- A passkey that keeps working after the owner has cut that person off.

## Constraint to know before approving

Android lets the screen-lock PIN or pattern stand in for the fingerprint, and a website cannot turn that off.
Android passkeys also sync through the Google account. The sign-in is therefore as strong as the phone's screen
lock and that Google account.

## Approaches

| | Approach | Trade-off |
|---|---|---|
| A (chosen) | Passkey replaces password and code | One touch to sign in; the most new code on an internet-facing sign-in |
| B | Password, then passkey instead of the code | Same code, one more step every time |
| C | Icon only; Android fills the password after a fingerprint | No new sign-in code, but the server never knows, and the code is still typed |

Chosen by the owner: A.

## Behaviour

### Setting up a phone

1. Sign in with password and code as today.
2. The app shows "Set up fingerprint sign-in". It asks for the current password again, then Android asks for the
   fingerprint.
3. The passkey is saved with a label (for example "Android phone") and the date.

Only a fully signed-in person with the Financial Insights grant can do this (not one still owing a new password
or two-factor setup). Guests stay view-only for the owner's data; this writes only to their own account, as
change-password does.

### Signing in

- The sign-in page has "Sign in with fingerprint". On a browser that has set one up (a local flag, no secret) the
  prompt opens by itself; cancelling leaves the normal form.
- No username is asked: the passkey identifies the person.
- Password sign-in stays, unchanged, as the fallback.
- Session rules are unchanged: 10 minutes idle, 12 hours at most. After either, one touch signs in again.

### Cutting a passkey off

| Event | Passkeys |
|---|---|
| Admin resets the password or resets two-factor | All removed |
| Person deleted | Removed with the account |
| Person disabled, expired, or grant removed | Kept but refused |
| Admin "End sessions" | Kept; they can sign in again |
| Person changes their own password | Kept |
| The person removes one from their own list | That passkey removed; their other sessions ended, this one stays |
| Admin app "Remove" on one passkey | That one removed, and the person's sessions ended |
| Admin app "Remove all passkeys" | All removed, and the person's sessions ended |

The Admin app People page lists each of a person's passkeys with its name, date added, last used and the address it
was last used from. The name is typed at set-up (for example "Matt's Pixel"), because a website cannot read a
phone's name.

A passkey is not always one device: an Android passkey synced through a Google account works on every device signed
in to that account, and removing it cuts them all off. Removing a passkey also does not stop password sign-in from
that device. For a lost phone, remove its passkey **and** reset the password.

### The icon

A web app manifest and PNG icons (192, 512 and maskable), made from the existing planner artwork. On the phone:
open the link in Chrome, menu, **Add to Home screen**, **Install**. The manifest and icons are readable without
sign-in and contain nothing personal.

## Security rules

- User verification is required, and the server checks the flag in every response.
- Challenges are random, single use, expire after 2 minutes, and the pending table is size-capped. Sign-in
  challenges are also rate limited per source address.
- The server stores the site name (RP ID, taken from the `Host` of the signed-in set-up request) with each passkey
  and accepts only the origin `https://<that name>`. Renaming the PC or tailnet means setting passkeys up again.
- Every refusal gives the same generic message. Details go to the Activity log only.
- A failed passkey attempt does not count toward the password lockout, and a locked password does not block a
  passkey: a passkey cannot be guessed, and a stranger must not be able to lock the owner out.
- A user with `must_change` set cannot use a passkey until the password is changed.
- The signature counter is checked only when both stored and received values are above zero (synced passkeys
  report zero).
- Activity log events: passkey added, passkey removed, signed in (passkey), passkey sign-in failed.
- If the passkey library is missing, the buttons are hidden and password sign-in works as today.

## The parts

| Part | Change |
|---|---|
| `src/identity/store.py` | New `passkeys` table (credential id, user id with cascade, public key, sign count, RP ID, label, created, last used); removal wired into password reset and two-factor reset |
| New `financial_trends_reporter/passkeys.py` | Challenges and verification |
| `financial_trends_reporter/access_routes.py` | Routes for register, sign-in, list and remove; each classified in `PUBLIC_REMOTE`, `GUEST_WRITABLE_POST`, `TAB_FREE_ROUTES` and `PASS_THROUGH_FOR_PERCENT` as it applies |
| `financial_trends_reporter/frontend/` | Sign-in button, set-up and list screen, manifest, icons |
| `admin_app/` | Per-person list of passkeys with "Remove" and "Remove all passkeys" |
| Requirements | `webauthn` (py_webauthn) in `requirements-gateway.txt`, imported lazily so the desktop build does not bundle it; lock files regenerated |
| Docs | `OPERATIONS_RUNBOOK.md` section 2 and the phone test checklist; `SECURITY_MODEL.md` |

### Calls made here, open to change

- Use the maintained `webauthn` library rather than hand-written verification on `cryptography`. It adds a few
  packages, and is the safer choice on an internet-facing sign-in.
- The Admin reset actions remove passkeys (table above).
- The icon reuses the planner artwork.

## Testing

- Unit and route tests with a software authenticator (a test key pair that builds real responses): success, wrong
  origin, wrong RP ID, missing user verification, replayed or expired challenge, removed passkey, disabled person,
  revoked grant, `must_change`.
- The existing route-classification and percent-leak contract tests cover the new routes.
- A browser check with Chrome's virtual authenticator.
- Owner, on the real phone: install, set up, sign in after 10 idle minutes, remove the passkey and confirm refusal.

## Phases and estimated usage

Relative to one 5-hour Pro session. Compare with `/usage` as the work runs.

| Phase | Model, effort | Usage | What drives it |
|---|---|---|---|
| 1. Store and verification, with tests | Sonnet, high | Moderate | `store.py` (about 700 lines), test loops |
| 2. Routes and gate classification | Sonnet, high | Moderate | `access_routes.py`, contract tests |
| 3. Pages, manifest, icons | Sonnet, medium | Light to moderate | Small pages; browser checks |
| 4. Admin app, requirements, docs | Sonnet, medium | Light | Lock file regeneration |
| 5. Security review of the diff | Opus, high | Moderate | One diff-only pass |

The costly risks are repeated full test runs (run only the trends, identity and admin tests until the end) and
reading `index.html` or the runbook whole (search, then read the section).
