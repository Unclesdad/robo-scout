"""Spreadsheet output generator for match statistics"""

import pandas as pd
from pathlib import Path
from typing import Any
from collections import defaultdict

from ..games.base import GameConfig, ScoringAction, RobotState, MatchState


class SpreadsheetWriter:
    """
    Generates spreadsheet reports for match analysis.

    Creates multiple sheets:
    1. Summary - Overall match summary
    2. Scoring Breakdown - Points by type and period
    3. Robot Performance - Per-robot statistics
    4. Timeline - Chronological event log
    5. Positions - Robot position data (for advanced analysis)
    """

    def __init__(self, match_key: str, game: GameConfig, output_dir: str | Path):
        """
        Initialize the spreadsheet writer.

        Args:
            match_key: TBA match key
            game: Game configuration
            output_dir: Directory for output files
        """
        self.match_key = match_key
        self.game = game
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Data storage
        self.scoring_actions: list[ScoringAction] = []
        self.match_states: list[MatchState] = []
        self.team_info: dict[int, dict] = {}  # team_number -> {alliance, ...}

    def set_teams(
        self,
        red_teams: list[int],
        blue_teams: list[int],
        team_names: dict[int, str] | None = None
    ):
        """Set team information"""
        for team in red_teams:
            self.team_info[team] = {
                "alliance": "red",
                "name": team_names.get(team, f"Team {team}") if team_names else f"Team {team}"
            }
        for team in blue_teams:
            self.team_info[team] = {
                "alliance": "blue",
                "name": team_names.get(team, f"Team {team}") if team_names else f"Team {team}"
            }

    def add_scoring_action(self, action: ScoringAction):
        """Add a scoring action"""
        self.scoring_actions.append(action)

    def add_match_state(self, state: MatchState):
        """Add a match state"""
        self.match_states.append(state)

    def _generate_summary(self) -> pd.DataFrame:
        """Generate match summary dataframe"""
        # Calculate totals
        red_score = sum(a.points for a in self.scoring_actions if a.alliance == "red")
        blue_score = sum(a.points for a in self.scoring_actions if a.alliance == "blue")

        red_auto = sum(a.points for a in self.scoring_actions if a.alliance == "red" and a.auto)
        blue_auto = sum(a.points for a in self.scoring_actions if a.alliance == "blue" and a.auto)

        red_teleop = red_score - red_auto
        blue_teleop = blue_score - blue_auto

        data = {
            "Metric": [
                "Match Key",
                "Game Year",
                "Game Name",
                "",
                "Red Alliance Score",
                "Red Auto Points",
                "Red Teleop Points",
                "",
                "Blue Alliance Score",
                "Blue Auto Points",
                "Blue Teleop Points",
                "",
                "Winner",
            ],
            "Value": [
                self.match_key,
                self.game.year,
                self.game.name,
                "",
                red_score,
                red_auto,
                red_teleop,
                "",
                blue_score,
                blue_auto,
                blue_teleop,
                "",
                "Red" if red_score > blue_score else "Blue" if blue_score > red_score else "Tie",
            ]
        }

        return pd.DataFrame(data)

    def _generate_scoring_breakdown(self) -> pd.DataFrame:
        """Generate scoring breakdown by type"""
        # Group scoring by type and alliance
        breakdown: dict[str, dict[str, int]] = defaultdict(lambda: {
            "Red Auto": 0,
            "Red Teleop": 0,
            "Red Total": 0,
            "Blue Auto": 0,
            "Blue Teleop": 0,
            "Blue Total": 0,
        })

        for action in self.scoring_actions:
            action_type = action.action_type
            alliance = action.alliance.title()

            if action.auto:
                breakdown[action_type][f"{alliance} Auto"] += action.points
            else:
                breakdown[action_type][f"{alliance} Teleop"] += action.points
            breakdown[action_type][f"{alliance} Total"] += action.points

        # Convert to dataframe
        rows = []
        for action_type, scores in sorted(breakdown.items()):
            row = {"Scoring Type": action_type}
            row.update(scores)
            rows.append(row)

        # Add totals row
        totals = {"Scoring Type": "TOTAL"}
        for col in ["Red Auto", "Red Teleop", "Red Total", "Blue Auto", "Blue Teleop", "Blue Total"]:
            totals[col] = sum(r.get(col, 0) for r in rows)
        rows.append(totals)

        return pd.DataFrame(rows)

    def _generate_robot_performance(self) -> pd.DataFrame:
        """Generate per-robot performance statistics"""
        robot_stats: dict[int, dict] = {}

        for team_num, info in self.team_info.items():
            robot_stats[team_num] = {
                "Team": team_num,
                "Name": info["name"],
                "Alliance": info["alliance"].title(),
                "Total Points": 0,
                "Auto Points": 0,
                "Teleop Points": 0,
                "Scoring Actions": 0,
            }

            # Add game-specific columns
            for score_type in self.game.scoring_types.keys():
                robot_stats[team_num][f"{score_type}_count"] = 0

        # Calculate stats from scoring actions
        for action in self.scoring_actions:
            team = action.team_number
            if team not in robot_stats:
                continue

            robot_stats[team]["Total Points"] += action.points
            robot_stats[team]["Scoring Actions"] += 1

            if action.auto:
                robot_stats[team]["Auto Points"] += action.points
            else:
                robot_stats[team]["Teleop Points"] += action.points

            if f"{action.action_type}_count" in robot_stats[team]:
                robot_stats[team][f"{action.action_type}_count"] += 1

        # Calculate strategy distribution from match states
        for team_num in robot_stats:
            strategy_counts: dict[str, int] = defaultdict(int)
            total_samples = 0

            for state in self.match_states:
                for robot in state.robots:
                    if robot.team_number == team_num:
                        strategy_counts[robot.strategy.value] += 1
                        total_samples += 1

            if total_samples > 0:
                for strategy, count in strategy_counts.items():
                    robot_stats[team_num][f"% {strategy}"] = round(100 * count / total_samples, 1)

        return pd.DataFrame(list(robot_stats.values()))

    def _generate_timeline(self) -> pd.DataFrame:
        """Generate chronological event timeline"""
        events = []

        for action in self.scoring_actions:
            events.append({
                "Timestamp": round(action.timestamp, 2),
                "Period": "Auto" if action.auto else "Teleop",
                "Event Type": "Scoring",
                "Alliance": action.alliance.title(),
                "Team": action.team_number,
                "Details": f"{action.action_type} (+{action.points})",
                "Position X": action.position[0] if action.position else None,
                "Position Y": action.position[1] if action.position else None,
            })

        # Sort by timestamp
        events.sort(key=lambda e: e["Timestamp"])

        return pd.DataFrame(events)

    def _generate_positions(self) -> pd.DataFrame:
        """Generate position data for all robots"""
        rows = []

        for state in self.match_states:
            for robot in state.robots:
                rows.append({
                    "Timestamp": round(state.timestamp, 3),
                    "Period": state.period,
                    "Team": robot.team_number,
                    "Alliance": robot.alliance.title(),
                    "X": round(robot.x, 3),
                    "Y": round(robot.y, 3),
                    "Heading": round(robot.heading, 1) if robot.heading else None,
                    "Strategy": robot.strategy.value,
                    "Has Game Piece": robot.has_game_piece,
                    "Confidence": round(robot.confidence, 2),
                })

        return pd.DataFrame(rows)

    def write_excel(self, filename: str | None = None) -> Path:
        """
        Write all data to an Excel file with multiple sheets.

        Returns:
            Path to the written file
        """
        if filename is None:
            filename = f"{self.match_key}_scouting.xlsx"

        output_path = self.output_dir / filename

        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            # Summary sheet
            summary_df = self._generate_summary()
            summary_df.to_excel(writer, sheet_name='Summary', index=False)

            # Scoring breakdown
            scoring_df = self._generate_scoring_breakdown()
            scoring_df.to_excel(writer, sheet_name='Scoring Breakdown', index=False)

            # Robot performance
            robot_df = self._generate_robot_performance()
            robot_df.to_excel(writer, sheet_name='Robot Performance', index=False)

            # Timeline
            timeline_df = self._generate_timeline()
            timeline_df.to_excel(writer, sheet_name='Timeline', index=False)

            # Positions (can be large)
            if self.match_states:
                positions_df = self._generate_positions()
                positions_df.to_excel(writer, sheet_name='Positions', index=False)

        return output_path

    def write_csv(self, prefix: str | None = None) -> dict[str, Path]:
        """
        Write data to multiple CSV files.

        Returns:
            Dict mapping sheet name to file path
        """
        if prefix is None:
            prefix = self.match_key

        paths = {}

        # Summary
        summary_path = self.output_dir / f"{prefix}_summary.csv"
        self._generate_summary().to_csv(summary_path, index=False)
        paths["summary"] = summary_path

        # Scoring breakdown
        scoring_path = self.output_dir / f"{prefix}_scoring.csv"
        self._generate_scoring_breakdown().to_csv(scoring_path, index=False)
        paths["scoring"] = scoring_path

        # Robot performance
        robot_path = self.output_dir / f"{prefix}_robots.csv"
        self._generate_robot_performance().to_csv(robot_path, index=False)
        paths["robots"] = robot_path

        # Timeline
        timeline_path = self.output_dir / f"{prefix}_timeline.csv"
        self._generate_timeline().to_csv(timeline_path, index=False)
        paths["timeline"] = timeline_path

        # Positions
        if self.match_states:
            positions_path = self.output_dir / f"{prefix}_positions.csv"
            self._generate_positions().to_csv(positions_path, index=False)
            paths["positions"] = positions_path

        return paths

    def get_quick_stats(self) -> dict[str, Any]:
        """Get quick statistics for display"""
        red_score = sum(a.points for a in self.scoring_actions if a.alliance == "red")
        blue_score = sum(a.points for a in self.scoring_actions if a.alliance == "blue")

        return {
            "match_key": self.match_key,
            "red_score": red_score,
            "blue_score": blue_score,
            "total_scoring_events": len(self.scoring_actions),
            "data_points": len(self.match_states),
        }
