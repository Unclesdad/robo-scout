"""The Blue Alliance API Client"""

import os
import requests
from dataclasses import dataclass
from typing import Any
from functools import lru_cache


TBA_BASE_URL = "https://www.thebluealliance.com/api/v3"


@dataclass
class Team:
    """FRC Team information"""
    team_number: int
    nickname: str
    city: str | None
    state_prov: str | None
    country: str | None

    @classmethod
    def from_api(cls, data: dict) -> "Team":
        return cls(
            team_number=data["team_number"],
            nickname=data.get("nickname", f"Team {data['team_number']}"),
            city=data.get("city"),
            state_prov=data.get("state_prov"),
            country=data.get("country"),
        )


@dataclass
class Event:
    """FRC Event information"""
    key: str
    name: str
    event_code: str
    year: int
    city: str | None
    state_prov: str | None
    country: str | None
    start_date: str
    end_date: str
    event_type: int
    webcasts: list[dict]

    @classmethod
    def from_api(cls, data: dict) -> "Event":
        return cls(
            key=data["key"],
            name=data["name"],
            event_code=data["event_code"],
            year=data["year"],
            city=data.get("city"),
            state_prov=data.get("state_prov"),
            country=data.get("country"),
            start_date=data["start_date"],
            end_date=data["end_date"],
            event_type=data["event_type"],
            webcasts=data.get("webcasts", []),
        )


@dataclass
class Match:
    """FRC Match information"""
    key: str
    comp_level: str  # qm, ef, qf, sf, f
    match_number: int
    set_number: int
    event_key: str
    alliances: dict  # red and blue alliance info
    winning_alliance: str
    time: int | None  # Unix timestamp
    actual_time: int | None
    videos: list[dict]
    score_breakdown: dict | None

    @classmethod
    def from_api(cls, data: dict) -> "Match":
        return cls(
            key=data["key"],
            comp_level=data["comp_level"],
            match_number=data["match_number"],
            set_number=data["set_number"],
            event_key=data["event_key"],
            alliances=data["alliances"],
            winning_alliance=data.get("winning_alliance", ""),
            time=data.get("time"),
            actual_time=data.get("actual_time"),
            videos=data.get("videos", []),
            score_breakdown=data.get("score_breakdown"),
        )

    @property
    def display_name(self) -> str:
        """Human-readable match name"""
        level_names = {
            "qm": "Qualification",
            "ef": "Eighth-Final",
            "qf": "Quarter-Final",
            "sf": "Semi-Final",
            "f": "Final",
        }
        level = level_names.get(self.comp_level, self.comp_level.upper())
        if self.comp_level == "qm":
            return f"{level} {self.match_number}"
        else:
            return f"{level} {self.set_number} Match {self.match_number}"

    def get_teams(self, alliance: str) -> list[int]:
        """Get team numbers for an alliance"""
        if alliance not in self.alliances:
            return []
        team_keys = self.alliances[alliance].get("team_keys", [])
        return [int(key.replace("frc", "")) for key in team_keys]

    def get_youtube_id(self) -> str | None:
        """Get YouTube video ID if available"""
        for video in self.videos:
            if video.get("type") == "youtube":
                return video.get("key")
        return None


class TBAClient:
    """Client for The Blue Alliance API"""

    def __init__(self, api_key: str | None = None):
        """
        Initialize the TBA client.

        Args:
            api_key: TBA API key. If not provided, reads from TBA_API_KEY env var.
        """
        self.api_key = api_key or os.environ.get("TBA_API_KEY", "")
        if not self.api_key:
            print("Warning: No TBA API key provided. Set TBA_API_KEY environment variable.")

        self.session = requests.Session()
        self.session.headers.update({
            "X-TBA-Auth-Key": self.api_key,
            "Accept": "application/json",
        })

    def _get(self, endpoint: str) -> Any:
        """Make a GET request to the TBA API"""
        url = f"{TBA_BASE_URL}{endpoint}"
        response = self.session.get(url)
        response.raise_for_status()
        return response.json()

    @lru_cache(maxsize=100)
    def get_events_by_year(self, year: int) -> list[Event]:
        """Get all events for a given year"""
        data = self._get(f"/events/{year}")
        return [Event.from_api(e) for e in data]

    @lru_cache(maxsize=100)
    def get_event(self, event_key: str) -> Event:
        """Get event details"""
        data = self._get(f"/event/{event_key}")
        return Event.from_api(data)

    @lru_cache(maxsize=500)
    def get_event_matches(self, event_key: str) -> list[Match]:
        """Get all matches for an event"""
        data = self._get(f"/event/{event_key}/matches")
        return [Match.from_api(m) for m in data]

    @lru_cache(maxsize=1000)
    def get_match(self, match_key: str) -> Match:
        """Get match details"""
        data = self._get(f"/match/{match_key}")
        return Match.from_api(data)

    @lru_cache(maxsize=500)
    def get_team(self, team_key: str) -> Team:
        """Get team details"""
        data = self._get(f"/team/{team_key}")
        return Team.from_api(data)

    def get_team_by_number(self, team_number: int) -> Team:
        """Get team by team number"""
        return self.get_team(f"frc{team_number}")

    @lru_cache(maxsize=100)
    def get_event_teams(self, event_key: str) -> list[Team]:
        """Get all teams at an event"""
        data = self._get(f"/event/{event_key}/teams")
        return [Team.from_api(t) for t in data]

    def get_regional_events(self, year: int) -> list[Event]:
        """Get regional events for a year (type 0)"""
        events = self.get_events_by_year(year)
        return [e for e in events if e.event_type == 0]

    def get_district_events(self, year: int) -> list[Event]:
        """Get district events for a year (types 1, 2, 5)"""
        events = self.get_events_by_year(year)
        return [e for e in events if e.event_type in [1, 2, 5]]

    def get_championship_events(self, year: int) -> list[Event]:
        """Get championship events for a year (types 3, 4)"""
        events = self.get_events_by_year(year)
        return [e for e in events if e.event_type in [3, 4]]

    def search_events(self, year: int, query: str) -> list[Event]:
        """Search events by name"""
        events = self.get_events_by_year(year)
        query_lower = query.lower()
        return [e for e in events if query_lower in e.name.lower()]

    def get_match_video_url(self, match: Match) -> str | None:
        """Get YouTube URL for a match video"""
        youtube_id = match.get_youtube_id()
        if youtube_id:
            return f"https://www.youtube.com/watch?v={youtube_id}"
        return None

    def get_score_breakdown(self, match: Match, alliance: str) -> dict | None:
        """Get detailed score breakdown for an alliance"""
        if match.score_breakdown is None:
            return None
        return match.score_breakdown.get(alliance)
