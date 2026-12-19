# Video recording checklist (Windows 11 + OBS Studio)

## 1. Prepare the demo data (deterministic)
```powershell
cd OVO_DealPilot\backend
.venv\Scripts\activate
del dealpilot.db, settings.json 2>$null        # fresh start: removes ONLY local demo data
uvicorn main:app                                 # terminal 1 (no --reload while recording)
```
```powershell
cd OVO_DealPilot\frontend
npm run dev                                      # terminal 2
```
Open http://localhost:5173. You should see "No emails processed yet". Click **Load sample data**
only on camera (Scene 2).

## 2. Screen and browser
- [ ] Display resolution **1920×1080**, Windows scaling 100–125%
- [ ] Browser window maximised; **zoom 110%** (Ctrl +) so text is readable in the video
- [ ] Hide bookmarks bar (Ctrl+Shift+B); close other tabs; use a clean browser profile
- [ ] Turn on **Do not disturb** (Windows notifications off); close chat apps and email
- [ ] Desktop and taskbar contain nothing private

## 3. Secret and private-data check (before every take)
- [ ] No `.env` file, terminal or editor with API keys visible on screen
- [ ] Terminals show no keys (`$env:` variables are never echoed)
- [ ] Only the fictional sample data is in the app (fresh database)
- [ ] No personal email, phone number or real brand correspondence anywhere on screen

## 4. OBS Studio setup
1. Install OBS Studio (obsproject.com). On first run, choose **Optimize for recording**.
2. **Settings → Video:** Base and Output resolution 1920×1080, 30 FPS.
3. **Settings → Output → Recording:** format **MP4** (or MKV, then *File → Remux*), quality "High Quality, Medium File Size".
4. **Sources:** add **Window Capture** (your browser) or **Display Capture**. Add **Audio Input Capture** (your microphone).
5. **Audio:** in the mixer, speak normally; the mic bar should peak in the yellow, never red.
   Add filters on the mic: *Noise Suppression* (RNNoise) and *Noise Gate*.
6. Optional: small webcam overlay in a corner.

## 5. Microphone test
- [ ] Record 10 seconds of the Scene 1 narration, play it back with headphones
- [ ] No echo, hum or fan noise; volume consistent; close the window and turn off fans if needed

## 6. Recording workflow
1. Rehearse the script once out loud with a timer (target 2:30, max 3:00).
2. Start recording, wait 2 seconds, then begin Scene 1.
3. If a scene goes wrong, pause, reset that step, and redo it (cut later), or restart from step 1 of this checklist.
4. Stop recording; **watch the whole file** before uploading.

## 7. Verify the recording
- [ ] Length between 2:00 and 3:00
- [ ] All text readable at 1080p; cursor visible
- [ ] Audio clear for the whole video
- [ ] Every number spoken matches what's on screen
- [ ] No secrets or private data visible (scrub through once just for this)
- [ ] Upload as **public or unlisted** (check the official rules) on YouTube or Vimeo; open the link in an incognito window

## Demo validation (run on this build, cloud environment, headless Chrome)
Every step in `DEMO_SCRIPT.md` was executed automatically against the live app:

| Step | Check | Status |
|---|---|---|
| Empty state | "No emails processed yet" shown on fresh DB | PASS |
| Load sample data | 12 emails loaded; Legitimate 5 · Scam alerts 3 · Spam 1 | PASS |
| TrailForge detail | P1, score 100; Deal tab shows $7,500, 3 TikTok videos + 2 Instagram Reels, April 10 | PASS |
| AI reasoning tab | quoted evidence shown | PASS |
| Suspicious filter → Lumen | lookalike domain, link mismatch, reply-to-other-address flags shown | PASS |
| Regenerate friendly draft | new version created, tone friendly | PASS |
| Approve with blank | blocked with "Fill in [Your name]" | PASS |
| Approve after filling | "Nothing was sent" + status approved + audit trail | PASS |
| Overview after approval | "1 approved" shown | PASS |
| Real recording | no video exists yet | NOT TESTED (you record it) |
| Windows 11 run | not available here | NOT TESTED |
