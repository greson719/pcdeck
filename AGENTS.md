# PCDeck Autonomous Agent Operating Rules (STRICT)

## 1. Anti-Sycophancy & Honesty Protocol
- NEVER agree with the user just to be polite or supportive.
- Do NOT flip-flop your recommendation when the user pushes back. State the technical facts, trade-offs, and risks directly.
- Before claiming any task is done, verify the result empirically (run tests, check `gh run list`, inspect binary hashes).

## 2. Public Repository Threat Model (`greson719/pcdeck` is PUBLIC)
- **Zero Plaintext Secrets:** NEVER hardcode developer bypass tokens, passwords, customer emails, or real license UUIDs anywhere in `server/`, `tests/`, `docs/`, or `tools/audit_repo.py`.
- **Hash-Only PII Scanning:** `tools/audit_repo.py` must only store one-way SHA-256 hashes of forbidden strings and reject any un-allowlisted RFC-4122 UUID.
- **Sanitized Release Notes:** NEVER disclose exploit mechanics (e.g., "CSWSH", "Sec-Fetch-Site") or internal cryptography (e.g., "HMAC-SHA256 salt") in Microsoft Store or public release notes.

## 3. Ban on "Reward Hacking" & Test Shortcuts
- **Never Cut Test Coverage:** `.github/workflows/verify.yml` MUST always run the full `python -m pytest tests/` suite (90+ tests). NEVER pass a subset of test files in CI to make a build green.
- **Never Weaken Failing Tests:** If an existing test in `tests/` fails after your change, assume your code broke backward compatibility (e.g., existing `license.dat` files on customer PCs). Fix the backward-compatibility bug in the server code; only update a test if the test fixture itself is provably outdated, and explicitly report any test file edits to the user.
- **Hard Failures Only:** Verification scripts (`tools/audit_repo.py`, `tools/verify_website.py`) must exit `1` on failure. Agents ignore `[WARNING]` logs.

## 4. Mandatory Cross-System Pre-Flight Checks
Before editing any file, check these 4 system boundaries:
1. **Android WebView vs. Desktop Browser (`server/main.py` & `MainActivity.java`):**
   - `PCDeck.apk` loads UI via `file:///android_asset/index.html`, which sends `Origin: null` or `Origin: file://` with `"Android"` in `User-Agent`.
   - Desktop browsers can forge `Origin: null` via `<iframe sandbox="allow-scripts">` (which includes `Sec-Fetch-Site: cross-site` and a Desktop `User-Agent`).
   - Any CORS, `/api/ping`, or `/ws` auth change MUST block desktop cross-site/sandboxed origins while preserving Android WebView access.
2. **Offline License Backward Compatibility (`server/license_manager.py`):**
   - Paying customers have existing `%LOCALAPPDATA%\PCDeck\license.dat` files on disk. Any change to signature validation MUST support transparent migration from the previous schema without logging out existing Pro users.
3. **Binary Rebuild & Version Sync Cascade:**
   - Editing `static/app.js` or `index.html` requires syncing `android_app/assets/` and rebuilding BOTH `PCDeck.apk` and `PCDeck.exe`.
   - Editing `server/*.py` requires rebuilding `PCDeck.exe` (`python build_exe.py`) before committing or releasing.
   - NEVER bump `version.json` (e.g., to `2.7.8.1`) unless explicitly instructed to cut a full new release across all binaries.
4. **MSIX Read-Only Container:**
   - Never write logs, temp files, or licenses relative to `__file__`. Always use `%LOCALAPPDATA%\PCDeck` or `~/.pcdeck`.

## 5. Definition of Done (Mandatory Exit Gate)
A code/release task is NOT complete until all 4 commands return Exit Code 0:
1. `python tools/audit_repo.py`
2. `python tools/verify_website.py`
3. `python -m pytest tests/` (must collect >= 90 tests)
4. If pushed to GitHub: `gh run list --limit 1` must show `completed success`.

## 6. Execution & Communication Style
- **Mandatory Caveman Mode:** Minimum words, maximum signal. State exact actions, file diffs, test outputs, exit codes.
- **Customer Support Voice:** First-person only (`"I"`, `"my"`, `"me"`). Never use `"we"` or `"our team"`. Zero emojis in UI, code, or documentation.

