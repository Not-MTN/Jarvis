# J.A.R.V.I.S. — what changed, what to do, and what is still unverified

> This is a troubleshooting report, not a “RequirementDone” checklist. Items are
> separated into **implemented**, **verified here**, and **still requires your
> Windows/microphone/Spotify runtime**.

## 1. Why Jarvis could not hear you

The old path had several independent blockers:

- `wake_enabled` was saved as `False`. It now defaults to `True`; a one-time
  `voice_setup_version: 2` repair upgrades old configs without overriding later
  explicit toggles.
- The Control Center “Hands-Free” button only flipped a core flag — it never
  opened a microphone. Both HUD and Control Center now instantiate
  `hud_app/voice-engine.js`, request permission, and start continuous capture.
- `/api/conversation_mode` still only flips the flag; the renderer now starts /
  stops the engine around it.
- There was no actionable “why can’t I hear?” answer. `/api/voice/diagnose`
  now reports the actual STT/TTS engines, microphone devices, wake-listener
  capability, exact problems, and fixes.
- The Windows launchers hard-coded `C:\Jarvis`, so the core and Spotify daemon
  could silently fail to start from any other folder. They are now portable and
  set `JARVIS_HOME` from their own location.

### Exact prerequisites on your PC

1. **Launch all three processes** with `Start_Jarvis.bat` (or
   `Launch_Jarvis.vbs`). It now starts `core/server.py`,
   `services/spotify/spotify_daemon.py`, and Electron from the repo folder.
   Do not start only `electron.exe`.
2. **Install voice dependencies**: `pip install -r requirements.txt`.
   That includes `faster-whisper`, `sounddevice`, `soundfile`, and `edge-tts`.
   If you prefer cloud STT, add a Groq or OpenAI key in the Vault instead.
   Without any STT engine, audio cannot be transcribed; the diagnostic report
   will say exactly that.
3. **Windows microphone privacy**: Settings → Privacy & security →
   Microphone → turn on *Let apps access your microphone* **and**
   *Let desktop apps access your microphone*. Set a working default input
   device and unmute it.
4. **Browser/HUD microphone permission**: click **👂** or **🎚 Mic Check** in
   the HUD, or **Fix microphone & wake word** in Control Center → Voice &
   Speech. On macOS the app now calls `askForMediaAccess('microphone')` at
   startup. The button also re-enables `wake_enabled`, queries
   `/api/voice/diagnose`, and starts continuous listening.
5. **Use it**: say **“Jarvis, status”** for wake word, press **F9** / **Speak**
   for push-to-talk, or press **F8** / **Talk** / **Hands-Free** for
   conversation mode. F8/F9 are delivered to the focused HUD/Control Center
   window.
6. **If it still does not answer**, read the diagnostic panel printed by the
   button. It will name the missing piece (no STT engine, no host microphone,
   wake listener dependencies, TTS missing, or browser permission blocked).
   Spoken replies need a TTS engine; text replies work without one.

## 2. Avatar, Spotify, lyrics, and the Dynamic Island

- Both renderers now load `hud_app/jarvis-shared.js` — one catalog of 24 skins,
  17 expressions, 7 empty-song fillers, one **exact SVG avatar renderer**, and
  one canonical Spotify normalizer. `classic` / Sentinel Prime is the default
  when the HUD opens and has a **Restore classic avatar** button in HUD Studio.
  The Dynamic Island, the large open-HUD avatar, and every Control Center avatar
  use the same `SHARED.avatarSvg()` markup as the 24-skin settings gallery.
- The Spotify daemon now writes one canonical status with legacy **and** HUD
  keys (`track/title`, `playing/is_playing`, `current_lyric/currentLyric`,
  cover, position, lyrics, freshness, reason, platform). It uses
  `JARVIS_HOME`, no longer hard-codes `C:\Jarvis`, clears stale cover art, and
  publishes an actionable reason instead of a blank “not connected”.
- In the compact Dynamic Island, the song title replaces the clock/date while
  a track is present. The main line shows synced lyrics, or explains when no
  lyrics are available without repeating the title. On wide bars, the middle
  context shows the next lyric or artist; the right readout shows playback
  state, time remaining and progress. On narrow bars, context gives way to
  the main line. When no song is playing, the clock/date and selected filler
  return. Clicking the pill opens the HUD.
- Speak, Talk, Ear, Reminder, App, Expand, Telegram, Focus, persona, status,
  and mic-equalizer controls were **moved out of the pill** into the expanded
  HUD deck. They remain wired and working; they are simply no longer cluttering
  the compact island.
- All seven fillers are available from **Control Center → Skins & HUD Studio
  → Empty Island Fill** and the expanded HUD: `status`, `quote`, `focus`,
  `agenda` (next saved reminder), `clock`, `custom` and `none`. The custom
  message is edited in the same settings page. Paused playback also uses the
  selected filler; its playback readout says **PAUSED**.
- Added containment/overflow CSS, clipped marquee/lyric-pop animations,
  reduced-motion support, full-width filler chips, and removed the duplicated
  18-skin catalog from the Control Center. Granular settings now sync back into
  their controls instead of showing defaults.
- Opening the HUD now grows the equipped avatar into a dedicated 220 px left
  column of the command deck. The same equipped skin drives the small Dynamic
  Island orb, that large left-side avatar, and the Control Center previews.
- Removed the cursor-following particle/bubble canvas and its mouse listener
  from the HUD. The offline preview now shares saved avatar settings between
  HUD and Control Center tabs, so choosing a gallery skin in one tab updates
  the other.
- The separate legacy `ui/island.html` now loads the same 24-skin Shared
  gallery, uses the exact same SVG avatars, has clock/date, and has the same
  minimal pill with no Speak/Talk/Ear/etc. button row. It is still not a third
  live window served by the active Electron app or offline preview.
