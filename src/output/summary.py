"""Match summary generation"""

import json
from dataclasses import dataclass, field, asdict
from typing import Any
from collections import defaultdict

from ..games.base import GameConfig, ScoringAction, RobotState, MatchState, RobotStrategy


@dataclass
class TeamSummary:
    """Summary statistics for a single team"""
    team_number: int
    alliance: str
    total_points: int = 0
    auto_points: int = 0
    teleop_points: int = 0
    scoring_actions: list[dict] = field(default_factory=list)
    strategy_distribution: dict[str, float] = field(default_factory=dict)
    avg_position: tuple[float, float] | None = None
    distance_traveled: float = 0.0


@dataclass
class AllianceSummary:
    """Summary statistics for an alliance"""
    alliance: str
    total_points: int = 0
    auto_points: int = 0
    teleop_points: int = 0
    scoring_by_type: dict[str, int] = field(default_factory=dict)
    teams: list[TeamSummary] = field(default_factory=list)


@dataclass
class MatchSummary:
    """Complete match summary with all statistics"""
    match_key: str
    game_year: int
    game_name: str
    red_alliance: AllianceSummary = field(default_factory=lambda: AllianceSummary(alliance="red"))
    blue_alliance: AllianceSummary = field(default_factory=lambda: AllianceSummary(alliance="blue"))
    winner: str = ""
    duration: float = 0.0
    analysis_quality: float = 0.0  # 0-1, confidence in analysis

    @classmethod
    def generate(
        cls,
        match_key: str,
        game: GameConfig,
        scoring_actions: list[ScoringAction],
        match_states: list[MatchState],
        red_teams: list[int],
        blue_teams: list[int]
    ) -> "MatchSummary":
        """
        Generate a complete match summary from analysis data.

        Args:
            match_key: TBA match key
            game: Game configuration
            scoring_actions: List of detected scoring actions
            match_states: List of match states at each timestamp
            red_teams: Red alliance team numbers
            blue_teams: Blue alliance team numbers

        Returns:
            Complete MatchSummary object
        """
        summary = cls(
            match_key=match_key,
            game_year=game.year,
            game_name=game.name
        )

        # Initialize team summaries
        team_summaries: dict[int, TeamSummary] = {}
        for team in red_teams:
            team_summaries[team] = TeamSummary(team_number=team, alliance="red")
        for team in blue_teams:
            team_summaries[team] = TeamSummary(team_number=team, alliance="blue")

        # Process scoring actions
        for action in scoring_actions:
            team = action.team_number
            alliance = action.alliance

            if team in team_summaries:
                ts = team_summaries[team]
                ts.total_points += action.points
                if action.auto:
                    ts.auto_points += action.points
                else:
                    ts.teleop_points += action.points
                ts.scoring_actions.append({
                    "timestamp": action.timestamp,
                    "type": action.action_type,
                    "points": action.points,
                    "auto": action.auto,
                })

            # Alliance totals
            alliance_summary = summary.red_alliance if alliance == "red" else summary.blue_alliance
            alliance_summary.total_points += action.points
            if action.auto:
                alliance_summary.auto_points += action.points
            else:
                alliance_summary.teleop_points += action.points

            if action.action_type not in alliance_summary.scoring_by_type:
                alliance_summary.scoring_by_type[action.action_type] = 0
            alliance_summary.scoring_by_type[action.action_type] += action.points

        # Process match states for strategy and position analysis
        strategy_counts: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        position_sums: dict[int, tuple[float, float, int]] = {}
        prev_positions: dict[int, tuple[float, float]] = {}
        distances: dict[int, float] = defaultdict(float)

        for state in match_states:
            for robot in state.robots:
                team = robot.team_number
                if team not in team_summaries:
                    continue

                # Strategy tracking
                strategy_counts[team][robot.strategy.value] += 1

                # Position tracking
                if team not in position_sums:
                    position_sums[team] = (0.0, 0.0, 0)
                px, py, n = position_sums[team]
                position_sums[team] = (px + robot.x, py + robot.y, n + 1)

                # Distance traveled
                if team in prev_positions:
                    px, py = prev_positions[team]
                    dist = ((robot.x - px)**2 + (robot.y - py)**2)**0.5
                    distances[team] += dist
                prev_positions[team] = (robot.x, robot.y)

        # Calculate final team statistics
        for team, ts in team_summaries.items():
            # Strategy distribution
            total_strategy_samples = sum(strategy_counts[team].values())
            if total_strategy_samples > 0:
                ts.strategy_distribution = {
                    strategy: round(count / total_strategy_samples, 3)
                    for strategy, count in strategy_counts[team].items()
                }

            # Average position
            if team in position_sums:
                px, py, n = position_sums[team]
                if n > 0:
                    ts.avg_position = (round(px / n, 2), round(py / n, 2))

            # Distance traveled
            ts.distance_traveled = round(distances.get(team, 0), 2)

        # Assign teams to alliances
        for team in red_teams:
            if team in team_summaries:
                summary.red_alliance.teams.append(team_summaries[team])
        for team in blue_teams:
            if team in team_summaries:
                summary.blue_alliance.teams.append(team_summaries[team])

        # Determine winner
        if summary.red_alliance.total_points > summary.blue_alliance.total_points:
            summary.winner = "red"
        elif summary.blue_alliance.total_points > summary.red_alliance.total_points:
            summary.winner = "blue"
        else:
            summary.winner = "tie"

        # Calculate match duration
        if match_states:
            summary.duration = max(s.timestamp for s in match_states)

        # Calculate analysis quality based on data density
        expected_samples = game.match_duration / 0.2  # 5 samples per second
        actual_samples = len(match_states)
        summary.analysis_quality = min(1.0, actual_samples / expected_samples)

        return summary

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        return {
            "match_key": self.match_key,
            "game": {
                "year": self.game_year,
                "name": self.game_name,
            },
            "winner": self.winner,
            "duration": self.duration,
            "analysis_quality": self.analysis_quality,
            "red_alliance": self._alliance_to_dict(self.red_alliance),
            "blue_alliance": self._alliance_to_dict(self.blue_alliance),
        }

    def _alliance_to_dict(self, alliance: AllianceSummary) -> dict:
        """Convert alliance summary to dict"""
        return {
            "total_points": alliance.total_points,
            "auto_points": alliance.auto_points,
            "teleop_points": alliance.teleop_points,
            "scoring_by_type": alliance.scoring_by_type,
            "teams": [self._team_to_dict(t) for t in alliance.teams],
        }

    def _team_to_dict(self, team: TeamSummary) -> dict:
        """Convert team summary to dict"""
        return {
            "team_number": team.team_number,
            "total_points": team.total_points,
            "auto_points": team.auto_points,
            "teleop_points": team.teleop_points,
            "scoring_actions": team.scoring_actions,
            "strategy_distribution": team.strategy_distribution,
            "avg_position": team.avg_position,
            "distance_traveled": team.distance_traveled,
        }

    def to_json(self, indent: int = 2) -> str:
        """Convert to JSON string"""
        return json.dumps(self.to_dict(), indent=indent)

    def get_report(self) -> str:
        """Generate a human-readable text report"""
        lines = [
            f"Match Summary: {self.match_key}",
            f"Game: {self.game_year} {self.game_name}",
            "=" * 50,
            "",
            f"Final Score: Red {self.red_alliance.total_points} - Blue {self.blue_alliance.total_points}",
            f"Winner: {self.winner.title()}",
            f"Match Duration: {self.duration:.1f}s",
            f"Analysis Quality: {self.analysis_quality:.0%}",
            "",
            "=" * 50,
            "RED ALLIANCE",
            "=" * 50,
        ]

        # Red alliance details
        lines.extend(self._format_alliance_report(self.red_alliance))

        lines.extend([
            "",
            "=" * 50,
            "BLUE ALLIANCE",
            "=" * 50,
        ])

        # Blue alliance details
        lines.extend(self._format_alliance_report(self.blue_alliance))

        return "\n".join(lines)

    def _format_alliance_report(self, alliance: AllianceSummary) -> list[str]:
        """Format alliance section of report"""
        lines = [
            f"Total: {alliance.total_points} pts (Auto: {alliance.auto_points}, Teleop: {alliance.teleop_points})",
            "",
            "Scoring Breakdown:",
        ]

        for score_type, points in sorted(alliance.scoring_by_type.items()):
            lines.append(f"  {score_type}: {points} pts")

        lines.append("")
        lines.append("Team Performance:")

        for team in alliance.teams:
            lines.extend([
                f"",
                f"  Team {team.team_number}:",
                f"    Points: {team.total_points} (Auto: {team.auto_points}, Teleop: {team.teleop_points})",
                f"    Scoring Actions: {len(team.scoring_actions)}",
                f"    Distance Traveled: {team.distance_traveled:.1f}m",
            ])

            if team.strategy_distribution:
                strat_str = ", ".join(
                    f"{s}: {v:.0%}" for s, v in team.strategy_distribution.items()
                )
                lines.append(f"    Strategy: {strat_str}")

            if team.avg_position:
                lines.append(f"    Avg Position: ({team.avg_position[0]:.1f}, {team.avg_position[1]:.1f})")

        return lines
