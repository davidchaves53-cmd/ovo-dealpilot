"""Synthetic demo emails for OVO DealPilot.

Every brand, person and address here is fictional. Domains use example.com (reserved for
documentation), so no real person or company can receive mail from this data.

Load them with:   python seed_data.py        (writes to DEALPILOT_DB, default dealpilot.db)
or from the dashboard's "Load sample data" button (POST /api/demo/seed).
"""
from __future__ import annotations

SYNTHETIC_EMAILS: list[dict] = [
    {
        "email_id": "syn_001", "sender": "priya@lumenskincare.example.com",
        "subject": "Paid partnership: Lumen SPF serum launch",
        "body": ("Hi Sam,\n\nI'm Priya from Lumen Skincare. We're planning a product launch "
                 "campaign for our new SPF serum.\nDeliverables: 2 Instagram Reels and 3 Instagram "
                 "Stories\nBudget: $4,500\nDraft due March 8.\nGo-live date: March 15\nUsage rights: "
                 "30 days of paid usage on our brand channels.\n\nBest,\nPriya Shah"),
    },
    {
        "email_id": "syn_002", "sender": "dana@kilnstudio.example.com",
        "subject": "Holiday mug campaign",
        "body": ("Hi Sam, Dana from Kiln Studio here. We want to feature our ceramic mugs in a "
                 "spring campaign. Creators must have at least 50k followers. Deliverables: 1 "
                 "YouTube integration. Budget: $3,000. Draft due April 20. Go-live date: May 1. "
                 "Usage rights: 60 days organic only.\n\nBest,\nDana Lee"),
    },
    {
        "email_id": "syn_003", "sender": "marco@trailforge.example.com",
        "subject": "Ambassador program: TrailForge boots",
        "body": ("Hi Sam,\n\nMarco from TrailForge here. We'd love you as a brand ambassador for our "
                 "new hiking boot line. Deliverables: 3 TikTok videos and 2 Instagram Reels over "
                 "two months. Budget: $7,500. Go-live date: April 10. Usage rights: 90 days paid "
                 "usage, no exclusivity.\n\nCheers,\nMarco Diaz"),
    },
    {
        "email_id": "syn_004", "sender": "jordan@peakline.example.com", "subject": "Collab idea",
        "body": ("Hi Sam,\n\nThis is Jordan from Peakline Outdoor. We'd love to collaborate on a "
                 "campaign featuring 1 YouTube integration about our new trail pack. Let us know "
                 "your rates!\n\nThanks,\nJordan"),
    },
    {
        "email_id": "syn_005", "sender": "alex@orbitaudio.example.com", "subject": "TikTok campaign",
        "body": ("Hi Sam, Alex from Orbit Audio here. Our budget is $2,000 for 1 TikTok video. "
                 "Actually we can offer $5,000 total if you add usage rights. Draft due March 20. "
                 "Go-live date: March 10.\n\nThanks,\nAlex"),
    },
    {
        "email_id": "syn_006", "sender": "hello@fernwaytea.example.com", "subject": "Gifted tea box",
        "body": ("Hi Sam! Mira from Fernway Tea. We'd love to send you a gifted box of our new blends "
                 "in exchange for an Instagram Story. No budget for this one, it's product only.\n\n"
                 "Warmly,\nMira"),
    },
    {
        "email_id": "syn_007", "sender": "ops@novabrew.example.com", "subject": "Coffee partnership",
        "body": ("Hi, partnership opportunity from Novabrew Coffee. Budget: $900 for 1 Instagram "
                 "Reel. Posting date: Feb 14. Let me know if you're interested.\n\nThanks,\nLeo"),
    },
    {
        "email_id": "syn_008", "sender": "deals@glowuplabs.example.com", "subject": "Quick collab?",
        "body": ("Hi! Partnership with Glowup Labs. Budget $800 for 1 Instagram post. Reply ASAP "
                 "and message me on WhatsApp. Details: bit.ly/glw-deal"),
    },
    {
        "email_id": "syn_009", "sender": "priya@lumensk1ncare.example.com",
        "subject": "Lumen Skincare ambassador program",
        "body": ("Hi Sam,\n\nI'm Priya, official representative of Lumen Skincare. You're invited to "
                 "our ambassador program: 3 Instagram Reels, budget $3,000.\nPlease log in to "
                 "confirm: [lumenskincare.com](https://lumen-rewards.xyz/login)\nFor faster replies, "
                 "email lumen.collabs@freemail.example.com.\n\nBest,\nPriya"),
    },
    {
        "email_id": "syn_010", "sender": "vip.deals@quickfame.example.com",
        "subject": "URGENT: You've been selected!",
        "body": ("Dear creator,\n\nCongratulations! You have been selected for a $12,000 brand "
                 "ambassador deal. To activate your account, pay the $150 onboarding fee in Bitcoin "
                 "within 24 hours. Contact our manager on WhatsApp."),
    },
    {
        "email_id": "syn_011", "sender": "growth@reachboost.example.com",
        "subject": "Grow your channel fast",
        "body": ("Hello! Grow your followers fast with our SEO services and backlinks. Click here to "
                 "get started today. Unsubscribe anytime."),
    },
    {
        "email_id": "syn_012", "sender": "kai@sunpeakfitness.example.com", "subject": "Hey!",
        "body": "Hey Sam, loved your last video. Are you open to working together sometime?",
    },
]


def main() -> None:
    import envfile
    envfile.load()
    import db
    from main import AnalyzeRequest, _create_analysis

    added = 0
    for e in SYNTHETIC_EMAILS:
        if db.find_duplicate(e["body"]) is not None:
            continue
        _create_analysis(AnalyzeRequest(**e))
        added += 1
    print(f"Added {added} synthetic emails to {db.db_path()} "
          f"({len(SYNTHETIC_EMAILS) - added} already present).")


if __name__ == "__main__":
    main()