- The pill has a configurable width range, stable-width option, 76 px default
  height, larger avatar and cover, and customizable lyric text. The Electron
  HUD remains transparent; only the offline preview gets a dark desktop
  backdrop so the HUD is visually readable.
- The HUD starts with an inline classic fallback and upgrades it to the shared
  animated SVG rig. Generated head-only and full-body images provide a fallback
  if inline rendering is unavailable. `tools/preview_hud.py` sends `no-store`
  for static assets.
- Replaced missing-glyph emoji/media symbols across the HUD and Control Center
  with renderable text/symbols and cleaned redundant icon labels, so both
  rendered pages no longer show empty boxes in the local browser capture.

**Avatar caveat:** the local Git history is a single shallow commit, so the
exact prior avatar cannot be recovered from history. You rejected the earlier
preview avatar and then explicitly chose the 24-skin settings gallery as the
only catalog and `classic` / Sentinel Prime as the default. Those choices are
implemented, but I cannot honestly claim the result is visually accepted until
you confirm it in the live preview. The separate, unserved `ui/island.html`
legacy renderer has now been converted too, but it is not part of the active
Electron HUD or offline preview.

## 3. Earlier sandbox verification

These are historical results from an earlier pass; the current verification
and limitations are in section 16 below.

- `259 passed` Python tests (`pytest -q`), including new Spotify/voice/API,
  portable-diagnostics, and launcher tests.
- `179 checks passed` in `npm run test:frontend`: real jsdom execution of both
  live renderer scripts, **62 HUD + 153 Control Center static buttons clicked
  with zero runtime errors**, static avatar fallback, exact gallery-SVG
  avatars, 24-skin gallery order, `classic` default, large expanded-HUD
  avatar, particle removal, minimal
  compact island with all controls moved into the deck, lyrics/cover/link
  rendering, filler choices, voice diagnostics, skin equip/restore, settings
  sync, CSS containment, IPC whitelists, and all static UI `/api` paths
  resolving to registered routes.
- `node --check` on all JS modules and all three inline renderer scripts;
  `py_compile` on the modified Python files; `git diff --check`.
- Linux Spotify daemon mock produced a canonical playing payload with
  Sunflower / Post Malone, position 12.4 s, duration 158 s, active lyric
  “Second line”, `hasLyrics: true`, and a cover URL.
- A **live browser preview** is running on port 8080 (see the preview panel),
  with `/control.html` for the Control Center. It uses an offline mock bridge;
  it is for visual review only.
- Real headless-browser screenshots at 1440×900 were captured and inspected
  before/after the layout correction. The final collapsed pill measured
  563×78 px with a 56×56 px visible avatar and zero compact-island buttons;
  the final expanded HUD showed the 210 px Sentinel Prime avatar in its left
  column. Both avatar `<img>` elements loaded with `naturalWidth` 76/210 and
  no console/page errors. HUD and Control Center screenshots were also checked
  for missing-glyph boxes after the icon cleanup.

## 4. What this sandbox cannot prove

- Real Windows SMTC / `winsdk` capture from the desktop Spotify app.
- Real microphone capture, wake-word recognition, Web Speech behavior, or
  Windows microphone privacy settings.
- Electron runtime, GPU compositing, and pixel-perfect layout at your desktop
  resolution; the browser preview is not an Electron runtime proof.
- That `classic` is the exact avatar you had before, for the Git-history reason
  above, or that the new visual layout is accepted. Your visual confirmation is
  still needed.
- `ui/island.html` is still a separate, unserved legacy renderer, although it
  now uses the Shared 24-skin gallery and a minimal pill. The core supplies the
  fields it needs and `/api/island/resize`, but the active Electron HUD and
  preview are `hud_app/index.html` and `hud_app/control.html`. It was not turned
  into a third live window, so its runtime appearance remains unverified here.

If the diagnostic report on your PC shows a specific blocker, send me its text
and I will fix that exact path rather than guessing.

## 5. Current feature pass — eyes, dizzy, player, rhythm and Island Studio

This pass is **work in progress**, not a final visual acceptance. It implements
the next set of requested HUD behaviors and updates PR #5 with a new commit.

### Implemented and locally exercised

- **Eyes follow the mouse:** the Shared gallery SVG marks each eye with
  `.skin-eye`; both the compact orb and expanded-HUD avatar receive
  `--eye-x` / `--eye-y` from a `requestAnimationFrame`-throttled mousemove
  handler. Reduced motion disables the effect. A real browser mousemove set
  `--eye-x: 1.60px` on the compact avatar.
- **Dizzy after repeated pokes:** `dizzyPokes` is configurable (default 5).
  Two quick pokes in a real headless browser with the threshold set to 2
  changed the live inline SVG to `data-expression="dizzy"` and added the
  animated dizzy glyph group. Pokes decay after 1.8 s.
- **Lyrics toggle with song-name fallback:** a working `Lyrics On/Off` button
  in the expanded player persists `islandLyricsEnabled`. With lyrics on, the
  compact island shows the active timed lyric and fits its width to the text;
  with lyrics off, it shows only `Sunflower — Post Malone` and leaves
  `lyrics-active`. The compact width is bounded by configurable minimum /
  maximum values (defaults 520 px / 1190 px).
- **Spinning cover disk and rhythm-synced flows:** the compact cover and the
  expanded player disk use the live cover URL and spin while playing. Flow
  bars use `--flow-level` values derived from playback position, track BPM or a
  configurable BPM override, sensitivity and bar count. Generic CSS animation
  is disabled in rhythm mode. A real browser render showed three distinct
  per-bar levels.
