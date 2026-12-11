Status: implemented

# Financial Insight passkey sign-in Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Android home screen icon opens the remote Financial Insight app, and a fingerprint signs the person in.

**Architecture:** WebAuthn passkeys on the remote listener (5058) only, verified with `py_webauthn`. Passkeys live in
the shared identity store; a sign-in creates the same session a password does. A web app manifest provides the icon.

**Tech Stack:** Python, `webauthn` 3.x, SQLite, plain HTML/JS, pytest.

**Spec:** `documentation/archive/superpowers/specs/2026-12-11-insights-passkey-signin-design.md`

## Global Constraints

- Local listener 5057 and the gateway (8443) do not change.
- No service worker; nothing financial is cached.
- `webauthn>=3.0.1,<4` goes in `requirements-gateway.txt`, never `requirements.txt`; import it lazily.
- User verification required at set-up and at sign-in. Challenges: random, single use, 120 seconds.
- Expected origin is exactly `https://<rp_id>`.
- Every sign-in refusal answers `401 {"success": false, "error": "Fingerprint sign-in did not work. Use your password."}`.
- Activity events, exact: `passkey added`, `passkey removed`, `signed in (passkey)`, `passkey sign-in failed`.
- Run pytest with `-v -rfE`, redirected to a log in the scratchpad. Edit files with Edit/Write, not scripts.

## Review Focus

1. `Host` arrives as `PC.Tail1234.ts.net:443`: set-up and sign-in still match (lower-cased, port stripped). Task 3.
2. The same phone is set up twice: a clear "already set up" answer, no duplicate row. Tasks 1 and 3.
3. The sign-in page sits open past 2 minutes: the button still works, because each tap asks for a new challenge. Task 3.
4. The person cancels the fingerprint prompt: the password form is simply there, with no error. Task 4.
5. A name that is blank, very long or contains `<`: stored as "Phone" or cut to 40, shown as text. Tasks 1 and 5.

## Usage estimates

Relative to one 5-hour Pro session; check `/usage` after each task. Whole plan: moderate to heavy (about half to
two thirds of a session natively; more with a subagent and reviewer per task).

| Task | Model, effort | Tokens (relative) | Drives context |
|---|---|---|---|
| 1 Store | Sonnet, medium | Light | `store.py`, read in parts |
| 2 Verification | Sonnet, high | Moderate | Library API, test authenticator, test loops |
| 3 Routes | Sonnet, high | Moderate | `access_routes.py` (420 lines), contract tests |
| 4 Pages and icons | Sonnet, medium | Moderate | Browser checks. `index.html` is 1,158 lines: Grep, then read ranges |
| 5 Admin app | Sonnet, medium | Light | `users.js`, `routes_users.py` |
| 6 Docs and review | Opus, high for the review | Moderate | Diff review; full fast gates |

Costliest risks: browser verification (use `read_page`, not screenshots) and repeated broad test runs (run only the
named files until Task 6).

---

### Task 1: Passkey storage

**Files:** Modify `src/identity/store.py`. Test: `tests/test_identity_passkeys_unit.py` (new).

