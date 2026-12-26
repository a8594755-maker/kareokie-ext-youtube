# Changelog

## 1.0.11 — 2026-12-26

- Windows: installing a newer yt-dlp no longer leaves files in the folder of KAREOKIE's Python. KAREOKIE 4.5.0 took them
  for damage and loaded its engine (about 380 MB) again at the next start.
- Windows：安裝新版 yt-dlp 時，不會再在 KAREOKIE 的 Python 資料夾留下檔案。KAREOKIE 4.5.0 會把它們當成損壞，下次啟動時重新下載引擎（約 380 MB）。

## 1.0.10 — 2026-12-24

- An import YouTube refuses (HTTP 403) waits 10 to 20 seconds, looks the video up again for a new file address and
  tries once more. The same after a "confirm you're not a bot" check, before the sign-in is offered. One second try per
  import; cancelling ends the wait at once. Private, removed and other errors are reported without a wait. A saved
  sign-in that works is still used at once, and a computer without Chrome or Edge keeps its 5 / 15 / 30 s waits.
- After a second try the error code says so: the reason of the first failure, this version, and how many second tries
  worked on this computer since the last such code (`changed.http403.t403.v1.0.10.ok2`). Only for the app's error
  reports; nothing about the video.
- The second try starts with an empty download, so parts of two different files can't end up in one.
- A video the bot check blocked is remembered only when it was really tried again; asking for it once more no longer
  makes those 6 hours longer.
- Cancelling an import that uses the sign-in no longer counts as a warning sign for the account.
- Subtitles are found in song folders whose path has square brackets.
- YouTube 拒絕傳送檔案（HTTP 403）或要求確認不是機器人時，會等 10 到 20 秒、重新查一次影片，再試一次，只試一次。
  按取消會立刻停止。私人影片、已移除的影片和其他錯誤不會多等。
- 再試一次之後仍失敗時，錯誤代碼會記下第一次失敗的原因、擴充版本，以及這台電腦先前有幾次再試成功，不含影片資料。

## 1.0.9 — 2026-12-23

- Windows: downloads with a YouTube sign-in work without anything to install. They need a JavaScript runtime, and only
  the Mac version fetched one; on a PC without deno, Node.js or Bun every signed-in import ended with "Requested
  format is not available". The first import now downloads deno 2.9.8 (about 41 MB, from its GitHub release, SHA-256
  checked) into the extension's data folder. A runtime already on PATH that is new enough is used instead. yt-dlp no
  longer looks for one by name, which on Windows started in the song folder.
- The deno download reports its progress every few seconds, so the app no longer takes a slow one for a stall.
- "HTTP 403" and a missing runtime have messages of their own instead of "YouTube changed something". An error code
  ends in `.nojs` when there was no runtime (`changed.format.nojs`).
- Windows：登入 YouTube 後下載，不必再自己安裝任何東西。這種下載需要 JavaScript 執行環境，過去只有 Mac 版會自動取得；
  電腦裡沒有 deno、Node.js 或 Bun 時，登入後每次匯入都會失敗。現在第一次匯入會下載 deno 2.9.8（約 41 MB，來自官方
  GitHub，並核對 SHA-256）到擴充的資料夾；PATH 裡已有夠新的執行環境就直接使用。
- 下載 deno 時每隔幾秒回報進度，網路慢也不會被當成卡住。
- HTTP 403 和缺少執行環境各有自己的說明，不再一律顯示「YouTube 改了網站」。

## 1.0.8 — 2026-11-24

- Fixed a hang during the pre-import yt-dlp update. pip runs without prompts, times out after 90 seconds,
  and cleans up its process tree on exit. Cancelling the import also stops the update.
- 修正匯入前更新 yt-dlp 時可能卡住的問題。pip 不會等待輸入，逾時上限為 90 秒，結束時會清理整棵程序樹。
  取消匯入也會停止更新。

## 1.0.7 — 2026-11-23

- Installation and extension updates now install yt-dlp 2026.10.26 and yt-dlp-ejs 0.8.0 from hash-verified
  wheels. Updating from 1.0.6 reinstalls both dependencies. The extension's import-time updater can still pick
  up later yt-dlp releases.
- 安裝或更新擴充時，會從通過雜湊驗證的 wheel 安裝 yt-dlp 2026.10.26 與 yt-dlp-ejs 0.8.0。
  從 1.0.6 更新時會重新安裝這兩個套件。擴充在匯入時仍可自動更新至後續的 yt-dlp 版本。

## 1.0.6 — 2026-11-09

