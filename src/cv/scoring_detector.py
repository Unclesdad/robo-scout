"""Scoring event detection"""

import cv2
import numpy as np
from dataclasses import dataclass
from typing import Any

from ..games.base import GameConfig, ScoringAction, MatchState


@dataclass
class ScoreChange:
    """Detected change in score"""
    timestamp: float
    alliance: str
    points_delta: int
    score_type: str | None = None  # e.g., "speaker", "amp"


class ScoringDetector:
    """
    Detects scoring events in FRC match videos.

    Uses multiple methods:
    1. OCR of score overlay
    2. Visual detection of game pieces entering goals
    3. Robot position correlation with scoring zones
    """

    def __init__(self, game: GameConfig):
        """
        Initialize the scoring detector.

        Args:
            game: Game configuration for the season
        """
        self.game = game
        self.previous_scores: dict[str, int] = {"red": 0, "blue": 0}
        self.score_history: list[ScoreChange] = []

    def detect_score_overlay(
        self,
        frame: np.ndarray,
        timestamp: float
    ) -> dict[str, int] | None:
        """
        Detect scores from the broadcast overlay using OCR.

        Args:
            frame: Video frame
            timestamp: Current timestamp

        Returns:
            Dict with red and blue scores, or None if not detected
        """
        # Score overlay is typically in the top portion of the frame
        h, w = frame.shape[:2]

        # Try different regions where score might be displayed
        score_regions = [
            (0, 0, w, int(h * 0.15)),  # Top bar
            (0, 0, int(w * 0.3), int(h * 0.2)),  # Top left
            (int(w * 0.7), 0, w, int(h * 0.2)),  # Top right
        ]

        for x1, y1, x2, y2 in score_regions:
            region = frame[y1:y2, x1:x2]
            scores = self._ocr_scores(region)
            if scores is not None:
                return scores

        return None

    def _ocr_scores(self, region: np.ndarray) -> dict[str, int] | None:
        """
        Perform OCR on a region to extract scores.

        This is a simplified implementation. Production use would
        employ a proper OCR library like Tesseract or EasyOCR.
        """
        # Convert to grayscale
        gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)

        # Threshold to isolate text
        _, thresh = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)

        # For now, return None as OCR requires additional libraries
        # In production, use pytesseract or easyocr here
        return None

    def detect_game_piece_scoring(
        self,
        prev_frame: np.ndarray,
        curr_frame: np.ndarray,
        timestamp: float,
        robot_positions: dict[int, tuple[float, float]]
    ) -> list[ScoringAction]:
        """
        Detect game pieces entering scoring areas.

        Uses motion detection and color analysis to identify scoring events.

        Args:
            prev_frame: Previous video frame
            curr_frame: Current video frame
            timestamp: Current timestamp
            robot_positions: Dict of team_number -> (x, y) in field coords

        Returns:
            List of detected scoring actions
        """
        actions = []

        # Calculate frame difference for motion detection
        diff = cv2.absdiff(curr_frame, prev_frame)
        gray_diff = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)

        # Threshold motion
        _, motion_mask = cv2.threshold(gray_diff, 30, 255, cv2.THRESH_BINARY)

        # Game-specific scoring detection
        if self.game.year == 2024:
            actions.extend(self._detect_crescendo_scoring(
                curr_frame, motion_mask, timestamp, robot_positions
            ))
        elif self.game.year == 2025:
            actions.extend(self._detect_reefscape_scoring(
                curr_frame, motion_mask, timestamp, robot_positions
            ))

        return actions

    def _detect_crescendo_scoring(
        self,
        frame: np.ndarray,
        motion_mask: np.ndarray,
        timestamp: float,
        robot_positions: dict[int, tuple[float, float]]
    ) -> list[ScoringAction]:
        """Detect Crescendo (2024) scoring events"""
        actions = []
        is_auto = self.game.is_auto(timestamp)

        # Look for orange notes in speaker/amp areas
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        orange_lower = np.array([10, 100, 100])
        orange_upper = np.array([25, 255, 255])
        note_mask = cv2.inRange(hsv, orange_lower, orange_upper)

        # Combine with motion
        scoring_motion = cv2.bitwise_and(note_mask, motion_mask)

        # Check each alliance's scoring zones
        for alliance in ["red", "blue"]:
            zones = self.game.get_scoring_zones(alliance)

            for zone in zones:
                # Get nearest robot from this alliance
                nearest_team = self._get_nearest_robot(
                    robot_positions, zone, alliance
                )

                if nearest_team is None:
                    continue

                # Check for note motion in this zone
                # (Would need pixel_to_field conversion in production)
                # For now, this is a placeholder for the scoring detection logic

        return actions

    def _detect_reefscape_scoring(
        self,
        frame: np.ndarray,
        motion_mask: np.ndarray,
        timestamp: float,
        robot_positions: dict[int, tuple[float, float]]
    ) -> list[ScoringAction]:
        """Detect Reefscape (2025) scoring events"""
        actions = []
        is_auto = self.game.is_auto(timestamp)

        # Detect coral (white) and algae (green)
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        # White coral
        white_lower = np.array([0, 0, 200])
        white_upper = np.array([180, 30, 255])
        coral_mask = cv2.inRange(hsv, white_lower, white_upper)

        # Green algae
        green_lower = np.array([35, 100, 100])
        green_upper = np.array([85, 255, 255])
        algae_mask = cv2.inRange(hsv, green_lower, green_upper)

        # Combine with motion for scoring detection
        coral_scoring = cv2.bitwise_and(coral_mask, motion_mask)
        algae_scoring = cv2.bitwise_and(algae_mask, motion_mask)

        # Similar zone-based detection as Crescendo
        # (Placeholder implementation)

        return actions

    def _get_nearest_robot(
        self,
        robot_positions: dict[int, tuple[float, float]],
        zone: Any,  # FieldZone
        alliance: str
    ) -> int | None:
        """Find the nearest robot from an alliance to a zone"""
        zone_center = (
            (zone.x_min + zone.x_max) / 2,
            (zone.y_min + zone.y_max) / 2
        )

        min_dist = float('inf')
        nearest_team = None

        for team, (x, y) in robot_positions.items():
            # Filter by alliance (based on team number convention)
            # In practice, you'd have alliance info from match data
            dist = ((x - zone_center[0]) ** 2 + (y - zone_center[1]) ** 2) ** 0.5
            if dist < min_dist:
                min_dist = dist
                nearest_team = team

        return nearest_team

    def correlate_scoring_with_robots(
        self,
        score_changes: list[ScoreChange],
        robot_trajectories: dict[int, list[tuple[float, tuple[float, float]]]]
    ) -> list[ScoringAction]:
        """
        Correlate detected score changes with robot positions to attribute scores.

        Args:
            score_changes: List of detected score changes
            robot_trajectories: Dict of team_number -> list of (timestamp, (x, y))

        Returns:
            List of ScoringAction with team attribution
        """
        actions = []

        for change in score_changes:
            timestamp = change.timestamp
            alliance = change.alliance

            # Find robot closest to relevant scoring zone
            best_team = None
            best_score = float('inf')

            for team, trajectory in robot_trajectories.items():
                # Find position at this timestamp
                for ts, pos in trajectory:
                    if abs(ts - timestamp) < 0.5:  # Within 0.5 seconds
                        # Check if in scoring zone
                        zones = self.game.get_scoring_zones(alliance)
                        for zone in zones:
                            if zone.contains(pos[0], pos[1]):
                                dist_to_center = (
                                    (pos[0] - (zone.x_min + zone.x_max)/2)**2 +
                                    (pos[1] - (zone.y_min + zone.y_max)/2)**2
                                ) ** 0.5

                                if dist_to_center < best_score:
                                    best_score = dist_to_center
                                    best_team = team
                        break

            if best_team is not None:
                is_auto = self.game.is_auto(timestamp)
                actions.append(ScoringAction(
                    timestamp=timestamp,
                    team_number=best_team,
                    alliance=alliance,
                    action_type=change.score_type or "unknown",
                    points=change.points_delta,
                    auto=is_auto
                ))

        return actions

    def get_score_summary(self) -> dict:
        """Get summary of all detected scoring"""
        summary = {
            "red": {"total": 0, "by_type": {}},
            "blue": {"total": 0, "by_type": {}},
        }

        for change in self.score_history:
            alliance = change.alliance
            summary[alliance]["total"] += change.points_delta

            score_type = change.score_type or "unknown"
            if score_type not in summary[alliance]["by_type"]:
                summary[alliance]["by_type"][score_type] = 0
            summary[alliance]["by_type"][score_type] += change.points_delta

        return summary

    def reset(self):
        """Reset detector state"""
        self.previous_scores = {"red": 0, "blue": 0}
        self.score_history.clear()