- **Expanded real-time player:** Prev / Play-Pause / Next, Shuffle, Repeat,
  Like, Lyrics, Studio and Relink are laid out in a readable 3×3 grid.
  Duration, elapsed time, seek and volume are visible. A real browser seek to
  64 s showed `1:04`; shuffle, repeat and like updated their visible states.
  These actions send `media-control` IPC; the Electron main process routes
  volume / seek / shuffle / repeat / like to the Spotify daemon action file and
  transport actions to the core media API. The offline preview implements the
  same action surface with a mutable playback mock.
- **Canonical player state:** `shuffle`, `repeat`, `liked`, `bpm` and `volume`
  now flow through Shared normalization, the daemon status, core online /
  offline status and the preview mock. Repeat values are canonicalized to
  `off | context | track`.
- **Dynamic Island / HUD customization studio:** Control Center builds 33 live
  controls in three groups — Compact Dynamic Island, Expanded HUD, Player /
  Rhythm / Avatar. They cover lyrics toggle, fit-to-lyrics maximum, minimum
  width, expanded width, avatar / cover / flow sizes, blur, gap, padding,
  radius, alignment, clock/date visibility and formats, all compact element
  visibility flags, large-HUD avatar visibility, HUD visibility, interface
  scale, reduced motion, high contrast, speak-chat, auto-expressions, rhythm
  sync, BPM override, flow sensitivity, flow count, eye tracking and dizzy
  threshold. Changes are debounced, persisted and broadcast to both windows.
  The dead `Floating music notes` and `Wallpaper Engine sync` toggles were
  removed rather than left as nonfunctional controls.
- **Improved expanded HUD:** the Music & Lyrics pane is now a unified player
  card plus a live lyrics panel with highlighted active line. The old cramped
  five-column control row was replaced with a readable 3×3 grid; the Spotify
  link chip, song/artist and player labels stay inside their card.

### Verification in this sandbox

- `220 checks passed` in `npm run test:frontend`, including new jsdom tests
  that actually dispatch DOM events for lyrics toggle, seek, volume, shuffle /
  repeat / like, studio-opener, eye-tracking, dizzy, rhythm levels, generated
  studio fields and dead-toggle removal. It also verifies canonical repeat
  aliases and standalone-SVG namespace / eye classes.
- `259 passed` in `.venv/bin/python -m pytest -q`; `node --check`, `py_compile`
  and `git diff --check` all passed.
- Real headless Chromium at 1440×900: HUD page had `errors=[]`; collapsed
  shell measured 759×78 px with a 56×56 px inline SVG avatar, zero compact
  buttons, `fitWidth=762px`, no document overflow and no visible text
  overflow. Expanded HUD measured 1080×618 px with a 210×210 px inline SVG
  avatar and nine readable player buttons. Lyrics-off, seek, shuffle, repeat
  and like interactions were exercised in the browser.
- Control Center studio render: 33 controls in 3 groups, no dead particle /
  wallpaper toggles, no horizontal overflow. The offline preview's control page
  still reports one nonfatal `ERR_CONNECTION_CLOSED` from unavailable local
  core APIs; the HUD page had no console/page errors.
- New screenshots are local, gitignored review artifacts:
  `hud_app/preview-new-collapsed.png`, `preview-new-expanded.png`,
  `preview-new-lyrics-off.png`, `preview-new-control.png`,
  `preview-new-control-studio.png`, `preview-new-dizzy.png`.

### Still unverified / limitations

- This sandbox cannot prove real Windows SMTC / `winsdk` capture, real desktop
  Spotify hotkeys or `pycaw` volume changes, real microphone / wake-word
  behavior, browser mic permission, Windows privacy settings, Electron GPU
  compositing, or pixel-perfect layout at the user's desktop resolution.
- The offline preview's mutable playback mock proves the UI/action contract,
  not a real Spotify account. Transport actions still depend on the Windows /
  SMTC path when Jarvis runs on the user's PC. The daemon tracks requested
  shuffle / repeat / like state and sends Windows hotkeys when available, but
  this Linux sandbox cannot verify that the desktop Spotify app obeys them.
- CPU usage was not benchmarked on the user's machine. The new animations use
  a 120 ms playback tick, throttled mousemove work and CSS variables rather
  than a per-frame canvas or cursor particles; no low-CPU claim is made beyond
  that design choice.
- No visual acceptance of this new pass has been given yet. The user should
  hard-refresh the live preview, confirm the compact / expanded HUD and
  Control Center studio, and report any remaining dead buttons or layout
  issues.

## 6. Cuter, livelier HUD and eyes-only dizzy pass

The user asked for a cuter/livelier Jarvis, a less button-only expanded HUD, a
dizzy animation that affects only the eyes, and a compact island that always
fits when resized. The four answers to the mid-build question were:
keep the existing avatar and make it cuter/livelier; use all low-CPU life
options; use spiral eyes plus tiny stars; and hide low-priority island elements
first when the island gets narrow.

### Implemented

- Kept the 24-skin gallery identity and `classic` default, but added cute
  details to the Shared SVG: blush cheeks, eye highlights, tiny sparkles,
  independent eye groups, and a separate `avatar-body` group. Idle life is
  CSS-only: breathing, periodic blinks, blush pulses and sparkle twinkles.
  Reduced motion disables all of these.
- Replaced the whole-avatar dizzy spin with **spiral eyes and tiny orbiting
  stars only**. The head, body and headgear stay still. The mood bubble now
  explicitly says “just my eyes are spinning”.
- Added a low-CPU expanded-HUD atmosphere: animated radial gradients, faint
  drifting star dots, five floating sparks, a companion mood bubble, and three
  living cards (Mood, Pulse sparkline, Focus bars). The sparkline and
  `--life-pulse` are updated once per second / through the existing playback
  tick; no canvas or per-frame particle loop was added.