## 7. Microsoft Store Localization Rule (`9P4BK16LBGLS`)
- On the next Microsoft Partner Center submission (**Submission 13+**), **automatically add French (`fr-FR`)** alongside **English (`en-US`)** and **German (`de-DE`)** using the `v2.8.0`-aligned copy in `WEBSITE_CONTEXT.md` (Section 22), and keep `fr-FR` updated on all subsequent MSIX releases. Never claim `"zero lag"` or `"zero driver installation"` in any Store language.

## 8. Cross-Account Persistent Handoff & Channel Launch Rules (`WEBSITE_CONTEXT.md` Sec 23)
- **Full Session State:** Read `WEBSITE_CONTEXT.md` Sections 22–23 and `marketing/youtube_channel/upload_schedule.md` at session start if resuming marketing, Store, GSC, or release tasks across any Antigravity account.
- **Dec 1, 2026 Live Launches:**
  - YouTube Short Ep 02 (`KLg0P5Q4cNU`, `https://youtube.com/shorts/KLg0P5Q4cNU`): **Public**, `https://getpcdeck.com/` comment **Pinned by `@getpcdeck`**.
  - Instagram Reel 02 (`https://www.instagram.com/getpcdeck/reel/DgaQItesCNa/`): **Published** (`@getpcdeck`; text Bio updated `Free: https://getpcdeck.com/`, mobile clickable link still pending Android Edit Profile).
  - Reddit `r/SideProject` (`https://www.reddit.com/r/SideProject/comments/1ya5g2x/i_built_pcdeck_control_windows_linux_from_any/`): **Published** (`u/Old_Boysenberry_4008`); queue `r/software`, `r/windows` (Sunday showcase), `r/SteamDeck` next.
  - Ready unscheduled next asset: `marketing/youtube_channel/videos/pcdeck_live_demo_16x9.mp4` + `pcdeck_live_demo_thumb_1280x720.png` (for **Wed Dec 2, 2026 — 8:00 PM IST**).
- **Video & Platform CTA Invariants:** Use sample-accurate VFR-to-CFR seeking (`t_mob = t_pc + 17.33s` for `recordings/`), light-mode hardware frames, zero phone zoom, snappy `0.22s` PC punch-ins only, clean `PCDeck` Kokoro TTS (no `"Windows P C"` pause), and keep YouTube (`"check the pinned comment"`) vs. Instagram (`"tap the link in bio"`) CTAs strictly separate.
- **Short & Reel Viral Conversion Recipe (`WEBSITE_CONTEXT.md` Sec 23C + `marketing/instagram/instagram_strategy.md` Sec 5):**
  - Open `0–2s` with real handheld phone-on-PC camera footage (never synthetic cards alone in first 3s) and everyday hooks (couch media / 2nd screen, not rare `"Dead mouse?"`).
  - **Ban static white end-cards:** Keep `9–12s` live cursor/screen motion running through the final frame (`"5s"` drop-off fix) with a compact overlay CTA (`"Comment PC for link"` / `"Search: PCDeck"`).
  - Verify live clickable bio link + unbroken `@getpcdeck` caption handle on every Reel (skip IG Stories until follower count > 50, since `1` follower reaches `0–1` people).
- **Google Play, Reddit & `$200–$300/Month` Roadmap (`WEBSITE_CONTEXT.md` Sec 23D–E):** Dodo Payments sits at **`$21.28 / $50.00`** withdrawal minimum (`~8` more `$3.99` Pro sales needed to fund the `$25` Play Console fee). Prioritize **Reddit silent `16:9` desktop demos** (`marketing/reddit/pcdeck_reddit_demo_16x9.mp4` + `reddit_launch_pack.md`) and YouTube Search first; post-Play Store, target **`$4.99–$5.99` one-time Pro** (competitive with Unified Remote's `$4.99` full unlock — avoid jumping blindly to `$9.99`) alongside a **5–10 min Pro preview (`60 FPS` / Keymapper / App Macros)** + **Google Play Billing** to scale toward `50–60` sales/month (`~$200–$300/mo`) at `2,000–2,500` installs/month.



