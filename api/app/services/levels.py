"""The eight collectible tiers, from lifetime points (earned, never lowered by spending)."""

from app.schemas.points import LevelOut

# (key, name, lifetime points needed, rarity). The one place the thresholds live.
LEVELS = (
    ("wallflower", "wallflower", 0, "common"),
    ("plus_one", "plus one", 50, "common"),
    ("butterfly", "social butterfly", 100, "uncommon"),
    ("regular", "dance floor regular", 200, "uncommon"),
    ("insider", "after-hours insider", 400, "rare"),
    ("main_character", "main character", 800, "epic"),
    ("headliner", "headliner", 1500, "epic"),
    ("legend", "legend of the night", 3000, "legendary"),
)
TIERS = [LevelOut(key=k, name=n, min_points=m, rarity=r) for k, n, m, r in LEVELS]


def level_info(lifetime: int) -> tuple[LevelOut, LevelOut | None]:
    """The tier a lifetime total reaches and the next one (None at the top)."""
    idx = max(i for i, tier in enumerate(TIERS) if lifetime >= tier.min_points)
    return TIERS[idx], TIERS[idx + 1] if idx + 1 < len(TIERS) else None