- Added subtle micro-interactions to tabs, pills, player buttons and chips:
  hover lift/glow and pressed scale. The existing buttons remain functional;
  no decorative fake buttons were introduced.
- Reworked compact-island fitting with a priority system. On narrow viewports
  it first hides date, clock and flow bars, then applies `fit-compact` to
  shrink the avatar/cover, tighten gaps and reduce lyric size. Cover and avatar
  are hidden only in an impossible viewport. Width is bounded by viewport and
  configurable min/max, and long text still clamps with ellipsis. A
  `ResizeObserver`, visual-viewport resize listener and window resize listener
  keep it balanced during resizing.

### Verification

- `241 checks passed` in `npm run test:frontend`, including new tests for
  blush/eye shine/avatar-body, spiral dizzy eyes, removal of the whole-avatar
  `avatarDizzy` keyframes, ambient/living-card markup, companion mood updates,
  narrow-viewport priority hiding, shrink-before-hide behavior, and no
  horizontal overflow.
- `259 passed` in `.venv/bin/python -m pytest -q`; `node --check`, `py_compile`
  and `git diff --check` passed.
- Real headless Chromium at 1440×900: HUD page `errors=[]`; collapsed island
  measured 802×78 px with `fitWidth=804px`, cute avatar details, no overflow.
  Expanded HUD measured 1080×618 px with ambient life, mood bubble, pulse
  sparkline and no overflow. Two pokes produced `data-expression="dizzy"`,
  spiral-eye and star nodes, with the body still upright.
- Real headless Chromium at 420×900: compact island measured 388×78 px with
  `shellRight=404`; it hid date/clock/flows, applied `fit-compact`, kept the
  avatar and cover visible, and reported `overflow=[]` and no document
  overflow.
- New local screenshots: `hud_app/preview-cute-{collapsed,expanded,dizzy,narrow}.png`.

### Still unverified

- Visual acceptance of this cuter/livelier direction is still needed.
- Real Windows/Electron GPU compositing, exact animation smoothness and CPU
  usage on the user's PC cannot be measured here. The design avoids canvas
  particles and uses throttled CSS transforms/opacity, but no low-CPU claim is
  made beyond that implementation choice.
- Real Spotify, SMTC, microphone and wake-word limitations from section 5 and
  section 4 still apply.

## 7. Full companion-led redesign — dancing, tracking and stable width

The third HUD iteration is a character-led rebuild rather than another decoration pass. It keeps the existing Sentinel Prime identity and every working control, then adds a trackable `.avatar-head` group so the eyes and head follow the pointer; wider eye offsets and head tilt make the gaze obvious. While a track is playing, `syncAvatarDance()` enables the CSS `avatarDance` rhythm and an `.avatar-stage` halo/floor/note scene; the body stays still for the eyes-only dizzy state.

The Dynamic Island's left/right motion came from recomputing its width on every lyric and resizing the centered shell around each new text width. `islandStableWidth` (default on) now keeps a monotonic high-water width for the current lyric run and only shrinks after a sustained narrower interval, so long/short lyric changes no longer move the pill's centered edges. Width remains bounded by the `1190px` ceiling and the existing priority-hide resize logic.

The expanded HUD gained a Companion Deck ribbon, pane-specific ambient tints, scene labels, a reactive lyric waveform, mood/pulse/focus cards and low-CPU CSS micro-interactions. Control Center now has a matching companion strip, mood line, stable-width studio toggle and matching head/dance styling. Telemetry updates remain throttled to 1 Hz; animation is CSS/SVG-based and reduced-motion aware.

## 8. Minimal rebuild after full redesign rejection

The character-led redesign was explicitly rejected. This pass reverses that direction using the user's calibration: `avatar_scene` was the main problem, `minimal` was the desired direction, `stripped_controls` should preserve working controls without decoration, and `small_subtle` should retain the existing Sentinel Prime as a small clean presence with gentle eye following only.

Removed from the HUD: avatar stage, halo, floor, music notes, whole-body dance, head translation/rotation, mood bubble, Mood/Pulse/Focus cards, sparkline, 1 Hz ambience interval, ambient gradients/sparks, Companion Deck ribbon, pane scene labels/tints and lyric visualizer. The expanded left column is now a quiet 150px rail with a 72px avatar. The shared skin generator and static classic SVG no longer add sparkles or a separate head group. Control Center no longer has the companion strip or matching dance/head CSS, but keeps the stable-width studio toggle and all working settings.

Retained: Sentinel Prime/classic default, 24-skin gallery, six empty-song fillers, `1190px` lyrics ceiling, priority-hide resize behavior, stable Island width, eyes-only spiral dizzy with stars, seek/progress, player/settings actions, low-CPU CSS/SVG implementation and reduced-motion guards. Eye tracking is capped at 1.35px horizontally and 1.05px vertically. No canvas loop or new live window was added.

## 9. Avatar-only interaction pass

This pass intentionally leaves the minimal glass shell alone and focuses on the avatar and controls directly tied to it. The user selected one expanded-only avatar, one smart Talk toggle and richer automatic expression detection.

The compact Dynamic Island avatar and its static/live fallback were removed, so there is exactly one avatar when the HUD is open. `deckAvatarBtn` wraps a 104px interactive Sentinel Prime with a subtle presence ring, floating idle motion, antenna bob, visor shimmer, blinking, gentle eye tracking and expression-specific motion. The 17 shared expressions now render distinct SVG faces (arched/heart/star/spiral/sunglass eyes, varied mouths and small contextual extras) instead of just changing a data attribute. `avatar-classic.svg` was regenerated from that renderer.