**Produces** (methods on `IdentityStore`):
- `add_passkey(user_id: int, credential_id: bytes, public_key: bytes, sign_count: int, rp_id: str, label: str, now: float | None = None) -> int` (raises `ValueError("this phone is already set up")` on a duplicate credential id; `label` is stripped, cut to 40, "Phone" if blank)
- `find_passkey(credential_id: bytes) -> dict | None` (all columns)
- `list_passkeys(user_id: int) -> list[dict]` (only `id, label, created_at, last_used_at, last_source`)
- `passkey_ids(user_id: int) -> list[bytes]`
- `use_passkey(passkey_id: int, sign_count: int, source: str, now: float | None = None) -> None`
- `remove_passkey(user_id: int, passkey_id: int) -> bool` (False when it is not that person's)
- `remove_passkeys(user_id: int) -> int`

- [ ] **Step 1:** `git switch -c claude/passkey-signin`; commit the spec and this plan.
- [ ] **Step 2: Write the failing tests**, one per rule:
  - `test_add_list_find_use_remove`: the listed dict has exactly the five keys above; after `use_passkey` they show the new time and source.
  - `test_duplicate_credential_is_refused`
  - `test_label_is_trimmed_cut_and_defaulted`: `"  "` gives `"Phone"`; 100 characters give 40.
  - `test_another_persons_passkey_cannot_be_removed`
  - `test_admin_password_reset_removes_passkeys`: `set_password(..., must_change=True)` leaves none; `must_change=False` keeps them.
  - `test_reset_totp_and_delete_user_remove_passkeys`
  - `test_existing_database_gains_the_table`: open a store, drop `passkeys`, reopen, add succeeds.
- [ ] **Step 3:** Run `python -m pytest -v -rfE tests/test_identity_passkeys_unit.py`; expect failures on the missing methods.
- [ ] **Step 4: Implement.** Add table `passkeys(id INTEGER PK AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, credential_id BLOB NOT NULL UNIQUE, public_key BLOB NOT NULL, sign_count INTEGER NOT NULL DEFAULT 0, rp_id TEXT NOT NULL, label TEXT NOT NULL, created_at REAL NOT NULL, last_used_at REAL, last_source TEXT NOT NULL DEFAULT '')` to `_SCHEMA`; `SCHEMA_VERSION = 5`. Call `remove_passkeys` from `set_password` when `must_change`, from `reset_totp` and from `delete_user`.
- [ ] **Step 5:** Run the new file and `tests/test_identity_*.py`; all pass (update a pinned schema version if one fails). Commit `feat: store passkeys in the identity store`.

### Task 2: Verification

**Files:** Create `financial_trends_reporter/passkeys.py`, `tests/passkey_authenticator.py`, `tests/test_trends_passkeys_unit.py`. Modify `requirements-gateway.txt`, the `*.lock` files, `src/gateway/THIRD_PARTY_NOTICES.md`.

**Produces:**
- `available() -> bool`
- `normalise_rp_id(host: str) -> str` (lower-case, port stripped)
- `class Challenges(clock=time.monotonic)`: `issue(purpose: str, owner: int | None, source: str) -> bytes` (raises `TooManyRequests` over 10 per source per 60 s; at most 100 pending, oldest dropped); `take(challenge: bytes, purpose: str, owner: int | None) -> bool` (single use, 120 s)
- `registration_options(rp_id: str, user_id: int, username: str, display_name: str, challenge: bytes, exclude: list[bytes]) -> str` (JSON; resident key and user verification required; `rp_name="Financial Insight"`)
- `signin_options(rp_id: str, challenge: bytes) -> str` (no `allowCredentials`)
- `challenge_of(credential: dict) -> bytes` (from `clientDataJSON`; raises `PasskeyError`)
- `verify_registration(credential: dict, challenge: bytes, rp_id: str) -> tuple[bytes, bytes, int]` (credential id, public key, sign count)
- `verify_signin(credential: dict, challenge: bytes, rp_id: str, public_key: bytes, stored_count: int) -> int` (new count)
- `class PasskeyError(ValueError)`, `class TooManyRequests(Exception)`
- Test helper `class Authenticator(rp_id: str)`: `register(options: dict, *, origin=None, uv=True) -> dict`, `sign(options: dict, *, origin=None, uv=True, count=0) -> dict`, returning the browser's `toJSON()` shape, built with an ES256 key from `cryptography` and a small CBOR encoder in the helper.

- [ ] **Step 1:** Add the requirement; `python -m pip install -r requirements-gateway.txt`; confirm the 3.x signatures with `help(webauthn.verify_registration_response)` and `help(webauthn.verify_authentication_response)`. Regenerate locks with `python tools/lock_requirements.py` on CPython 3.14 if `py -0` lists it; otherwise say so and check the lock diff by hand.
- [ ] **Step 2: Write the failing tests:** round trip succeeds; wrong origin, wrong RP ID, `uv=False`, wrong challenge and a tampered signature each raise `PasskeyError`; counts `(stored 0, got 0)` and `(0, 5)` and `(5, 0)` pass, `(5, 5)` and `(5, 4)` raise; a challenge is refused the second time, after 121 s, with the wrong purpose or owner; the 11th issue from one source raises; the 101st pending drops the first.
- [ ] **Step 3:** Run them; expect import failure.
- [ ] **Step 4: Implement.** Pass `credential_current_sign_count=0` to the library and apply the spec's counter rule here (the library's own rule rejects `(5, 0)`). Convert every library exception to `PasskeyError`.
- [ ] **Step 5:** Tests pass; also run `tests/test_requirements_lock_contract.py` and `tests/test_frozen_build_spec_static_unit.py`. Commit `feat: passkey verification`.

