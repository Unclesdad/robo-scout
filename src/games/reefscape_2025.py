"""2025 FRC Game: Reefscape Configuration"""

from typing import Any
from .base import (
    GameConfig,
    FieldZone,
    ScoringAction,
    RobotState,
    MatchState,
    RobotStrategy,
)


class Reefscape2025(GameConfig):
    """
    2025 FRC Game: Reefscape

    Game pieces:
    - Coral (white cylindrical pieces)
    - Algae (green balls)

    Scoring locations:
    - Reef: Multi-level structure with branches for coral placement (L1-L4)
    - Processor: Ground location for algae processing
    - Net: High goal for processed algae
    - Barge: Climbing structure for endgame

    Endgame:
    - Shallow cage (low climb)
    - Deep cage (high climb)
    - Barge parking
    """

    @property
    def year(self) -> int:
        return 2025

    @property
    def name(self) -> str:
        return "Reefscape"

    @property
    def field_width(self) -> float:
        return 17.55  # meters (57.5 feet - slightly larger than 2024)

    @property
    def field_height(self) -> float:
        return 8.05  # meters (26.4 feet)

    @property
    def auto_duration(self) -> float:
        return 15.0  # seconds

    @property
    def teleop_duration(self) -> float:
        return 135.0  # seconds (2:15)

    @property
    def endgame_start(self) -> float:
        return 135.0  # Last 15 seconds

    @property
    def match_duration(self) -> float:
        return 150.0  # Total match time

    @property
    def scoring_types(self) -> dict[str, dict[str, int]]:
        return {
            # Coral scoring on reef levels
            "coral_l1": {"auto": 3, "teleop": 2},     # Trough (lowest)
            "coral_l2": {"auto": 4, "teleop": 3},     # Low branch
            "coral_l3": {"auto": 6, "teleop": 4},     # Mid branch
            "coral_l4": {"auto": 7, "teleop": 5},     # High branch

            # Algae scoring
            "algae_processor": {"auto": 6, "teleop": 6},  # Process algae
            "algae_net": {"auto": 4, "teleop": 4},        # Score in net

            # Autonomous bonuses
            "leave": {"auto": 3, "teleop": 0},  # Cross auto line

            # Endgame/Climbing
            "park": {"auto": 0, "teleop": 2},           # Park in barge zone
            "shallow_cage": {"auto": 0, "teleop": 6},   # Shallow climb
            "deep_cage": {"auto": 0, "teleop": 12},     # Deep climb (hanging)
        }

    @property
    def zones(self) -> list[FieldZone]:
        """Define field zones for Reefscape 2025"""
        zones = []

        field_w = self.field_width
        field_h = self.field_height

        # Blue alliance zones (left side)
        zones.append(FieldZone(
            name="blue_reef",
            x_min=2.5, x_max=5.5,
            y_min=field_h/2 - 2, y_max=field_h/2 + 2,
            alliance="blue",
            zone_type="reef"
        ))
        zones.append(FieldZone(
            name="blue_processor",
            x_min=0, x_max=2.0,
            y_min=0, y_max=2.0,
            alliance="blue",
            zone_type="processor"
        ))
        zones.append(FieldZone(
            name="blue_net",
            x_min=0, x_max=1.5,
            y_min=field_h/2 - 1, y_max=field_h/2 + 1,
            alliance="blue",
            zone_type="net"
        ))
        zones.append(FieldZone(
            name="blue_barge",
            x_min=field_w/2 - 2, x_max=field_w/2 + 2,
            y_min=0, y_max=2.5,
            alliance="blue",
            zone_type="barge"
        ))
        zones.append(FieldZone(
            name="blue_coral_station",
            x_min=0, x_max=2.0,
            y_min=field_h - 2.5, y_max=field_h,
            alliance="blue",
            zone_type="coral_station"
        ))
        zones.append(FieldZone(
            name="blue_territory",
            x_min=0, x_max=field_w/2 - 1,
            y_min=0, y_max=field_h,
            alliance="blue",
            zone_type="territory"
        ))

        # Red alliance zones (right side, mirrored)
        zones.append(FieldZone(
            name="red_reef",
            x_min=field_w - 5.5, x_max=field_w - 2.5,
            y_min=field_h/2 - 2, y_max=field_h/2 + 2,
            alliance="red",
            zone_type="reef"
        ))
        zones.append(FieldZone(
            name="red_processor",
            x_min=field_w - 2.0, x_max=field_w,
            y_min=0, y_max=2.0,
            alliance="red",
            zone_type="processor"
        ))
        zones.append(FieldZone(
            name="red_net",
            x_min=field_w - 1.5, x_max=field_w,
            y_min=field_h/2 - 1, y_max=field_h/2 + 1,
            alliance="red",
            zone_type="net"
        ))
        zones.append(FieldZone(
            name="red_barge",
            x_min=field_w/2 - 2, x_max=field_w/2 + 2,
            y_min=field_h - 2.5, y_max=field_h,
            alliance="red",
            zone_type="barge"
        ))
        zones.append(FieldZone(
            name="red_coral_station",
            x_min=field_w - 2.0, x_max=field_w,
            y_min=field_h - 2.5, y_max=field_h,
            alliance="red",
            zone_type="coral_station"
        ))
        zones.append(FieldZone(
            name="red_territory",
            x_min=field_w/2 + 1, x_max=field_w,
            y_min=0, y_max=field_h,
            alliance="red",
            zone_type="territory"
        ))

        # Neutral zones
        zones.append(FieldZone(
            name="center",
            x_min=field_w/2 - 1, x_max=field_w/2 + 1,
            y_min=2.5, y_max=field_h - 2.5,
            alliance=None,
            zone_type="neutral"
        ))

        return zones

    def get_scoring_zones(self, alliance: str) -> list[FieldZone]:
        """Get scoring zones for an alliance"""
        scoring_types = ["reef", "processor", "net"]
        return [z for z in self.zones if z.alliance == alliance and z.zone_type in scoring_types]

    def get_zone_at_position(self, x: float, y: float, zone_type: str | None = None) -> FieldZone | None:
        """Get the zone at a given position"""
        for zone in self.zones:
            if zone.contains(x, y):
                if zone_type is None or zone.zone_type == zone_type:
                    return zone
        return None

    def detect_scoring(
        self,
        prev_state: MatchState,
        curr_state: MatchState,
        frame: Any
    ) -> list[ScoringAction]:
        """
        Detect scoring actions between two states.

        For Reefscape, we look for:
        - Coral placement on reef levels (L1-L4)
        - Algae processing
        - Net scoring
        """
        actions = []
        is_auto = self.is_auto(curr_state.timestamp)

        for robot in curr_state.robots:
            prev_robot = next(
                (r for r in prev_state.robots if r.team_number == robot.team_number),
                None
            )
            if prev_robot is None:
                continue

            # Check if robot released game piece near scoring zone
            if prev_robot.has_game_piece and not robot.has_game_piece:
                zone = self.get_zone_at_position(robot.x, robot.y)
                if zone and zone.alliance == robot.alliance:
                    if zone.zone_type == "reef":
                        # Determine reef level based on robot height/position
                        # This would require additional CV analysis in practice
                        action_type = "coral_l2"  # Default to L2, CV would refine this
                        points = self.scoring_types[action_type]["auto" if is_auto else "teleop"]
                    elif zone.zone_type == "processor":
                        action_type = "algae_processor"
                        points = self.scoring_types[action_type]["auto" if is_auto else "teleop"]
                    elif zone.zone_type == "net":
                        action_type = "algae_net"
                        points = self.scoring_types[action_type]["auto" if is_auto else "teleop"]
                    else:
                        continue

                    actions.append(ScoringAction(
                        timestamp=curr_state.timestamp,
                        team_number=robot.team_number,
                        alliance=robot.alliance,
                        action_type=action_type,
                        points=points,
                        auto=is_auto,
                        position=(robot.x, robot.y)
                    ))

        return actions

    def classify_strategy(self, robot: RobotState, match_state: MatchState) -> RobotStrategy:
        """Classify a robot's current strategy based on position and movement"""
        period = self.get_period(match_state.timestamp)

        # Check if robot is in opponent's territory (defense)
        opponent_alliance = "red" if robot.alliance == "blue" else "blue"
        opponent_territory = next(
            (z for z in self.zones if z.alliance == opponent_alliance and z.zone_type == "territory"),
            None
        )
        if opponent_territory and opponent_territory.contains(robot.x, robot.y):
            return RobotStrategy.DEFENSE

        # Check for climbing during endgame
        if period == "endgame":
            barge_zone = next(
                (z for z in self.zones if z.alliance == robot.alliance and z.zone_type == "barge"),
                None
            )
            if barge_zone and barge_zone.contains(robot.x, robot.y):
                return RobotStrategy.CLIMB

        # Check if at coral station (intake)
        coral_station = next(
            (z for z in self.zones if z.alliance == robot.alliance and z.zone_type == "coral_station"),
            None
        )
        if coral_station and coral_station.contains(robot.x, robot.y):
            return RobotStrategy.INTAKE

        # Check if at scoring location
        scoring_zones = self.get_scoring_zones(robot.alliance)
        for zone in scoring_zones:
            if zone.contains(robot.x, robot.y):
                return RobotStrategy.SCORING

        return RobotStrategy.TRANSIT

    def get_reef_levels(self) -> dict[str, dict]:
        """Get information about reef levels"""
        return {
            "L1": {
                "name": "Trough",
                "height": 0.3,  # meters from ground
                "points_auto": 3,
                "points_teleop": 2,
            },
            "L2": {
                "name": "Low Branch",
                "height": 0.6,
                "points_auto": 4,
                "points_teleop": 3,
            },
            "L3": {
                "name": "Mid Branch",
                "height": 0.9,
                "points_auto": 6,
                "points_teleop": 4,
            },
            "L4": {
                "name": "High Branch",
                "height": 1.2,
                "points_auto": 7,
                "points_teleop": 5,
            },
        }

    def get_starting_game_piece_positions(self) -> dict[str, list[tuple[float, float]]]:
        """Get starting positions of game pieces"""
        field_w = self.field_width
        field_h = self.field_height

        return {
            "coral": [
                # Pre-staged coral positions would be defined here
            ],
            "algae": [
                # Starting algae positions (on reef)
                (4.0, field_h/2 - 1),
                (4.0, field_h/2),
                (4.0, field_h/2 + 1),
                (field_w - 4.0, field_h/2 - 1),
                (field_w - 4.0, field_h/2),
                (field_w - 4.0, field_h/2 + 1),
            ]
        }
