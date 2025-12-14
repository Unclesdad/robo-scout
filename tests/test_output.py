"""Tests for output generators"""

import json
import tempfile
from pathlib import Path
import pytest

from src.games import get_game
from src.games.base import RobotState, MatchState, ScoringAction, RobotStrategy
from src.output import AdvantagescopeWriter, SpreadsheetWriter, MatchSummary


class TestAdvantagescopeWriter:
    """Tests for AdvantageScope output"""

    @pytest.fixture
    def writer(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield AdvantagescopeWriter("2024test_qm1", tmpdir)

    def test_add_match_state(self, writer):
        """Test adding match states"""
        state = MatchState(
            timestamp=0.0,
            robots=[
                RobotState(
                    timestamp=0.0,
                    team_number=254,
                    alliance="red",
                    x=2.0, y=4.0,
                    strategy=RobotStrategy.SCORING
                )
            ],
            period="auto"
        )
        writer.add_match_state(state)
        assert len(writer.entries) == 1

    def test_add_scoring_action(self, writer):
        """Test adding scoring actions"""
        action = ScoringAction(
            timestamp=5.0,
            team_number=254,
            alliance="red",
            action_type="speaker",
            points=5,
            auto=True
        )
        writer.add_scoring_action(action)
        assert len(writer.entries) == 1

    def test_write_json(self, writer):
        """Test JSON output"""
        state = MatchState(timestamp=0.0, robots=[], period="auto")
        writer.add_match_state(state)

        path = writer.write_json()
        assert path.exists()

        with open(path) as f:
            data = json.load(f)

        assert "metadata" in data
        assert "entries" in data
        assert data["metadata"]["match_key"] == "2024test_qm1"


class TestSpreadsheetWriter:
    """Tests for spreadsheet output"""

    @pytest.fixture
    def writer(self):
        game = get_game(2024)
        with tempfile.TemporaryDirectory() as tmpdir:
            w = SpreadsheetWriter("2024test_qm1", game, tmpdir)
            w.set_teams([254, 1678, 971], [118, 148, 2056])
            yield w

    def test_add_scoring(self, writer):
        """Test adding scoring actions"""
        action = ScoringAction(
            timestamp=5.0,
            team_number=254,
            alliance="red",
            action_type="speaker",
            points=5,
            auto=True
        )
        writer.add_scoring_action(action)
        assert len(writer.scoring_actions) == 1

    def test_quick_stats(self, writer):
        """Test quick statistics"""
        action = ScoringAction(
            timestamp=5.0,
            team_number=254,
            alliance="red",
            action_type="speaker",
            points=5,
            auto=True
        )
        writer.add_scoring_action(action)

        stats = writer.get_quick_stats()
        assert stats["red_score"] == 5
        assert stats["blue_score"] == 0


class TestMatchSummary:
    """Tests for match summary generation"""

    def test_generate_summary(self):
        """Test summary generation"""
        game = get_game(2024)

        scoring_actions = [
            ScoringAction(
                timestamp=5.0, team_number=254, alliance="red",
                action_type="speaker", points=5, auto=True
            ),
            ScoringAction(
                timestamp=30.0, team_number=118, alliance="blue",
                action_type="speaker", points=2, auto=False
            ),
        ]

        match_states = [
            MatchState(
                timestamp=0.0,
                robots=[
                    RobotState(0.0, 254, "red", 1.0, 4.0),
                    RobotState(0.0, 118, "blue", 15.0, 4.0),
                ],
                period="auto"
            )
        ]

        summary = MatchSummary.generate(
            match_key="2024test_qm1",
            game=game,
            scoring_actions=scoring_actions,
            match_states=match_states,
            red_teams=[254, 1678, 971],
            blue_teams=[118, 148, 2056]
        )

        assert summary.match_key == "2024test_qm1"
        assert summary.red_alliance.total_points == 5
        assert summary.blue_alliance.total_points == 2
        assert summary.winner == "red"

    def test_to_json(self):
        """Test JSON serialization"""
        game = get_game(2024)

        summary = MatchSummary.generate(
            match_key="2024test_qm1",
            game=game,
            scoring_actions=[],
            match_states=[],
            red_teams=[254],
            blue_teams=[118]
        )

        json_str = summary.to_json()
        data = json.loads(json_str)

        assert data["match_key"] == "2024test_qm1"
        assert "red_alliance" in data
        assert "blue_alliance" in data

    def test_text_report(self):
        """Test text report generation"""
        game = get_game(2024)

        summary = MatchSummary.generate(
            match_key="2024test_qm1",
            game=game,
            scoring_actions=[],
            match_states=[],
            red_teams=[254],
            blue_teams=[118]
        )

        report = summary.get_report()
        assert "2024test_qm1" in report
        assert "RED ALLIANCE" in report
        assert "BLUE ALLIANCE" in report