Pokes no longer cycle expressions manually: five pokes within the short window produce eyes-only dizzy spirals and stars, while 1–4 pokes produce brief automatic wink/surprised/happy/confused reactions. `getActiveExpression()` now derives expressions from voice mode, recording/conversation state, music playing/liked/BPM/volume/track changes, chat success/errors, DND, notifications and long idle. The manual Expressions & Deck tab/pane, expression grid, quick-note widgets and telemetry mini-bar were removed from the HUD; the Control Center expression studio and settings remain.

Voice controls were consolidated into one `smartTalkBtn` that starts/stops listening and covers the old push-to-talk, hands-free and wake-diagnostic buttons. `pttBtn`, `talkModeBtn`, `wakeBtn`, `deckMicBtn`, `voiceFixBtn` and the redundant Speak checkbox are gone. F8/F9 and IPC voice shortcuts route to the same smart toggle. Stable Island width, eyes-only dizzy, priority-hide resizing and reduced-motion guards remain.

## 10. Single morphing avatar correction

The expanded-only avatar pass was explicitly rejected: the user wanted an avatar in the compact Dynamic Island too, with one avatar growing into the 104px HUD position, more life, and stronger mouse tracking. Calibration answers: `growth=morph`, `alive=all_motion`, `mouse=moderate`. Scope remains avatar-only on top of the minimal glass shell; the earlier `talk_control=smart` and `expression_scope=richer` decisions remain active.

There is now exactly one interactive avatar element, `#avatarOrbBtn`, in the compact Island. It stays visible and uses CSS `left/top/width/height` transitions to morph from 60px beside the cover to 104px in the expanded left rail. The duplicate `deckAvatar*` markup and live SVG host are gone. The compact cover now reserves its own space instead of sitting under the avatar, and the small circular cover is hidden while expanded so the open HUD cannot read as two avatars. Narrow resize keeps both the avatar and cover visible; only date, clock and flow bars are hidden before compact scaling.

The shared renderer wraps the face and headgear in `.avatar-head`, allowing restrained head translation/rotation alongside stronger eye tracking. The HUD adds whole-character bob/squash-stretch, antenna bounce, visor shimmer, expressive blinks, reaction bursts and music-reactive whole-character motion. Music playback adds `music-live`; expression changes and pokes trigger a short `react` burst. Reduced-motion guards disable the new animations and transitions. This is motion on the character itself, not a stage, halo, mood bubble, dashboard card or dancing scene.

Automatic expression detection still uses app/voice/music state and actions, including listening, speaking, music BPM/liked state, volume changes, chat success/errors, DND, notifications, likes and idle sleepiness. There is no manual HUD expression selector or Expressions & Deck tab. Five pokes still produce eyes-only dizzy spirals and tiny stars without spinning the whole avatar. The one smart Talk toggle remains.

### Verification

- `256 checks passed` in `npm run test:frontend`, including one morphing avatar host, 60px→104px expanded size, stronger restrained eye/head tracking, alive/music/reaction keyframes, five-poke dizzy, automatic expressions, narrow Island fit and expanded cover hiding.
- `259 passed` in `.venv/bin/python -m pytest -q`; extracted inline scripts and Shared pass `node --check`; `py_compile tools/preview_hud.py` and `git diff --check` pass.
- Real headless Chromium at 1440×900: HUD `errors=[]`; collapsed shell `816×78`, one 60px avatar host and visible cover, gaze `--eye-x=2.20px`, `--head-x=1.50px`, `--head-rot=2.40deg`; expanded shell `1080×489`, the same avatar host at `104×104`, no second avatar, cover hidden and no overflow. Liking a track settled on the automatic `love` expression; five pokes produced `dizzy`. Narrow 420×900 shell `388×78` kept the compact avatar and cover with `overflow=[]`. Control Center retained the head-group CSS and stable-width setting without a companion strip.
- New local screenshots: `hud_app/preview-morph-{collapsed,expanded,dizzy,narrow,control}.png`.

### Still unverified

- User/Electron visual acceptance, Windows GPU compositing, real Spotify/SMTC/volume/mic/wake actions and CPU smoothness on target hardware.
- This pass is a correction, not a `RequirementDone` or final acceptance claim.

## 11. Persistent face rig and soft-aura correction

The one-morphing-avatar pass still read as a profile picture with state-swapped faces. The user asked for expressions that feel like reactions rather than coded switches, plus a bit more mouse tracking. New calibration: `avatar_presence=soft_aura`, `expression_motion=both`; gaze moved from `moderate` to `moderate_plus`.

The hard circular button border/background/box-shadow were removed. `#avatarOrbBtn` is now an unframed character with a blurred radial aura (`::before`), so the robot silhouette itself is the control rather than a picture inside a badge. The compact Island still reserves its own space for the character and cover; expanded HUD still hides the small circular cover.

`Shared.skinSvg()` now emits one persistent `.avatar-face-rig` containing all 17 `.avatar-expression-layer` groups inside `.avatar-body > .avatar-reaction > .avatar-head`. Expression changes no longer rewrite the whole SVG: `setActiveAvatarExpression()` changes `data-expression`, updates the active layer and runs an anticipation/settle performance. The layers transition opacity/scale/position, while `.expression-shift` animates the face and body with `expressionAnticipation` and `expressionWeight`. Expression-specific physical reactions include recoil, swoon, listening tilt, speaking bob, sleepy droop and alert shake. A randomized low-frequency scheduler adds `micro-blink`, `micro-glance`, `micro-brow` and `micro-lean` classes; reduced-motion settings disable the scheduler and animations.

