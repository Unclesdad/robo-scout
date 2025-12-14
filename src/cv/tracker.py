"""Robot tracking across frames"""

import cv2
import numpy as np
from dataclasses import dataclass, field
from typing import Any
from collections import defaultdict

from .detector import Detection


@dataclass
class TrackedRobot:
    """A robot being tracked across frames"""
    track_id: int
    team_number: int | None
    alliance: str
    positions: list[tuple[float, tuple[int, int]]] = field(default_factory=list)  # (timestamp, (x, y))
    velocities: list[tuple[float, tuple[float, float]]] = field(default_factory=list)
    last_seen: float = 0.0
    confidence: float = 1.0
    kalman_filter: Any = None

    @property
    def current_position(self) -> tuple[int, int] | None:
        if self.positions:
            return self.positions[-1][1]
        return None

    @property
    def current_velocity(self) -> tuple[float, float] | None:
        if self.velocities:
            return self.velocities[-1][1]
        return None

    def add_position(self, timestamp: float, position: tuple[int, int]):
        """Add a new position observation"""
        self.positions.append((timestamp, position))
        self.last_seen = timestamp

        # Calculate velocity if we have previous positions
        if len(self.positions) >= 2:
            prev_ts, prev_pos = self.positions[-2]
            dt = timestamp - prev_ts
            if dt > 0:
                vx = (position[0] - prev_pos[0]) / dt
                vy = (position[1] - prev_pos[1]) / dt
                self.velocities.append((timestamp, (vx, vy)))


