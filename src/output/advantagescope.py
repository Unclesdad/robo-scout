"""AdvantageScope-compatible log file writer

AdvantageScope supports multiple log formats:
1. WPILog (.wpilog) - Binary format from WPILib
2. CTRE Log (.hoot) - From CTRE Phoenix
3. JSON (.json) - Simple JSON array of states

We implement a JSON-based format that AdvantageScope can import,
along with a custom WPILog-compatible binary format.
"""

import json
import struct
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from ..games.base import RobotState, MatchState, ScoringAction, RobotStrategy


@dataclass
class LogEntry:
    """A single entry in the log file"""
    timestamp: float  # seconds from match start
    data: dict[str, Any]


class AdvantagescopeWriter:
    """
    Writes match analysis data in AdvantageScope-compatible format.

    Outputs include:
    - Robot positions (x, y, heading) for all 6 robots
    - Robot strategies
    - Scoring events
    - Match period indicators
    """

    # Data types for WPILog format
    TYPE_DOUBLE = 1
    TYPE_INT64 = 2
    TYPE_STRING = 4
    TYPE_DOUBLE_ARRAY = 17
    TYPE_STRING_ARRAY = 20

    def __init__(self, match_key: str, output_dir: str | Path):
        """
        Initialize the writer.

        Args:
            match_key: TBA match key (e.g., "2024casj_qm1")
            output_dir: Directory to write output files
        """
        self.match_key = match_key
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.entries: list[LogEntry] = []
        self.metadata: dict[str, Any] = {
            "match_key": match_key,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "source": "RoboScout",
            "version": "0.1.0",
        }

    def add_match_state(self, state: MatchState):
        """Add a match state to the log"""
        data = {
            "timestamp": state.timestamp,
            "period": state.period,
            "red_score": state.red_score,
            "blue_score": state.blue_score,
            "robots": {}
        }

        for robot in state.robots:
            team_key = f"robot_{robot.team_number}"
            data["robots"][team_key] = {
                "team_number": robot.team_number,
                "alliance": robot.alliance,
                "x": robot.x,
                "y": robot.y,
                "heading": robot.heading,
                "strategy": robot.strategy.value,
                "has_game_piece": robot.has_game_piece,
                "confidence": robot.confidence,
            }

        self.entries.append(LogEntry(timestamp=state.timestamp, data=data))

    def add_scoring_action(self, action: ScoringAction):
        """Add a scoring action to the log"""
        data = {
            "event_type": "scoring",
            "action": {
                "team_number": action.team_number,
                "alliance": action.alliance,
                "action_type": action.action_type,
                "points": action.points,
                "auto": action.auto,
                "position": action.position,
            }
        }

        self.entries.append(LogEntry(timestamp=action.timestamp, data=data))

    def set_metadata(self, key: str, value: Any):
        """Set metadata for the log"""
        self.metadata[key] = value

    def write_json(self, filename: str | None = None) -> Path:
        """
        Write the log in JSON format.

        This format is easily readable and can be imported into AdvantageScope.

        Returns:
            Path to the written file
        """
        if filename is None:
            filename = f"{self.match_key}_log.json"

        output_path = self.output_dir / filename

        output = {
            "metadata": self.metadata,
            "entries": [
                {
                    "timestamp": entry.timestamp,
                    **entry.data
                }
                for entry in sorted(self.entries, key=lambda e: e.timestamp)
            ]
        }

        with open(output_path, 'w') as f:
            json.dump(output, f, indent=2, default=str)

        return output_path

    def write_advantagescope_json(self, filename: str | None = None) -> Path:
        """
        Write in AdvantageScope's native JSON format.

        AdvantageScope expects a specific structure for its JSON logs.

        Returns:
            Path to the written file
        """
        if filename is None:
            filename = f"{self.match_key}_advantagescope.json"

        output_path = self.output_dir / filename

        # AdvantageScope JSON format
        # Each field is a separate array with timestamps
        fields: dict[str, dict] = {}

        # Create field entries for each robot
        for entry in sorted(self.entries, key=lambda e: e.timestamp):
            ts_micros = int(entry.timestamp * 1_000_000)  # Convert to microseconds

            # Match period
            if "period" in entry.data:
                self._add_field_entry(fields, "/Match/Period", ts_micros, entry.data["period"])
                self._add_field_entry(fields, "/Match/RedScore", ts_micros, entry.data.get("red_score", 0))
                self._add_field_entry(fields, "/Match/BlueScore", ts_micros, entry.data.get("blue_score", 0))

            # Robot data
            if "robots" in entry.data:
                for team_key, robot_data in entry.data["robots"].items():
                    team_num = robot_data["team_number"]
                    alliance = robot_data["alliance"].title()
                    prefix = f"/Scout/{alliance}/{team_num}"

                    self._add_field_entry(fields, f"{prefix}/X", ts_micros, robot_data["x"])
                    self._add_field_entry(fields, f"{prefix}/Y", ts_micros, robot_data["y"])
                    if robot_data["heading"] is not None:
                        self._add_field_entry(fields, f"{prefix}/Heading", ts_micros, robot_data["heading"])
                    self._add_field_entry(fields, f"{prefix}/Strategy", ts_micros, robot_data["strategy"])
                    self._add_field_entry(fields, f"{prefix}/HasGamePiece", ts_micros, robot_data["has_game_piece"])

            # Scoring events
            if entry.data.get("event_type") == "scoring":
                action = entry.data["action"]
                prefix = f"/Scoring/{action['alliance'].title()}"
                self._add_field_entry(fields, f"{prefix}/LastScore/Team", ts_micros, action["team_number"])
                self._add_field_entry(fields, f"{prefix}/LastScore/Type", ts_micros, action["action_type"])
                self._add_field_entry(fields, f"{prefix}/LastScore/Points", ts_micros, action["points"])

        output = {
            "metadata": {
                "version": "RoboScout/1.0",
                "match": self.match_key,
            },
            "fields": fields
        }

        with open(output_path, 'w') as f:
            json.dump(output, f, indent=2)

        return output_path

    def _add_field_entry(self, fields: dict, path: str, timestamp: int, value: Any):
        """Helper to add a field entry"""
        if path not in fields:
            fields[path] = {
                "type": self._get_type_name(value),
                "timestamps": [],
                "values": []
            }
        fields[path]["timestamps"].append(timestamp)
        fields[path]["values"].append(value)

    def _get_type_name(self, value: Any) -> str:
        """Get AdvantageScope type name for a value"""
        if isinstance(value, bool):
            return "boolean"
        elif isinstance(value, int):
            return "int64"
        elif isinstance(value, float):
            return "double"
        elif isinstance(value, str):
            return "string"
        elif isinstance(value, (list, tuple)):
            if len(value) > 0:
                if isinstance(value[0], float):
                    return "double[]"
                elif isinstance(value[0], str):
                    return "string[]"
            return "double[]"
        return "string"

    def write_wpilog(self, filename: str | None = None) -> Path:
        """
        Write in WPILog binary format.

        WPILog is the native format used by WPILib and is well-supported
        by AdvantageScope.

        Returns:
            Path to the written file
        """
        if filename is None:
            filename = f"{self.match_key}.wpilog"

        output_path = self.output_dir / filename

        with open(output_path, 'wb') as f:
            # Write header
            f.write(b'WPILOG')  # Magic number
            f.write(struct.pack('<H', 1))  # Version 1.0
            f.write(struct.pack('<H', 0))  # Reserved

            # Write metadata as first record
            metadata_str = json.dumps(self.metadata)
            self._write_record(f, 0, 0, 0, metadata_str.encode('utf-8'))

            # Track entry IDs for each field path
            entry_ids: dict[str, int] = {}
            next_entry_id = 1

            # Process all entries
            for entry in sorted(self.entries, key=lambda e: e.timestamp):
                ts_micros = int(entry.timestamp * 1_000_000)

                # Write each field
                for field_path, field_value in self._flatten_entry(entry.data):
                    if field_path not in entry_ids:
                        # Register new entry
                        entry_id = next_entry_id
                        next_entry_id += 1
                        entry_ids[field_path] = entry_id

                        # Write start record
                        type_name = self._get_type_name(field_value)
                        start_data = self._encode_start_record(entry_id, field_path, type_name)
                        self._write_record(f, 0, ts_micros, entry_id, start_data)

                    # Write data record
                    entry_id = entry_ids[field_path]
                    data = self._encode_value(field_value)
                    self._write_record(f, 1, ts_micros, entry_id, data)

        return output_path

    def _flatten_entry(self, data: dict, prefix: str = "") -> list[tuple[str, Any]]:
        """Flatten nested dict into list of (path, value) pairs"""
        result = []
        for key, value in data.items():
            path = f"{prefix}/{key}" if prefix else f"/{key}"
            if isinstance(value, dict):
                result.extend(self._flatten_entry(value, path))
            else:
                result.append((path, value))
        return result

    def _write_record(self, f, record_type: int, timestamp: int, entry_id: int, data: bytes):
        """Write a WPILog record"""
        # Record header: length (4), entry_id (4), timestamp (8), type (1)
        header = struct.pack('<IIIQ', len(data) + 17, entry_id, record_type, timestamp)
        f.write(header)
        f.write(data)

    def _encode_start_record(self, entry_id: int, name: str, type_name: str) -> bytes:
        """Encode a start record payload"""
        name_bytes = name.encode('utf-8')
        type_bytes = type_name.encode('utf-8')
        return struct.pack('<I', len(name_bytes)) + name_bytes + struct.pack('<I', len(type_bytes)) + type_bytes

    def _encode_value(self, value: Any) -> bytes:
        """Encode a value for WPILog"""
        if isinstance(value, bool):
            return struct.pack('<?', value)
        elif isinstance(value, int):
            return struct.pack('<q', value)
        elif isinstance(value, float):
            return struct.pack('<d', value)
        elif isinstance(value, str):
            data = value.encode('utf-8')
            return struct.pack('<I', len(data)) + data
        elif isinstance(value, (list, tuple)):
            if len(value) == 0:
                return struct.pack('<I', 0)
            result = struct.pack('<I', len(value))
            for v in value:
                result += self._encode_value(v)
            return result
        return b''

    def write_all(self) -> dict[str, Path]:
        """Write all output formats"""
        return {
            "json": self.write_json(),
            "advantagescope_json": self.write_advantagescope_json(),
            "wpilog": self.write_wpilog(),
        }


class Pose2d:
    """Helper class for 2D poses compatible with AdvantageScope visualization"""

    def __init__(self, x: float, y: float, rotation: float = 0.0):
        self.x = x
        self.y = y
        self.rotation = rotation  # radians

    def to_array(self) -> list[float]:
        """Convert to array format for AdvantageScope"""
        return [self.x, self.y, self.rotation]

    @classmethod
    def from_robot_state(cls, state: RobotState) -> "Pose2d":
        """Create from a RobotState"""
        import math
        rotation = math.radians(state.heading) if state.heading else 0.0
        return cls(state.x, state.y, rotation)