Gaze is stronger but restrained: eyes reach 3.0px horizontally/2.25px vertically, head reaches 2.2px/1.45px with 3.6° rotation, and a subtle body lean reaches 1.25px/1.7°. Eyes, head and body all use CSS variable transitions. Automatic state-derived expressions, one smart Talk toggle, five-poke eyes-only dizzy, 24 skins, six fillers, stable width and priority-hide resizing remain. Control Center now falls back to the full 17 Shared expressions when the preview/API returns only one, so its manual studio still shows every expression using the same face rig.

### Verification

- `273 checks passed` in `npm run test:frontend`, including the 17-layer persistent rig, one active layer, soft aura/no border, expression anticipation/reaction/micro keyframes, stronger gaze, body lean, 17 Control Center expression cards and five-poke dizzy.
- `259 passed` in `.venv/bin/python -m pytest -q`; extracted inline scripts plus Shared pass `node --check`; `py_compile tools/preview_hud.py` and `git diff --check` pass.
- Headless Chromium: HUD `errors=[]`; one avatar host; soft aura computed `blur(11px)` and `border=0px`; all 17 expression layers present with only one active; collapsed gaze `--eye-x=3.00px`, `--head-x=2.20px`, `--head-rot=3.60deg`, `--body-rot=1.70deg`; expanded avatar remains `104×104`. An expression change was observed with `expression-shift=true` and a matching active layer; a spontaneous `micro-brow` was observed. Automatic `love` and five-poke `dizzy` still work; narrow 420×900 shell `388×78` with `overflow=[]`. Control Center Expression Studio shows 17 cards, each with 17 layers and one active layer.
- New local screenshots: `hud_app/preview-organic-{transition,micro,control-expressions}.png` and refreshed `preview-morph-{collapsed,expanded,dizzy,narrow,control}.png`.

### Still unverified

- User/Electron visual acceptance, Windows GPU compositing, real Spotify/SMTC/volume/mic/wake actions and CPU smoothness on target hardware.
- This pass is a correction, not a `RequirementDone` or final acceptance claim.

## 12. Quiet parameterized-face correction

The soft-aura pass still moved too much on its own, and its expression layers still read as coded icon swaps. This correction keeps the one morphing avatar but makes three targeted changes: quieter autonomous motion, a larger expanded size, and facial deformation instead of discrete faces.

Autonomous motion was reduced: the constant whole-SVG bob/squash, music bounce, reaction burst, antenna bob, visor shimmer, expression-extra pulse and randomized micro-expression scheduler were removed. Remaining idle motion is a very small 6.2s breathing transform, slower blinks, a slow faint aura and a 1px music-reactive head nod only while playback is active. Expression changes still get a brief 0.46s head settle, but not a whole-body reaction. Mouse tracking remains at the stronger restrained level.

The expanded avatar grows from 104px to **128px** (`left:21px; top:156px`) while staying one element. The duplicated-looking compact cover remains hidden when expanded. The `deckAvatarName` and `deckAvatarHint` markup/CSS were removed, so the open HUD no longer shows “Sentinel Prime” or “Equipped · Classic” behind the avatar.

Shared now uses `faceRigSvg()` for live/gallery avatars. It emits one continuous face with two brows, two deformable eyes, scalable pupils, eyelids, blush and one mouth path. `FACE_PARAMS` defines numeric eyelid, pupil, brow, mouth, lid and blush targets for all 17 expressions; `faceParams()` exposes them. HUD `animateFaceTo()` interpolates those parameters over ~420ms and updates the mouth path each frame, so happy, wink, surprised, sleepy, angry, speaking and the other expressions deform the same facial features rather than swapping heart/star/sunglasses badges. Small contextual extras remain subtle; dizzy still hides normal eyes behind spirals/stars with no whole-avatar spin. The old discrete `avatar-expression-layer` renderer is no longer used by `avatarSvg()`.

Control Center uses the same renderer and still lists all 17 manual expressions. Its autonomous avatar animations were also reduced. Automatic detection, smart Talk, five-poke dizzy, 24 skins, six fillers, stable width and priority-hide resizing remain.

### Verification

- `278 checks passed` in `npm run test:frontend`, including facial parameters, one face rig, no discrete expression layers, no random micro scheduler, no constant whole-SVG animation, quiet keyframes, 128px expanded size, removed label and Control Center expression cards.
- `259 passed` in `.venv/bin/python -m pytest -q`; extracted inline scripts plus Shared pass `node --check`; `py_compile tools/preview_hud.py` and `git diff --check` pass.
- Headless Chromium: HUD `errors=[]`; compact avatar 60px, expanded avatar `128×128`, one avatar host, no label text behind it; soft aura `blur(11px)` and `border=0px`; face rig has two brows and two pupils. Expression parameters and mouth path were observed changing during `expression-shift`; no spontaneous micro class appeared. Automatic `love` and five-poke `dizzy` still work; narrow 420×900 shell `388×78` with `overflow=[]`. Control Center shows 17 expression cards using the same face rig.
- Refreshed screenshots: `hud_app/preview-morph-{collapsed,expanded,dizzy,narrow,control}.png`, `preview-organic-{transition,control-expressions}.png`.

### Still unverified

- User/Electron visual acceptance, Windows GPU compositing, real Spotify/SMTC/volume/mic/wake actions and CPU smoothness on target hardware.
- This pass is a correction, not a `RequirementDone` or final acceptance claim.

## 13. Shared full-body robot skins

All 24 existing skin IDs now use one floating, full-body companion model: a
rounded helmet and crest, recessed reflective visor, ear pods and fins,
capsule arms, a floating torso, waist seam and shield-shaped chest. Each skin
has its own shaded shell, visor and trim materials, plus themed details. The
model is **3D-styled SVG**, not a WebGL mesh, so it stays scalable and works
in offline HUDs and in a gallery with many simultaneous avatars. The existing
17-expression face rig, gaze tracking, reduced motion and classic default
remain in place.