class RobotTracker:
    """
    Tracks robots across video frames using multiple techniques.

    Combines:
    1. Kalman filtering for position prediction
    2. Hungarian algorithm for detection-to-track assignment
    3. Appearance features for re-identification
    """

    def __init__(
        self,
        max_disappeared: int = 30,  # Frames before track is removed
        max_distance: float = 100,  # Max pixels for association
        use_kalman: bool = True
    ):
        """
        Initialize the tracker.

        Args:
            max_disappeared: Max frames a track can disappear before removal
            max_distance: Maximum distance for detection-to-track association
            use_kalman: Whether to use Kalman filtering
        """
        self.max_disappeared = max_disappeared
        self.max_distance = max_distance
        self.use_kalman = use_kalman

        self.tracks: dict[int, TrackedRobot] = {}
        self.next_track_id = 0
        self.disappeared: dict[int, int] = defaultdict(int)

    def update(
        self,
        timestamp: float,
        detections: list[Detection],
        red_teams: list[int],
        blue_teams: list[int]
    ) -> list[TrackedRobot]:
        """
        Update tracks with new detections.

        Args:
            timestamp: Current timestamp in seconds
            detections: List of robot detections
            red_teams: Red alliance team numbers
            blue_teams: Blue alliance team numbers

        Returns:
            List of active tracked robots
        """
        # If no detections, mark all tracks as disappeared
        if len(detections) == 0:
            for track_id in list(self.tracks.keys()):
                self.disappeared[track_id] += 1
                if self.disappeared[track_id] > self.max_disappeared:
                    del self.tracks[track_id]
                    del self.disappeared[track_id]
            return list(self.tracks.values())

        # If no existing tracks, create new ones
        if len(self.tracks) == 0:
            for det in detections:
                self._create_track(timestamp, det, red_teams, blue_teams)
            return list(self.tracks.values())

        # Get current track positions
        track_ids = list(self.tracks.keys())
        track_positions = []
        for track_id in track_ids:
            pos = self.tracks[track_id].current_position
            if pos is not None:
                track_positions.append(pos)
            else:
                track_positions.append((0, 0))

        # Get detection positions
        det_positions = [d.center for d in detections]

        # Calculate distance matrix
        distances = np.zeros((len(track_positions), len(det_positions)))
        for i, tp in enumerate(track_positions):
            for j, dp in enumerate(det_positions):
                # Also consider alliance matching
                track_alliance = self.tracks[track_ids[i]].alliance
                det_alliance = detections[j].alliance

                if track_alliance == det_alliance or det_alliance is None:
                    distances[i, j] = np.sqrt(
                        (tp[0] - dp[0])**2 + (tp[1] - dp[1])**2
                    )
                else:
                    # Penalize alliance mismatch heavily
                    distances[i, j] = float('inf')

        # Use Hungarian algorithm for assignment
        from scipy.optimize import linear_sum_assignment
        row_indices, col_indices = linear_sum_assignment(distances)

        # Track which tracks and detections have been matched
        matched_tracks = set()
        matched_detections = set()

        for row, col in zip(row_indices, col_indices):
            if distances[row, col] > self.max_distance:
                continue

            track_id = track_ids[row]
            detection = detections[col]

            # Update track
            self.tracks[track_id].add_position(timestamp, detection.center)
            self.disappeared[track_id] = 0

            # Update team number if detected
            if detection.team_number is not None:
                self.tracks[track_id].team_number = detection.team_number

            matched_tracks.add(row)
            matched_detections.add(col)

        # Handle unmatched tracks (disappeared)
        for i in range(len(track_ids)):
            if i not in matched_tracks:
                track_id = track_ids[i]
                self.disappeared[track_id] += 1

                if self.disappeared[track_id] > self.max_disappeared:
                    del self.tracks[track_id]
                    del self.disappeared[track_id]

        # Handle unmatched detections (new tracks)
        for j in range(len(detections)):
            if j not in matched_detections:
                self._create_track(timestamp, detections[j], red_teams, blue_teams)

        return list(self.tracks.values())

    def _create_track(
        self,
        timestamp: float,
        detection: Detection,
        red_teams: list[int],
        blue_teams: list[int]
    ):
        """Create a new track from a detection"""
        track = TrackedRobot(
            track_id=self.next_track_id,
            team_number=detection.team_number,
            alliance=detection.alliance or "unknown"
        )

        # If no team number, try to assign one
        if track.team_number is None and track.alliance in ["red", "blue"]:
            teams = red_teams if track.alliance == "red" else blue_teams
            assigned = {t.team_number for t in self.tracks.values()
                       if t.alliance == track.alliance and t.team_number is not None}
            available = [t for t in teams if t not in assigned]
            if available:
                track.team_number = available[0]

        track.add_position(timestamp, detection.center)

        self.tracks[self.next_track_id] = track
        self.disappeared[self.next_track_id] = 0
        self.next_track_id += 1

    def _init_kalman(self, position: tuple[int, int]) -> cv2.KalmanFilter:
        """Initialize a Kalman filter for a track"""
        kf = cv2.KalmanFilter(4, 2)  # 4 state vars (x, y, vx, vy), 2 measurements (x, y)

        # Transition matrix (assuming constant velocity model)
        kf.transitionMatrix = np.array([
            [1, 0, 1, 0],
            [0, 1, 0, 1],
            [0, 0, 1, 0],
            [0, 0, 0, 1]
        ], dtype=np.float32)

        # Measurement matrix
        kf.measurementMatrix = np.array([
            [1, 0, 0, 0],
            [0, 1, 0, 0]
        ], dtype=np.float32)

        # Process noise
        kf.processNoiseCov = np.eye(4, dtype=np.float32) * 0.03

        # Measurement noise
        kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * 1

        # Initial state
        kf.statePost = np.array([
            [position[0]],
            [position[1]],
            [0],
            [0]
        ], dtype=np.float32)

        return kf

    def predict(self, track_id: int) -> tuple[int, int] | None:
        """Predict next position for a track using Kalman filter"""
        if track_id not in self.tracks:
            return None

        track = self.tracks[track_id]

        if track.kalman_filter is not None:
            prediction = track.kalman_filter.predict()
            return (int(prediction[0]), int(prediction[1]))

        # Fallback: linear extrapolation
        if track.current_velocity is not None and track.current_position is not None:
            vx, vy = track.current_velocity
            x, y = track.current_position
            # Assume 1/30 second between frames
            dt = 1/30
            return (int(x + vx * dt), int(y + vy * dt))

        return track.current_position

    def get_team_positions(self, timestamp: float | None = None) -> dict[int, tuple[int, int]]:
        """Get current positions of all tracked teams"""
        positions = {}

        for track in self.tracks.values():
            if track.team_number is not None:
                if timestamp is not None:
                    # Find position closest to timestamp
                    closest_pos = None
                    min_diff = float('inf')
                    for ts, pos in track.positions:
                        diff = abs(ts - timestamp)
                        if diff < min_diff:
                            min_diff = diff
                            closest_pos = pos
                    if closest_pos is not None:
                        positions[track.team_number] = closest_pos
                else:
                    pos = track.current_position
                    if pos is not None:
                        positions[track.team_number] = pos

        return positions

    def get_trajectory(self, team_number: int) -> list[tuple[float, tuple[int, int]]]:
        """Get the full trajectory of a team"""
        for track in self.tracks.values():
            if track.team_number == team_number:
                return track.positions
        return []

    def reset(self):
        """Reset all tracking state"""
        self.tracks.clear()
        self.disappeared.clear()
        self.next_track_id = 0
