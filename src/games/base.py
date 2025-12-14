"""Base game configuration class"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from enum import Enum


class RobotStrategy(Enum):
    """Robot strategy classification"""
    SCORING = "scoring"
    DEFENSE = "defense"
    CLIMB = "climb"
    INACTIVE = "inactive"
    TRANSIT = "transit"
    INTAKE = "intake"


@dataclass
class FieldZone:
    """Represents a zone on the field"""
    name: str
    x_min: float  # Field coordinates in meters
    x_max: float
    y_min: float
    y_max: float
    alliance: str | None = None  # "red", "blue", or None for neutral
    zone_type: str = "general"  # "scoring", "source", "stage", etc.

    def contains(self, x: float, y: float) -> bool:
        """Check if a point is within this zone"""
        return self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max


@dataclass
class ScoringAction:
    """Represents a scoring action detected"""
    timestamp: float  # seconds from match start
    team_number: int
    alliance: str
    action_type: str  # e.g., "speaker_high", "amp", "coral_l4"
    points: int
    auto: bool  # Was this during autonomous?
    position: tuple[float, float] | None = None  # Robot position when scoring


@dataclass
class RobotState:
    """State of a robot at a given timestamp"""
    timestamp: float
    team_number: int
    alliance: str
    x: float  # Field position in meters
    y: float
    heading: float | None = None  # Degrees, 0 = facing positive X
    strategy: RobotStrategy = RobotStrategy.TRANSIT
    has_game_piece: bool = False
    confidence: float = 1.0


@dataclass
class MatchState:
    """State of the entire match at a given timestamp"""
    timestamp: float
    robots: list[RobotState] = field(default_factory=list)
    red_score: int = 0
    blue_score: int = 0
    period: str = "auto"  # "auto", "teleop", "endgame"


class GameConfig(ABC):
    """Abstract base class for game configurations"""

    @property
    @abstractmethod
    def year(self) -> int:
        """Game year"""
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """Game name"""
        pass

    @property
    @abstractmethod
    def field_width(self) -> float:
        """Field width in meters"""
        pass

    @property
    @abstractmethod
    def field_height(self) -> float:
        """Field height in meters"""
        pass

    @property
    @abstractmethod
    def auto_duration(self) -> float:
        """Autonomous period duration in seconds"""
        pass

    @property
    @abstractmethod
    def teleop_duration(self) -> float:
        """Teleop period duration in seconds"""
        pass

    @property
    @abstractmethod
    def endgame_start(self) -> float:
        """Seconds from match start when endgame begins"""
        pass

    @property
    @abstractmethod
    def zones(self) -> list[FieldZone]:
        """Field zones for this game"""
        pass

    @property
    @abstractmethod
    def scoring_types(self) -> dict[str, dict[str, int]]:
        """
        Scoring types and their point values.
        Format: {action_name: {"auto": points, "teleop": points}}
        """
        pass

    @abstractmethod
    def get_scoring_zones(self, alliance: str) -> list[FieldZone]:
        """Get scoring zones for an alliance"""
        pass

    @abstractmethod
    def detect_scoring(
        self,
        prev_state: MatchState,
        curr_state: MatchState,
        frame: Any
    ) -> list[ScoringAction]:
        """Detect scoring actions between two states"""
        pass

    @abstractmethod
    def classify_strategy(self, robot: RobotState, match_state: MatchState) -> RobotStrategy:
        """Classify a robot's current strategy"""
        pass

    def get_period(self, timestamp: float) -> str:
        """Get the match period for a given timestamp"""
        if timestamp < self.auto_duration:
            return "auto"
        elif timestamp >= self.endgame_start:
            return "endgame"
        else:
            return "teleop"

    def is_auto(self, timestamp: float) -> bool:
        """Check if timestamp is during autonomous"""
        return timestamp < self.auto_duration