The HUD, Control Center and legacy `ui/` gallery/island use the same renderer.
Legacy selections save a stable skin ID and update an already-open island.
Both galleries support keyboard selection. After editing the shared model,
regenerate the standalone and inline classic fallbacks with:

```sh
node tools/sync_avatar_fallbacks.js
```

`npm run test:frontend` checks the anatomy and materials of every skin, the
fallbacks, expression parameters, canvas alignment and legacy selection sync.
The browser preview can open the Control Center from the expanded HUD; select
**Skins & HUD Studio** to see the full catalogue.


## 14. Expressive companion motion

The shared robot now has separate pose and motion groups for its head, body
and both arms. `hud_app/avatar-motion.css` gives all 17 expressions distinct
poses and coordinated gestures: for example, speaking moves its hands and
mouth, listening tilts its head, and excited/celebrating adds a gentle bounce.
The chest plate has a subtle light pulse. These groups sit inside the existing
pointer-following transforms, so gestures do not replace eye/head tracking.
Dizzy animates the eyes and stars instead of spinning the whole character.

Live avatars and the large expression preview animate automatically; the 24
skin cards and 17 expression thumbnails are paused until hovered or keyboard
focused. OS reduced-motion and the in-app reduced-motion setting stop all
avatar animations and transitions while keeping static expressive poses. The
HUD also skips JavaScript facial interpolation and pointer-following under
reduced motion. Shared SVG consumers can set `motion: 'auto'`, `'hover'`, or
`'off'`; canvas base images use the static mode. Any HTML view embedding the
shared SVG should load `avatar-motion.css` alongside `jarvis-shared.js`.

A timed expression selected in the studio takes precedence over the
music-derived mood, including a timed return to neutral; higher-priority poke
and active voice reactions still work. Once its duration ends, the core restores
the configured default, and an old expiry cannot overwrite a newer selection.
The HUD and Control Center also fall back gracefully if disconnected. Hands-free
replies and thinking show their own poses instead of remaining in the listening
pose. The browser preview's mock expression API synchronizes and expires
selections across its Control Center and HUD, without requiring the real core.
The speaking mouth is an expressive loop, not audio-synchronized lip-sync.

Verification: `npm run test:frontend` passed 330 checks, and the full Python
suite passed 263 tests, including timed-expression API/WebSocket and race
coverage. Real Chromium verified that both hands move for all 17 expressions,
head and mouth gestures run, thumbnails stay paused until hover or keyboard
focus, gaze still follows the pointer, both reduced-motion settings work, and
expression selection/expiry synchronizes between windows with and without
music. Windows/Electron GPU performance and real audio/Spotify integrations
still need target-device verification.

## 15. Compact head and expanded companion

