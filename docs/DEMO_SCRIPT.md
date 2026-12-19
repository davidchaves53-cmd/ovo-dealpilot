# DealPilot: Demo Script (target 2:30)

Everything shown is live and was verified on this build (see "Demo validation" in
`VIDEO_RECORDING_CHECKLIST.md`). Data is fictional (the built-in sample set). No AI service is
needed; the demo runs on the built-in rules engine, so it can't be derailed by an AI outage.
If you do enable an LLM, say so on camera. Never present pre-recorded output as live.

**Setup before you hit record:** fresh database, both servers running, browser at
http://localhost:5173 on the empty Overview, 1600–1920 px wide, zoom 110%. Full steps in the checklist.

---

### Scene 1: The problem (0:00–0:20) · *Overview, empty*
> "Creators and their managers get brand emails every day. A few are great paid deals. Most are vague,
> or spam. And some are scams that pretend to be real brands. Reading and answering all of them by
> hand takes hours, and one wrong reply to a scam can cost real money."

**Transition:** move the mouse to **Load sample data**.

### Scene 2: The solution (0:20–0:35) · *click Load sample data*
> "This is DealPilot. It reads each email, sorts it, pulls out the deal, checks for scam warning signs,
> and drafts a reply. And nothing is ever sent without a person approving it. Here are twelve
> fictional brand emails."

### Scene 3: Email processing (0:35–0:55) · *Overview fills; point at the cards*
> "Each email is analyzed in about a millisecond. Five real opportunities, three scam alerts, one spam,
> and the rest flagged for a closer look. The deal value only counts money the brands actually wrote
> down. Nothing is estimated."

Point at: **Legitimate 5**, **Scam alerts**, **Potential deal value**.

### Scene 4: Deal intelligence (0:55–1:30)
**Action:** click **TrailForge** in *Top opportunities*.
> "TrailForge: real, top priority, score one hundred. Every part of that score is explained:
> pay, workload, deadline, how credible the brand looks."

**Action:** click the **Deal** tab.
> "Here's what it pulled out: seventy-five hundred dollars, three TikToks and two Reels, live April
> tenth, ninety days of usage. If something isn't in the email, it stays blank. It never guesses."

**Action:** click **AI reasoning**.
> "And here's *why*, with quotes straight from the email."

### Scene 5: Scam screening (1:30–1:55)
**Action:** **Inbox** → classification filter **Suspicious** → open **Lumen Skincare ambassador program** → **Fraud risk** tab.
> "This one claims to be Lumen Skincare. But the sender's domain swaps an 'i' for a '1', the link says
> lumenskincare.com but actually goes somewhere else, and it asks me to reply to a free email account.
> DealPilot never clicks the link. It calls these warning signs, not proof, and drafts a polite
> request for verification instead of a yes."

### Scene 6: AI response + human approval (1:55–2:20)
**Action:** clear the filter → open **TrailForge** → in the reply panel set **Tone: Friendly** → **Regenerate**.
> "Back to the real deal. The draft only uses facts from the email, and it asks for the contract
> instead of agreeing to anything. I can change the tone and regenerate."

**Action:** replace `[Your name]` with your name → **Approve draft**.
> "It won't let me approve with blanks left in. Approving just saves my final text, and every
> decision is logged. DealPilot never sends email; I stay in control."

### Scene 7: Value and close (2:20–2:30) · *click Overview*
> "Sorting, checking and drafting replies for a whole inbox takes seconds instead of hours, and every
> decision is explained. I built this solo in the 36-hour window. The next step is connecting it
> directly to an inbox. Thanks for watching."

---

## Measured numbers you may quote (from `backend/benchmark.py`, this build)
- Analysis engine: **~0.8 ms per email** (median), 1,000 runs, 0 errors.
- Full API call incl. saving + draft: **~6 ms** (median).
- Dashboard ready with 300 emails: **~0.3 s** (browser, dev server).
Don't quote "under 5 minutes per inbox" or time-saved figures unless you've measured them yourself.

## If something fails live
- **"API offline" banner** → "Quick restart." Run `uvicorn main:app` again → click **Retry**.
- **Blank page** → refresh; data is safe in the database.
- **Anything else** → stop and re-record that scene. Never fake a result on screen.