### Task 3: Routes and gate

**Files:** Modify `financial_trends_reporter/access_routes.py`. Test: `tests/test_trends_passkey_routes_functional.py` (new, using `Rig` from `tests/test_trends_access_gate_functional.py`).

**Consumes:** Tasks 1 and 2.

**Produces:**

| Route | Who | Body / reply |
|---|---|---|
| `GET /api/passkey/available` | public | `{"available": bool}` |
| `POST /api/passkey/signin/options` | public | `{"success", "options": {...}}` |
| `POST /api/passkey/signin` | public | `{"credential"}`; reply and cookie as `/api/signin` |
| `GET /api/passkey` | signed in | `{"success", "available", "passkeys": [...]}` |
| `POST /api/passkey/register/options` | signed in | `{"current"}` (password); `{"success", "options"}` |
| `POST /api/passkey/register` | signed in | `{"name", "credential"}` |
| `POST /api/passkey/remove` | signed in | `{"id"}` |

`register_access` keeps its signature and creates one `Challenges(clock)`.

- [ ] **Step 1: Write the failing tests:**
  - `test_set_up_then_sign_in_with_no_password` (cookie is Secure, HttpOnly, Strict; `/api/history` answers 200)
  - `test_wrong_current_password_gets_no_options`
  - `test_must_change_and_unenrolled_two_factor_cannot_set_up` (409)
  - `test_refusals_are_identical` for: unknown credential, removed passkey, disabled, expired, grant revoked, `must_change`, replayed response, expired challenge (each 401 with the global message, and one `passkey sign-in failed` event)
  - `test_password_lock_does_not_block_a_passkey_and_a_bad_passkey_does_not_lock`
  - `test_host_with_port_and_capitals_still_matches`
  - `test_second_set_up_of_same_phone_is_refused` (409)
  - `test_removing_own_passkey_ends_other_sessions_only`
  - `test_options_are_rate_limited_per_source` (429)
  - `test_missing_library` (monkeypatch `passkeys.available` to False: available false, other routes 503, password sign-in works)
  - `test_local_listener_cannot_set_up` (400)
- [ ] **Step 2:** Run; expect 404s.
- [ ] **Step 3: Implement.** Classify: the three public routes in `PUBLIC_REMOTE`; every passkey POST in `GUEST_WRITABLE_POST`; every passkey `/api/` rule in `TAB_FREE_ROUTES` and `PASS_THROUGH_FOR_PERCENT`; none in `MUST_CHANGE_ALLOWED` or `ENROL_ALLOWED`. Move the session-creation lines of `signin()` into one helper that both sign-ins call. After a self-removal: `store.end_sessions`, then `sessions.set_epoch` and `store.register_session` for the current token. A grant that is missing, or a store user who cannot sign in (status, expiry, `must_change`), is refused before a session exists.
- [ ] **Step 4:** Run the new file, `tests/test_trends_guest_view_only_contract.py`, `tests/test_trends_percent_view_leak_guard_regression.py` and `tests/test_trends_access_gate_functional.py`; all pass. Commit `feat: passkey sign-in routes`.

### Task 4: Pages and icon

**Files:** Create `financial_trends_reporter/frontend/passkeys.html`, `.../manifest.webmanifest`, `.../icons/{icon-192,icon-512,maskable-512}.png`. Modify `.../signin.html`, `.../index.html`, `financial_trends_reporter/access_routes.py`. Test: add to the Task 3 file.

**Produces:** `GET /passkeys` (signed in), and public `GET /manifest.webmanifest`, `/icons/icon-192.png`, `/icons/icon-512.png`, `/icons/maskable-512.png` (a fixed list, no path parameter).

