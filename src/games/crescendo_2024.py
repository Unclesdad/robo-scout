"""2024 FRC Game: Crescendo Configuration"""

from typing import Any
from .base import (
    GameConfig,
    FieldZone,
    ScoringAction,
    RobotState,
    MatchState,
    RobotStrategy,
)


class Crescendo2024(GameConfig):
    """
    2024 FRC Game: Crescendo

    Game pieces: Notes (orange rings)
    Scoring locations:
    - Speaker: High goal, requires shooting
    - Amp: Low goal near alliance wall
    - Trap: Located on the stage during endgame

    Stage/Climbing:
    - Three chain locations per alliance
    - Robots can climb chains during endgame
    - Harmony bonus for multiple robots on same chain
    """

    @property
    def year(self) -> int:
        return 2024

    @property
    def name(self) -> str:
        return "Crescendo"

    @property
    def field_width(self) -> float:
        return 16.54  # meters (54.27 feet)

    @property
    def field_height(self) -> float:
        return 8.21  # meters (26.94 feet)

    @property
    def auto_duration(self) -> float:
        return 15.0  # seconds

    @property
    def teleop_duration(self) -> float:
        return 135.0  # seconds (2:15)

    @property
    def endgame_start(self) -> float:
        return 135.0  # 15 auto + 120 teleop = 135, last 15 seconds is endgame

    @property
    def match_duration(self) -> float:
        return 150.0  # Total match time

    @property
    def scoring_types(self) -> dict[str, dict[str, int]]:
        return {
            "speaker": {"auto": 5, "teleop": 2},
            "speaker_amplified": {"auto": 5, "teleop": 5},  # When amp is activated
            "amp": {"auto": 2, "teleop": 1},
            "trap": {"auto": 0, "teleop": 5},  # Endgame only
            "park": {"auto": 0, "teleop": 1},
            "onstage": {"auto": 0, "teleop": 3},
            "onstage_spotlit": {"auto": 0, "teleop": 4},  # With spotlight
            "harmony": {"auto": 0, "teleop": 2},  # Per additional robot
            "leave": {"auto": 2, "teleop": 0},  # Crossing auto line
        }

    @property
    def zones(self) -> list[FieldZone]:
        """Define field zones for Crescendo 2024"""
        zones = []

        # Field is mirrored, blue on left (x=0), red on right
        field_w = self.field_width
        field_h = self.field_height

        # Blue alliance zones (left side)
        zones.append(FieldZone(
            name="blue_speaker",
            x_min=0, x_max=2.5,
            y_min=field_h/2 - 1.5, y_max=field_h/2 + 1.5,
            alliance="blue",
            zone_type="speaker"
        ))
        zones.append(FieldZone(
            name="blue_amp",
            x_min=0, x_max=1.5,
            y_min=field_h - 1.5, y_max=field_h,
            alliance="blue",
            zone_type="amp"
        ))
        zones.append(FieldZone(
            name="blue_stage",
            x_min=3.5, x_max=6.5,
            y_min=field_h/2 - 2, y_max=field_h/2 + 2,
            alliance="blue",
            zone_type="stage"
        ))
        zones.append(FieldZone(
            name="blue_source",
            x_min=field_w - 3, x_max=field_w,
            y_min=0, y_max=2.5,
            alliance="blue",
            zone_type="source"
        ))
        zones.append(FieldZone(
            name="blue_wing",
            x_min=0, x_max=5.87,
            y_min=0, y_max=field_h,
            alliance="blue",
            zone_type="wing"
        ))

        # Red alliance zones (right side, mirrored)
        zones.append(FieldZone(
            name="red_speaker",
            x_min=field_w - 2.5, x_max=field_w,
            y_min=field_h/2 - 1.5, y_max=field_h/2 + 1.5,
            alliance="red",
            zone_type="speaker"
        ))
        zones.append(FieldZone(
            name="red_amp",
            x_min=field_w - 1.5, x_max=field_w,
            y_min=field_h - 1.5, y_max=field_h,
            alliance="red",
            zone_type="amp"
        ))
        zones.append(FieldZone(
            name="red_stage",
            x_min=field_w - 6.5, x_max=field_w - 3.5,
            y_min=field_h/2 - 2, y_max=field_h/2 + 2,
            alliance="red",
            zone_type="stage"
        ))
        zones.append(FieldZone(
            name="red_source",
            x_min=0, x_max=3,
            y_min=0, y_max=2.5,
            alliance="red",
            zone_type="source"
        ))
        zones.append(FieldZone(
            name="red_wing",
            x_min=field_w - 5.87, x_max=field_w,
            y_min=0, y_max=field_h,
            alliance="red",
            zone_type="wing"
        ))

        # Center line / neutral zones
        zones.append(FieldZone(
            name="center_notes",
            x_min=field_w/2 - 1, x_max=field_w/2 + 1,
            y_min=0, y_max=field_h,
            alliance=None,
            zone_type="notes"
        ))

        return zones

    def get_scoring_zones(self, alliance: str) -> list[FieldZone]:
        """Get scoring zones for an alliance"""
        return [z for z in self.zones if z.alliance == alliance and z.zone_type in ["speaker", "amp"]]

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

        For Crescendo, we look for:
        - Notes entering the speaker (high velocity object detection)
        - Notes placed in amp
        - Trap scoring during endgame
        """
        actions = []
        is_auto = self.is_auto(curr_state.timestamp)

        # Compare robot states to detect potential scoring
        for robot in curr_state.robots:
            prev_robot = next(
                (r for r in prev_state.robots if r.team_number == robot.team_number),
                None
            )
            if prev_robot is None:
                continue

            # Check if robot was near scoring zone and released game piece
            if prev_robot.has_game_piece and not robot.has_game_piece:
                # Determine what type of score based on location
                zone = self.get_zone_at_position(robot.x, robot.y)
                if zone and zone.alliance == robot.alliance:
                    if zone.zone_type == "speaker":
                        action_type = "speaker"
                        points = self.scoring_types["speaker"]["auto" if is_auto else "teleop"]
                    elif zone.zone_type == "amp":
                        action_type = "amp"
                        points = self.scoring_types["amp"]["auto" if is_auto else "teleop"]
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

        # Check if robot is in opponent's wing (defense)
        opponent_alliance = "red" if robot.alliance == "blue" else "blue"
        opponent_wing = next(
            (z for z in self.zones if z.alliance == opponent_alliance and z.zone_type == "wing"),
            None
        )
        if opponent_wing and opponent_wing.contains(robot.x, robot.y):
            # Robot is in opponent's territory
            return RobotStrategy.DEFENSE

        # Check for climbing during endgame
        if period == "endgame":
            stage_zone = next(
                (z for z in self.zones if z.alliance == robot.alliance and z.zone_type == "stage"),
                None
            )
            if stage_zone and stage_zone.contains(robot.x, robot.y):
                return RobotStrategy.CLIMB

        # Check if at source (intake)
        source_zone = next(
            (z for z in self.zones if z.alliance == robot.alliance and z.zone_type == "source"),
            None
        )
        if source_zone and source_zone.contains(robot.x, robot.y):
            return RobotStrategy.INTAKE

        # Check if at scoring location
        scoring_zones = self.get_scoring_zones(robot.alliance)
        for zone in scoring_zones:
            if zone.contains(robot.x, robot.y):
                return RobotStrategy.SCORING

        # Default to transit
        return RobotStrategy.TRANSIT

    def get_auto_line_position(self, alliance: str) -> float:
        """Get the auto line X position for an alliance"""
        # Auto line is approximately 3 meters from alliance wall
        if alliance == "blue":
            return 3.0
        else:
            return self.field_width - 3.0

    def get_note_positions(self) -> list[tuple[float, float]]:
        """Get starting positions of notes on the field"""
        field_h = self.field_height
        field_w = self.field_width

        # 3 notes near each alliance's wing + 5 center notes
        positions = []

        # Blue wing notes
        positions.extend([
            (2.9, field_h - 1.0),
            (2.9, field_h/2),
            (2.9, 1.0),
        ])

        # Red wing notes
        positions.extend([
            (field_w - 2.9, field_h - 1.0),
            (field_w - 2.9, field_h/2),
            (field_w - 2.9, 1.0),
        ])

        # Center line notes (5 notes evenly spaced)
        center_x = field_w / 2
        for i in range(5):
            y = 0.5 + (i * (field_h - 1) / 4)
            positions.append((center_x, y))

        return positions
