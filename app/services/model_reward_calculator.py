"""
Model Reward Calculator - User rating normalization.

Simplified: Only normalizes user rating (1-5) to reward (0.0-1.0).
All other signal computation removed - user rating is the only signal.
"""


def normalize_rating(rating: int) -> float:
    """
    Normalize star rating (1-5) to [0, 1] score.
    - 1 star = 0.0
    - 2 stars = 0.25
    - 3 stars = 0.5
    - 4 stars = 0.75
    - 5 stars = 1.0
    
    Args:
        rating: Star rating (1-5)
    
    Returns:
        Normalized rating score (0-1)
    """
    if not rating or rating < 1 or rating > 5:
        return 0.5  # Neutral if invalid
    
    return (rating - 1) / 4.0  # 1→0.0, 5→1.0