- [ ] **Step 1: Failing tests:** `test_manifest_and_icons_are_public` (200 signed out; manifest has `start_url "/"`, `display "standalone"`, `short_name "Insight"`, `name "Financial Insight"`, three icons, the last with `purpose "maskable"`; types `application/manifest+json`, `image/png`); `test_passkeys_page_needs_sign_in` (302 to `/signin`); `test_icon_traversal_is_not_served`.
- [ ] **Step 2:** Make the PNGs from `frontend/assets/retirement_planner.png` (256 px) with a one-off Pillow script kept in the scratchpad; the maskable one centres the art at 80% on a solid `#1f2933`.
- [ ] **Step 3: Pages.** Use `PublicKeyCredential.parseRequestOptionsFromJSON` / `parseCreationOptionsFromJSON` and `credential.toJSON()`; hide the button where these or `/api/passkey/available` say no. `signin.html`: link the manifest; "Sign in with fingerprint" button; auto-prompt on load when `localStorage.fi_passkey === "1"`; `NotAllowedError` and `AbortError` show nothing; the success redirect is the password one. `passkeys.html`: password, name (default "Phone"), "Set up fingerprint sign-in", list with "Remove"; sets the flag on success; names go in through `textContent`. `index.html`: manifest link, and a "Fingerprint sign-in" link beside `#exitBtn`, shown only when `whoami.listener === "remote"`.
- [ ] **Step 4:** Tests pass, including `tests/test_trends_*security*` and CSP tests found by `grep -l csp_for_html tests/*.py`.
- [ ] **Step 5: Browser check** on a throwaway workspace in the scratchpad, never the real data. Add a Chrome virtual authenticator if the browser tools allow it; if they do not, use a Playwright script (`playwright` is installed) over `http://localhost`, with a test-only override of the expected origin inside the script, not in product code. Confirm set up, sign out, sign in, and a cancelled prompt. Commit `feat: fingerprint pages and home screen icon`.

### Task 5: Admin app

**Files:** Modify `admin_app/routes_users.py`, `admin_app/frontend/users.js`. Test: `tests/test_admin_app_users_functional.py`.

**Produces:** `GET /api/users` gives each person `passkeys` (as `list_passkeys`); `POST /api/users/remove-passkey {"id", "passkey"}` (404 if not theirs); `POST /api/users/remove-passkeys {"id"}`. Both end the person's sessions and audit as `user.remove-passkey` / `user.remove-passkeys`.

- [ ] **Step 1: Failing tests:** `test_passkeys_are_listed_without_key_material`, `test_remove_one_passkey_ends_sessions_and_audits`, `test_remove_all_passkeys`, `test_cannot_remove_another_persons_passkey`.
- [ ] **Step 2:** Run; expect failures. Implement the routes.
- [ ] **Step 3: UI.** In the person dialog's maintenance section, only when `u.passkeys` exists (the gateway console shares this file and has none): a table of name, added, last used, address, "Remove" per row, and "Remove all passkeys", each behind a confirm. Escape with `esc`.
- [ ] **Step 4:** Run the admin users tests and `tests/test_gateway_admin_console_functional.py`; pass. Commit `feat: remove passkeys from the Admin app`.

### Task 6: Docs, verification, hand-over

**Files:** Modify `documentation/OPERATIONS_RUNBOOK.md` (section 2 and its phone checklist), `documentation/SECURITY_MODEL.md`.

- [ ] **Step 1:** Document set-up, removal, the lost-phone two steps, the screen-lock PIN and Google sync limits, and `python -m pip install -r requirements.txt -r requirements-gateway.txt` on the PC (into the interpreter the scheduled task runs, `pythonw` on PATH), then `launchers\RESTART_INSIGHTS.bat`. Add checklist lines: install the icon, set up, sign in after 10 idle minutes, remove the passkey and confirm refusal.
- [ ] **Step 2:** Move the spec and plan to `documentation/archive/superpowers/`, status `implemented`.
- [ ] **Step 3:** `python tools/fast_gates.py` passes.
- [ ] **Step 4:** One security review of the branch diff (Opus, high): auth bypass, challenge reuse, route classification, what a signed-out caller can reach. Fix findings with a test each. Commit.
- [ ] **Step 5:** Report to the owner what is not verified (the real phone) and give the PC commands and phone steps. Push and open a PR only when asked.