The HUD uses the same live SVG in both states. In the compact Dynamic Island,
its head (including each skin's headwear and expression) is centered and the
arms and torso are hidden. Opening the deck reframes that same rig and fades
in the complete floating body; collapsing reverses the change. Expressions,
pointer gaze and gestures continue on the existing rig. The compact size is
capped to fit short pills, and narrow-island scaling no longer carries over to
the expanded avatar. The legacy island never grows into a deck, so it stays in
head-only mode.

The inline classic fallback follows the same rules without JavaScript. If the
inline SVG is unavailable, the HUD switches between generated
`avatar-classic-head.svg` and `avatar-classic.svg` image fallbacks. Regenerate
both along with the inline fallback after any shared model change using
`node tools/sync_avatar_fallbacks.js`. Both OS and in-app reduced-motion
preferences switch framing and visibility immediately instead of animating.

Verification: the frontend smoke suite passed 344 checks and the Python suite
passed 263 tests. Chromium 127 and 153 checked all 24 skins in both states,
transitions, short pills, narrow windows, reduced motion and offline fallbacks;
the earlier expression, gesture, legacy and navigation browser checks also
passed. A packaged Windows/Electron run still needs target-device verification.

## 16. Latest Dynamic Island, reliability, and verification pass

### What is shown in the compact bar

- During playback, the song title replaces the clock/date in the top row. The
  line below shows synchronized lyrics. If there are no synced lyrics it says
  so, instead of showing the song name twice. When lyrics are switched off,
  the line says **Lyrics hidden**. If the title has nowhere else to appear on
  a narrow/customized bar, it stays on the main line instead.
- The previously empty wide middle area now shows the next synchronized lyric
  or, when there is no next lyric, the artist. With no track it shows focus
  information. The right readout shows playback state, elapsed/total time,
  remaining time, and optional progress, or the assistant's actual activity.
  Secondary readouts automatically disappear on narrower bars.
- Open **Control Center → Skins & HUD Studio → Dynamic Island Studio** to
  choose the top row (**song or clock/date**), middle context (**smart, next
  lyric, artist, activity, hidden**), right readout, progress, lyric alignment,
  width, and scrolling speed. The next-lyric preview may contain spoilers;
  select **Artist**, **Assistant activity**, or **Hidden** if preferred.
- When nothing is playing, the selected **Empty Island Fill** is shown:
  assistant status/reply, daily quote, focus, next pending reminder, clock and
  activity, a custom message, or an empty main line. Clock/date return in the
  top row if enabled. A paused track uses that filler but retains its title
  and a **PAUSED** playback indicator. The empty option clears the main line;
  the separately configurable middle/right readouts may still be visible.
- Lyrics are preferably supplied by the local Spotify daemon; LRCLIB is an
  optional online fallback. A missing or unavailable result is reported as
  such. Delayed results from a previous song are discarded.

### Reliability changes

- The standalone `hud_app` Electron start script now uses its checked-in
  `main.js`; it no longer overwrites it by building an empty `main.ts`. The
  Windows launcher no longer kills unrelated Python or Electron processes.
  Jarvis components use their own instance locks; the Spotify daemon's lock is
  a loopback socket on port 17776, released when the process exits.
- A microphone is not shown as listening before the host/browser capture path
  is confirmed. A completed or failed one-shot host capture returns to idle
  without overwriting a concurrent speaking/thinking state or timed expression.
  These are state fixes, not proof that a microphone or STT engine is installed.
- Three.js and the QR generator are bundled locally with their MIT notices.
  Telegram QR login is generated locally instead of sending its short-lived
  login URL to an external QR service. The memory graph provides an accessible
  list if WebGL is unavailable, keeps a failed add as an editable draft, and
  preserves deliberately small graphs and user-provided labels.
- The Ops panel keeps its Close button visible, allows horizontal access to
  all sections, stays open during startup diagnostics, and cleans up its
  auto-refresh timer on close. The live status bar is horizontally scrollable
  when the window is narrow.

### Latest checks in this sandbox

- Full Python suite: **272 passed**, using a temporary `JARVIS_HOME`.
  An Edge TTS connection attempted in an earlier run could not reach its
  external service; a working online voice was not verified.
- `npm run test:frontend`: **434 checks passed**, including mocked clicks on
  44 static HUD and 169 static Control Center buttons, state transitions,
  settings, lyric races, local QR, and voice failure/capture cases.
- `npm run test:browser`: **172 checks passed** in each of Chromium 127 and
  153 with the offline preview. These include all 14 Control Center navigation
  tabs, all 13 Ops tabs, WebGL node selection and fallback memory add/delete,
  local QR, reduced motion, and compact/expanded geometry at six viewport/DPI
  sizes.
- `npm run test:integration`: **15 checks passed** against an isolated real
  FastAPI/WebSocket server and the actual HUD/Control Center renderers,
  including authenticated requests, expression synchronization and expiry,
  reminders, memory, playback status and listening/idle transitions. Electron
  IPC, Spotify status, the audio device and transcription were simulated; TTS,
  background services and account connections were not run. This optional
  test requires Python runtime dependencies (including `uvicorn[standard]` and
  NumPy), a Chromium executable via `CHROME_PATH`, and an unused port 17780.
- Modified Python/JS modules and inline renderer scripts passed syntax checks;
  avatar fallback regeneration and `git diff --check` passed.

The running preview is an offline mock, not the native application. Packaged
Windows/Electron startup, GPU drivers, a real microphone/wake word/STT/TTS,
Spotify/SMTC and an actual Telegram login or account remain to be tested on
that device. The automated button sweeps verify handlers under mocks; they do
not prove that every external provider or destructive system action works.

## First launch and quiet speech

- On a Windows source checkout, run `Start_Jarvis.bat --setup` from Command Prompt
  after installing Python 3.11+ and Node.js. Setup installs the Python and Electron
  dependencies. Normal launches do not run package installers.
- `Start_Jarvis.bat` and `Launch_Jarvis.vbs` use the same launcher. After trying to
  start the services, it saves diagnostics to `storage\doctor_last.json`. An optional
  service listed as “not running” is not a failure of the core. Spotify still needs
  a usable Spotify session, and Ollama needs an installed model.
- Press F9, speak at your normal volume, then press F9 again to send the recording.
  Compare that with saying “Jarvis, could you turn the volume down a bit?” in wake mode.
  If only wake mode misses you, check its input device and sensitivity. If either mode
  transcribes your words correctly but takes the wrong action, the command router is
  the issue, not microphone volume.
- The Biometric Lab is optional and is not automatically started or enrolled by
  setup. It does not currently enforce owner-only commands or sleep the PC when
  you leave. Opening a Windows Settings page is supported; arbitrary app settings
  aren't guaranteed to have a voice action.

## Use Agent Reach for live browsing

Jarvis can use an existing [Agent Reach](https://github.com/Panniantong/Agent-Reach)
installation. On each launch, `Start_Jarvis.bat` reuses an existing
`agent-reach.exe` or installs a pinned copy into `storage\agent-reach-venv` if
none is found. It checks Agent Reach with `doctor` before starting the core;
searches and reads then run the CLI on demand. Check `storage\agent_reach_doctor.log`
or `storage\agent_reach_install.log` if browsing is unavailable. A failed check
or install does not prevent Jarvis from starting. Jarvis does not connect accounts
or post content for you.

- **“Search the web for UK train strikes”** returns live source links when available;
  if Agent Reach cannot search, Jarvis tries its built-in search.
- **“Read https://example.com”** shows an excerpt and links to the source via Agent Reach.
- **“Open https://example.com”** hands the address to your default browser.

For sites that need JavaScript, `Start_Jarvis.bat --setup` also installs Chromium
for the existing Playwright browser integration. Say **“Browse https://example.com”**
to load the rendered page in Jarvis's own browser, or **“Open https://example.com”**
to open it in your normal browser. Jarvis does not import your normal browser's
cookies, bypass sign-ins, or grant itself permission to submit forms. Browser tool
clicks and typing remain subject to approval.

## Start Jarvis when you sign in to Windows

`Start_Jarvis.bat --setup` installs the runtime dependencies and registers a
shortcut in your Windows user Startup folder. Already set up? Run
`Start_Jarvis.bat --enable-startup` once. Use `--disable-startup` to remove the
shortcut. This starts after you sign in, not before the Windows login screen.

The normal launcher starts the core, HUD and Spotify bridge, checks Agent Reach,
and starts Ollama if installed and its port is free. It checks PATH and Ollama's
usual per-user install location. Local inference still needs an installed Ollama
model. See `storage\doctor_last.json` for service status and
`storage\ollama_startup.log` for Ollama launch output. Chromium starts on demand;
Python libraries are loaded by the services, not launched as separate processes.
