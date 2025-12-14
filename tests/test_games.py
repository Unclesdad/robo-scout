"""Tests for game configurations"""

import pytest
from src.games import get_game, SUPPORTED_GAMES
from src.games.base import RobotState, MatchState, RobotStrategy


class TestGameConfigurations:
    """Test game configuration classes"""

    def test_supported_games(self):
        """Test that supported games are available"""
        assert 2024 in SUPPORTED_GAMES
        assert 2025 in SUPPORTED_GAMES

    def test_get_game_2024(self):
        """Test getting 2024 game config"""
        game = get_game(2024)
        assert game.year == 2024
        assert game.name == "Crescendo"

    def test_get_game_2025(self):
        """Test getting 2025 game config"""
        game = get_game(2025)
        assert game.year == 2025
        assert game.name == "Reefscape"

    def test_invalid_year(self):
        """Test that invalid years raise error"""
        with pytest.raises(ValueError):
            get_game(2020)


class TestCrescendo2024:
    """Tests for 2024 Crescendo game"""

    @pytest.fixture
    def game(self):
        return get_game(2024)

    def test_field_dimensions(self, game):
        """Test field dimensions"""
        assert game.field_width > 0
        assert game.field_height > 0
        assert game.field_width == pytest.approx(16.54, abs=0.1)

    def test_match_periods(self, game):
        """Test match period detection"""
        assert game.get_period(5) == "auto"
        assert game.get_period(20) == "teleop"
        assert game.get_period(140) == "endgame"

    def test_is_auto(self, game):
        """Test autonomous detection"""
        assert game.is_auto(0) is True
        assert game.is_auto(14) is True
        assert game.is_auto(16) is False

    def test_scoring_types(self, game):
        """Test scoring type definitions"""
        assert "speaker" in game.scoring_types
        assert "amp" in game.scoring_types
        assert game.scoring_types["speaker"]["auto"] == 5
        assert game.scoring_types["speaker"]["teleop"] == 2

    def test_zones(self, game):
        """Test zone definitions"""
        zones = game.zones
        assert len(zones) > 0

        # Check for required zones
        zone_names = [z.name for z in zones]
        assert "blue_speaker" in zone_names
        assert "red_speaker" in zone_names

    def test_scoring_zones(self, game):
        """Test getting scoring zones"""
        red_zones = game.get_scoring_zones("red")
        blue_zones = game.get_scoring_zones("blue")

        assert len(red_zones) > 0
        assert len(blue_zones) > 0

        for zone in red_zones:
            assert zone.alliance == "red"

    def test_strategy_classification(self, game):
        """Test strategy classification"""
        # Create a robot in blue's wing area
        robot = RobotState(
            timestamp=30.0,
            team_number=254,
            alliance="red",
            x=3.0,  # In blue territory
            y=4.0,
        )

        match_state = MatchState(timestamp=30.0, robots=[robot])
        strategy = game.classify_strategy(robot, match_state)

        # Should be defense since red robot in blue territory
        assert strategy == RobotStrategy.DEFENSE


class TestReefscape2025:
    """Tests for 2025 Reefscape game"""

    @pytest.fixture
    def game(self):
        return get_game(2025)

    def test_field_dimensions(self, game):
        """Test field dimensions"""
        assert game.field_width > 0
        assert game.field_height > 0

    def test_scoring_types(self, game):
        """Test coral scoring levels"""
        assert "coral_l1" in game.scoring_types
        assert "coral_l2" in game.scoring_types
        assert "coral_l3" in game.scoring_types
        assert "coral_l4" in game.scoring_types

        # Higher levels should be worth more
        assert game.scoring_types["coral_l4"]["teleop"] > game.scoring_types["coral_l1"]["teleop"]

    def test_reef_levels(self, game):
        """Test reef level information"""
        levels = game.get_reef_levels()
        assert "L1" in levels
        assert "L4" in levels
        assert levels["L4"]["height"] > levels["L1"]["height"]

    def test_zones(self, game):
        """Test zone definitions"""
        zones = game.zones
        zone_names = [z.name for z in zones]

        assert "blue_reef" in zone_names
        assert "red_reef" in zone_names
        assert "blue_barge" in zone_names


class TestFieldZone:
    """Tests for FieldZone class"""

    def test_contains(self):
        """Test point containment"""
        from src.games.base import FieldZone

        zone = FieldZone(
            name="test",
            x_min=0, x_max=5,
            y_min=0, y_max=5
        )

        assert zone.contains(2.5, 2.5) is True
        assert zone.contains(0, 0) is True
        assert zone.contains(5, 5) is True
        assert zone.contains(6, 3) is False
        assert zone.contains(-1, 3) is False
