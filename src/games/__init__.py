"""Game configurations for different FRC seasons"""

from .base import GameConfig
from .crescendo_2024 import Crescendo2024
from .reefscape_2025 import Reefscape2025

SUPPORTED_GAMES = {
    2024: Crescendo2024,
    2025: Reefscape2025,
}

def get_game(year: int) -> GameConfig:
    """Get the game configuration for a given year."""
    if year not in SUPPORTED_GAMES:
        raise ValueError(f"Game year {year} not supported. Supported years: {list(SUPPORTED_GAMES.keys())}")
    return SUPPORTED_GAMES[year]()

__all__ = ["GameConfig", "Crescendo2024", "Reefscape2025", "SUPPORTED_GAMES", "get_game"]
