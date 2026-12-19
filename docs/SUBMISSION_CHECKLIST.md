# Submission checklist (OVO Hack 48)

Deadline per the overview page: **Sun Dec 20, 2026, 7:00 AM ET**. Recheck the official rules.
Nothing here is submitted automatically. You do each step yourself.

## Must do (blocks submission)
- [ ] Run the app on your Windows machine with the README commands (never done yet)
- [ ] `cd backend; python -m pytest -q` passes locally · `cd frontend; npm test` and `npm run build` pass
- [ ] Create the **public GitHub repo** from your own account; first commit, then push
- [ ] Before every push: confirm `git status` shows **no** `.env`, `*.db`, `settings.json`
- [ ] Secret scan before pushing (e.g. `gitleaks detect --source . -v`, or GitHub push protection on)
- [ ] README: fill in the AI tool disclosure placeholder (other tools you used)
- [ ] Record the **2–3 minute demo** (`docs/DEMO_SCRIPT.md` + `docs/VIDEO_RECORDING_CHECKLIST.md`) and upload as public/unlisted (check the rules)
- [ ] Optional but high-value: with a real API key, run `python evaluate.py --llm` and report the actual result in the README
- [ ] **Devpost entry**: description, repo link, video link, disclosures
- [ ] Arena: ask organizers once more for the starter kit / output schema. If none by the deadline,
      decide whether to submit `--force-answers` output (clearly labelled internal format)
- [ ] Open the repo and video links in an incognito window before submitting

## Should do
- [ ] Add 2–3 screenshots to the README / Devpost
- [ ] Final clean commit with a clear message
- [ ] Verify team/eligibility rules (student-only per the overview)

## Don't
- Don't claim Arena accuracy, production use or real-LLM results.
- Don't add features in the last hours. Submit first.
- Don't commit API keys, real emails or phone numbers.

## Security audit status (this build)
- Secret scan of all source files: clean. No API keys in code.
- `.env`, `.env.*`, `*.db`, `settings.json`, keys and credential files are git-ignored (verified with `git check-ignore`); `.env.example` is tracked with placeholders only.
- All email addresses in code and data use `example.com`. No real contact details.