- Every error now carries an `error_code` (the extension protocol's optional attribute, app 0.3.2 and later), so the
  app's anonymous crash reports group failed imports by cause instead of by the message, which is in each user's
  language. Never shown to the user; older apps ignore it, and nothing else changes.
  - The extension's own messages: their kind (`blocked`, `blocked.again`, `cookies`, `signin-needed`,
    `signin-expired`, `account-cap`, `account-paused`, ...). "YouTube changed something yt-dlp can't handle yet"
    also says which sign yt-dlp gave: `changed.format`, `changed.signature`, `changed.nsig`, `changed.images`,
    `changed.http403`.
  - Errors passed through as yt-dlp wrote them (the app explains these itself): `private`, `members_only`,
    `age_restricted`, `region_blocked`, `live_not_started`, `copyright`, `unavailable`, `rate_limited`,
    `certificate`, `network`, `bad_url`, `ffmpeg`, `disk`, `file_in_use`; anything else keeps no code and groups by
    its exception class, as before.
  - A finished download without an audio file: `no_audio`.

## 1.0.5 — 2026-11-01

- Sign in to YouTube from the import panel, with no setup. When YouTube's "confirm you're not a bot" check blocks
  an import and no sign-in is saved, the error is short and in the app's language, and it comes with a button:
  "Sign in in a browser window, then try again" (「開啟網頁登入後再次嘗試」), plus a one-line hint to use a
  secondary account. The button opens Chrome (or Edge) with a profile of the extension's own, never the usual one.
  Every time, the window first shows a red full-window warning, "Don't sign in with your main account" (YouTube may
  restrict or disable accounts that download), served on 127.0.0.1 in the app's language. Its Continue button stays
  disabled until the user ticks "I understand the risk, and I'm using a separately created secondary account";
  closing the window before that cancels. The user then signs in themselves and closes the window. The window is a
  plain browser with nothing attached (Google refuses to sign in a browser it sees being driven over DevTools:
  "This browser or app may not be secure"). Once it is closed, a headless browser on the same profile reads its
  youtube.com / google.com cookies, the extension saves them in its data folder, sealed with Windows' data protection
  (another Windows user or PC can't open them; elsewhere the file is readable by this user only), and the app
  retries the import. yt-dlp gets a readable copy for the length of a call, deleted afterwards. The browser shows Google's pages in the app's language (`--lang`).
- Apps before 0.3.0 don't pass their language: the messages then follow the language picked in the desktop app
  (its settings.json above the extension's data folder) before the system's.
- New extension method `action(action_id, progress, cancel, options)` with `signin` and `signout`. Apps that show
  action buttons pass `context["features"] = ["actions"]`. The manifest lists the ids as a top-level `"actions"`
  key (current apps reject unknown capabilities but ignore unknown keys), with `timeouts.action` = 900 s. Older
  apps get the same sign-in from the import itself: a blocked import opens the sign-in window and goes on.
- The sign-in is kept across imports, app restarts and extension updates; yt-dlp's refreshed cookies are saved back
  after every call through a copy that replaces the file in one step. When YouTube stops accepting it, the error
  says so and offers the button again (the kept profile is usually still signed in, so no password is needed).
  `signout` deletes the profile and the cookies.
- The account is used as little and as gently as possible: searches, metadata, music videos and imports go
  without it, and only an import the bot check blocked without it is tried with it (at most one retry, 1.5 s
  between requests, one at a time). After 30 imports a day with it, the sign-in window asks: stop for today
  (recommended) or "I understand the risk, continue anyway", which holds until local midnight; closing the window
  stops. If it is still blocked while signed in, or YouTube reports account trouble (unusual traffic, too many
  requests, a suspended account), it isn't used for 24 hours, and the user is told to check the account and not
  to keep retrying. The warning page says use is kept to a minimum but restriction can't be ruled out.
- Removed the settings "Use my YouTube sign-in from a browser" and "Or a cookies.txt file"; values saved by 1.0.2-1.0.4
  are ignored. A saved "Chrome" there used to fail every import with "Couldn't read your YouTube sign-in from
  Chrome", which read like the extension couldn't open Chrome.
- Separate from KAREOKIE: the extension relies only on the public extension protocol (the SDK's `PROTOCOL.md`).
  It learns what a newer app can do only from the context (`appVersion`, `locale`, `features`), and builds with its
  own `tools/kext.py` (no fallback into a KAREOKIE checkout). From app 0.3.0, which shows errors without the
  exception class, a message's title is in the message itself; older apps still get it as the class name. The README
  links only the public site and SDK.
- Cancelling an import stops it at once, also while yt-dlp is still reading YouTube's pages (before only its
  download noticed a cancel, and the app killed the call 3 s later). Found by the SDK's `kext test`, which 1.0.5 passes.
- Messages follow the app's language: newer KAREOKIE versions pass it to extensions (`locale`: English,
  Traditional Chinese, Japanese, Korean); older ones fall back to the system's display language as before. Korean
  is new. Progress messages (bot-check waits, the sign-in, yt-dlp updates) are translated too.
- Some blocks don't pass: one video can be blocked on every try while others play from the same network. Without
  Chrome or Edge or a saved sign-in, a video blocked through every retry is remembered for 6 hours, and importing
  it again tries once and reports at once instead of waiting about a minute.

## 1.0.4 — 2026-11-01

- YouTube's "confirm you're not a bot" check no longer fails an import at once. It is often a passing flag on one
  request (the same import asked for again 10-40 s later usually goes through), so a blocked import now waits and
  tries again after 5, 15 and 30 s, showing the wait in its progress; cancelling the import stops the wait.
  Searches and metadata look-ups try once more after 3 s. Only when every try is blocked does the error appear.

## 1.0.3 — 2026-10-27

- macOS (Apple Silicon): the JavaScript runtime for YouTube's player challenges is found where Mac installers put it
  (Homebrew, MacPorts, the deno / Bun installers, Volta, nvm), since an app started from the Finder doesn't see the
  shell's PATH. Without a working one (Node.js 22+, deno 2.3+, Bun 1.2.11+) the first import downloads a pinned
  deno, checked against its SHA-256, into the extension's data folder. Windows is unchanged.
- macOS: readable errors follow the Mac's preferred language, and the browser sign-in error explains the keychain
  prompt instead of Windows' cookie encryption.
- `build.py --unsigned`, and the package never includes the Finder's `.DS_Store` / `._*` files.

## 1.0.2 — 2026-10-27

- yt-dlp keeps itself up to date: imports check PyPI at most every 12 hours (and again after an error a newer
  yt-dlp may fix, at most every 30 minutes) and install a newer yt-dlp into the extension's data folder. After a
  "confirm you're not a bot" or a broken-format error, the import is retried once with the new yt-dlp. Before,
  yt-dlp stayed at the version installed with the extension, and old versions get blocked by YouTube.
- Readable errors in English, Traditional Chinese and Japanese (Windows' display language) instead of raw yt-dlp
  output: blocked by YouTube's bot check (what to try: no VPN / proxy, another network, wait, browser sign-in),
  cookies that can't be read, and YouTube changes yt-dlp can't handle yet.
- New settings: "Use my YouTube sign-in from a browser" (Firefox, Chrome, Edge, Brave; off by default) and a
  cookies.txt file, for networks YouTube keeps blocking. Firefox is the one that works on Windows: Chrome, Edge
  and Brave encrypt their cookies.
- YouTube's player challenges are solved with a JavaScript runtime when one is installed (deno, Node.js or Bun)
  together with the new `yt-dlp-ejs` dependency, which gives yt-dlp the full list of formats.
- The video's language (the uploader's setting) goes to KAREOKIE with the title and artist. KAREOKIE 0.2.0 uses it
  to tell the original lyrics from the subtitles' translations when it can't recognize the sung language itself.

## 1.0.1 — 2026-10-26

- Released as a community extension: unsigned (KAREOKIE shows its usual "do you trust this extension" warning
  before installing), author "kareokie-ext-youtube contributors". yt-dlp stays unpinned so new yt-dlp releases
  are picked up when the extension is installed or updated.
- More reliable audio downloads: a plain HTTPS audio stream is preferred over segmented (HLS) audio, failed
  pieces are retried, and a download that still loses a piece fails instead of leaving a file with missing or
  no audio (reported as "Couldn't decode the audio … received no packets").

## 1.0.0 — 2026-10-24

- First release as a separate extension (the YouTube code previously built into KAREOKIE).
- Search YouTube without an API key (`ytsearch`, flat extraction; live streams skipped).
- Import: best audio stream as-is, the uploader's subtitles (lyrics candidates) and the music video
  (downloaded while KAREOKIE separates the audio, video-only, up to the app's `videoQuality` height, in the
  most space-efficient codec offered: AV1, then VP9, then H.264 → `video.mp4` / `video.webm`; none when off).
- Settings: download the music video, use subtitles.
- yt-dlp is installed into the extension's own folder, never into the app.
