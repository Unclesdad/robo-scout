"""Main match analysis pipeline"""

import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Generator, Callable
import numpy as np

from .games import get_game, GameConfig
from .games.base import RobotState, MatchState, ScoringAction, RobotStrategy
from .api import TBAClient, VideoFetcher
from .api.tba import Match
from .cv import RobotDetector, RobotTracker, FieldMapper, ScoringDetector
from .output import AdvantagescopeWriter, SpreadsheetWriter, MatchSummary
from .utils import Config


@dataclass
class AnalysisProgress:
    """Progress information for analysis"""
    stage: str
    progress: float  # 0-1
    message: str
    current_timestamp: float = 0.0
    total_duration: float = 0.0


@dataclass
class AnalysisResult:
    """Results from match analysis"""
    match_key: str
    success: bool
    error: str | None = None
    summary: MatchSummary | None = None
    output_files: dict[str, Path] = field(default_factory=dict)
    stats: dict = field(default_factory=dict)


class MatchAnalyzer:
    """
    Main analysis pipeline for FRC match videos.

    Coordinates all components:
    1. Fetch match data from TBA
    2. Download match video
    3. Run CV analysis
    4. Generate outputs
    """

    def __init__(self, config: Config | None = None):
        """
        Initialize the analyzer.

        Args:
            config: Application configuration. If None, loads from environment.
        """
        self.config = config or Config.from_env()
        self.config.ensure_dirs()

        # Initialize components
        self.tba = TBAClient(api_key=self.config.tba_api_key)
        self.video_fetcher = VideoFetcher(cache_dir=str(self.config.cache_dir))
        self.detector = RobotDetector(
            model_path=self.config.custom_model_path,
            use_gpu=self.config.use_gpu
        )
        self.field_mapper = FieldMapper()

        # Tracking state
        self.tracker: RobotTracker | None = None
        self.scoring_detector: ScoringDetector | None = None

    def analyze_match(
        self,
        match_key: str,
        progress_callback: Callable[[AnalysisProgress], None] | None = None
    ) -> AnalysisResult:
        """
        Analyze a single match.

        Args:
            match_key: TBA match key (e.g., "2024casj_qm1")
            progress_callback: Optional callback for progress updates

        Returns:
            AnalysisResult with outputs
        """
        def report_progress(stage: str, progress: float, message: str,
                          timestamp: float = 0, duration: float = 0):
            if progress_callback:
                progress_callback(AnalysisProgress(
                    stage=stage,
                    progress=progress,
                    message=message,
                    current_timestamp=timestamp,
                    total_duration=duration
                ))

        try:
            # Parse match key to get year
            year = int(match_key[:4])
            game = get_game(year)

            report_progress("init", 0.0, "Fetching match data...")

            # Get match info from TBA
            match = self.tba.get_match(match_key)
            red_teams = match.get_teams("red")
            blue_teams = match.get_teams("blue")

            report_progress("init", 0.1, f"Match: {match.display_name}")

            # Get video
            video_url = self.tba.get_match_video_url(match)
            if not video_url:
                return AnalysisResult(
                    match_key=match_key,
                    success=False,
                    error="No video available for this match"
                )

            report_progress("download", 0.15, "Downloading match video...")

            # Download video
            youtube_id = match.get_youtube_id()
            video_path = self.video_fetcher.download_youtube(youtube_id)

            report_progress("download", 0.25, "Video downloaded, detecting field boundaries...")

            # Get video info
            video_info = self.video_fetcher.get_video_info(video_path)

            # Detect match boundaries (skip pre/post match footage)
            match_start, match_end = self.video_fetcher.detect_match_boundaries(video_path)

            # Initialize components for this match
            self.tracker = RobotTracker()
            self.scoring_detector = ScoringDetector(game)

            # Try to calibrate field mapper from first frame
            first_frame = self.video_fetcher.extract_frame_at_time(video_path, match_start)
            corners = self.field_mapper.estimate_corners_from_frame(first_frame)
            if corners:
                self.field_mapper.calibrate_from_corners(
                    corners,
                    field_corners=[
                        (0, game.field_height),
                        (game.field_width, game.field_height),
                        (game.field_width, 0),
                        (0, 0),
                    ]
                )
                report_progress("calibrate", 0.3, "Field calibrated successfully")
            else:
                report_progress("calibrate", 0.3, "Could not auto-calibrate field (using defaults)")
                # Use default calibration based on typical broadcast view
                self._default_calibration(video_info, game)

            # Process video frames
            report_progress("analyze", 0.35, "Analyzing video frames...")

            match_states: list[MatchState] = []
            scoring_actions: list[ScoringAction] = []
            prev_frame = None

            match_duration = match_end - match_start
            frame_count = 0
            expected_frames = int(match_duration / self.config.frame_interval)

            for timestamp, frame in self.video_fetcher.extract_frames(
                video_path,
                interval=self.config.frame_interval,
                start_time=match_start,
                end_time=match_end
            ):
                # Adjust timestamp to be relative to match start
                match_timestamp = timestamp - match_start

                # Update progress
                progress = 0.35 + (0.55 * (match_timestamp / match_duration))
                report_progress(
                    "analyze",
                    progress,
                    f"Processing frame at {match_timestamp:.1f}s",
                    timestamp=match_timestamp,
                    duration=match_duration
                )

                # Detect robots
                detections = self.detector.detect_robots(frame, self.config.detection_confidence)

                # Also detect game pieces
                game_pieces = self.detector.detect_game_pieces(frame, game.year)

                # Update tracker
                tracked = self.tracker.update(
                    match_timestamp,
                    detections,
                    red_teams,
                    blue_teams
                )

                # Convert to field coordinates and create robot states
                robot_states = []
                for track in tracked:
                    if track.current_position is None:
                        continue

                    # Convert pixel to field coordinates
                    field_pos = self.field_mapper.pixel_to_field(
                        track.current_position[0],
                        track.current_position[1]
                    )

                    if field_pos is None:
                        continue

                    # Determine if robot has game piece (simplified)
                    has_piece = self._check_has_game_piece(track, game_pieces)

                    robot_state = RobotState(
                        timestamp=match_timestamp,
                        team_number=track.team_number or 0,
                        alliance=track.alliance,
                        x=field_pos.x,
                        y=field_pos.y,
                        heading=None,  # Would need orientation detection
                        has_game_piece=has_piece,
                        confidence=track.confidence
                    )

                    # Classify strategy
                    temp_state = MatchState(timestamp=match_timestamp, robots=[robot_state])
                    robot_state.strategy = game.classify_strategy(robot_state, temp_state)

                    robot_states.append(robot_state)

                # Create match state
                period = game.get_period(match_timestamp)
                match_state = MatchState(
                    timestamp=match_timestamp,
                    robots=robot_states,
                    period=period
                )
                match_states.append(match_state)

                # Detect scoring
                if prev_frame is not None and len(match_states) >= 2:
                    robot_positions = {
                        r.team_number: (r.x, r.y)
                        for r in robot_states
                        if r.team_number > 0
                    }

                    new_scores = self.scoring_detector.detect_game_piece_scoring(
                        prev_frame,
                        frame,
                        match_timestamp,
                        robot_positions
                    )
                    scoring_actions.extend(new_scores)

                prev_frame = frame
                frame_count += 1

            report_progress("output", 0.9, "Generating output files...")

            # Generate outputs
            output_dir = self.config.output_dir / match_key
            output_files = {}

            # AdvantageScope log
            as_writer = AdvantagescopeWriter(match_key, output_dir)
            as_writer.set_metadata("red_teams", red_teams)
            as_writer.set_metadata("blue_teams", blue_teams)
            as_writer.set_metadata("game_year", game.year)
            as_writer.set_metadata("game_name", game.name)

            for state in match_states:
                as_writer.add_match_state(state)
            for action in scoring_actions:
                as_writer.add_scoring_action(action)

            as_files = as_writer.write_all()
            output_files.update(as_files)

            # Spreadsheet
            ss_writer = SpreadsheetWriter(match_key, game, output_dir)
            ss_writer.set_teams(
                red_teams, blue_teams,
                team_names={t.team_number: t.nickname
                           for t in self.tba.get_event_teams(match.event_key)}
            )

            for action in scoring_actions:
                ss_writer.add_scoring_action(action)
            for state in match_states:
                ss_writer.add_match_state(state)

            output_files["excel"] = ss_writer.write_excel()

            # Summary
            summary = MatchSummary.generate(
                match_key=match_key,
                game=game,
                scoring_actions=scoring_actions,
                match_states=match_states,
                red_teams=red_teams,
                blue_teams=blue_teams
            )

            # Save summary JSON
            summary_path = output_dir / f"{match_key}_summary.json"
            with open(summary_path, 'w') as f:
                f.write(summary.to_json())
            output_files["summary"] = summary_path

            # Save text report
            report_path = output_dir / f"{match_key}_report.txt"
            with open(report_path, 'w') as f:
                f.write(summary.get_report())
            output_files["report"] = report_path

            report_progress("complete", 1.0, "Analysis complete!")

            return AnalysisResult(
                match_key=match_key,
                success=True,
                summary=summary,
                output_files=output_files,
                stats={
                    "frames_processed": frame_count,
                    "scoring_events": len(scoring_actions),
                    "match_states": len(match_states),
                    "analysis_quality": summary.analysis_quality,
                }
            )

        except Exception as e:
            import traceback
            return AnalysisResult(
                match_key=match_key,
                success=False,
                error=f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
            )

    def _default_calibration(self, video_info, game: GameConfig):
        """Set up default field calibration for typical broadcast view"""
        # Assume standard broadcast view with field filling most of frame
        w, h = video_info.width, video_info.height

        # Typical FRC broadcast has field with some margin
        margin_x = int(w * 0.05)
        margin_y = int(h * 0.1)

        corners = [
            (margin_x, margin_y),  # Top-left
            (w - margin_x, margin_y),  # Top-right
            (w - margin_x, h - margin_y),  # Bottom-right
            (margin_x, h - margin_y),  # Bottom-left
        ]

        self.field_mapper.calibrate_from_corners(corners)

    def _check_has_game_piece(self, track, game_pieces) -> bool:
        """Check if a tracked robot appears to have a game piece"""
        if track.current_position is None:
            return False

        tx, ty = track.current_position

        # Check if any game piece is near the robot
        for piece in game_pieces:
            px, py = piece.center
            dist = ((tx - px)**2 + (ty - py)**2)**0.5
            if dist < 100:  # Within 100 pixels
                return True

        return False

    def get_available_matches(self, event_key: str) -> list[Match]:
        """Get all matches for an event"""
        return self.tba.get_event_matches(event_key)

    def get_events(self, year: int) -> list:
        """Get all events for a year"""
        return self.tba.get_events_by_year(year)

    def search_events(self, year: int, query: str) -> list:
        """Search events by name"""
        return self.tba.search_events(year, query)
