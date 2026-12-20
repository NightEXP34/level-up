"""Syncs mastery.db stats into the AUTO-SYNC block of state/LEARNER_STATE.md."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from core.db.models import MasteryDB

AUTO_SYNC_START = "<!-- AUTO-SYNC:START -->"
AUTO_SYNC_END = "<!-- AUTO-SYNC:END -->"

DEFAULT_TEMPLATE = f"""# Learner State

## Profile
<!-- Filled from Memory Import or Direct Interview. Do not edit inside AUTO-SYNC markers. -->
- Background:
- Focus fields & goals:
- Strengths:
- Known gaps:
- Tools & environment:

## Learning Preferences
- Style:
- Preferred analogies/visuals:
- Daily time budget:

## Active Campaigns
- Campaign:
- Current level:
- Priority (Anchor / Side-Quest):

{AUTO_SYNC_START}
## Auto-Synced Stats (managed by core/db/state_sync.py)
- Streak: 0 days
- Shields: 0
- Top 5 weakest concepts: (none yet)
{AUTO_SYNC_END}
"""


def _build_sync_block(db: MasteryDB, active_campaigns: list[str] | None) -> str:
    profile = db.get_global_profile()
    lines = [
        "## Auto-Synced Stats (managed by core/db/state_sync.py)",
        f"- Streak: {profile.streak_days} days",
        f"- Streak Shields: {profile.streak_shields}",
        f"- Last Active Date: {profile.last_active_date or 'never'}",
    ]

    if active_campaigns:
        progress_rows = [
            db.get_campaign_progress(slug) for slug in active_campaigns
        ]
    else:
        progress_rows = db.list_campaign_progress()
    lines.append("- Active Campaigns:")
    if progress_rows:
        for row in progress_rows:
            if row is None:
                continue
            lines.append(f"  - {row.campaign_slug}: Level {row.level}, {row.xp} XP")
    else:
        lines.append("  - (none yet)")

    weakest = db.get_weakest_concepts(limit=5)
    lines.append("- Top 5 Weakest Concepts:")
    if weakest:
        for concept in weakest:
            lines.append(
                f"  - {concept.campaign_slug}/{concept.concept_id}: "
                f"{concept.mastery_score:.2f} ({concept.failures} failures)"
            )
    else:
        lines.append("  - (none yet)")

    return "\n".join(lines)


def sync_learner_state(
    db: MasteryDB,
    learner_state_path: Path,
    active_campaigns: list[str] | None = None,
) -> Path:
    learner_state_path = Path(learner_state_path)
    learner_state_path.parent.mkdir(parents=True, exist_ok=True)

    if not learner_state_path.exists():
        learner_state_path.write_text(DEFAULT_TEMPLATE, encoding="utf-8")

    text = learner_state_path.read_text(encoding="utf-8")
    block = _build_sync_block(db, active_campaigns)
    replacement = f"{AUTO_SYNC_START}\n{block}\n{AUTO_SYNC_END}"

    if AUTO_SYNC_START in text and AUTO_SYNC_END in text:
        start = text.index(AUTO_SYNC_START)
        end = text.index(AUTO_SYNC_END) + len(AUTO_SYNC_END)
        text = text[:start] + replacement + text[end:]
    else:
        # Markers missing: append the block so future syncs can find it.
        text = text.rstrip("\n") + "\n\n" + replacement + "\n"

    learner_state_path.write_text(text, encoding="utf-8")
    return learner_state_path