# RoboScout

Automatic FRC match scouting using Computer Vision and AI.

RoboScout analyzes match videos from FIRST Robotics Competition events to automatically track robot positions, detect scoring events, and classify robot strategies - providing detailed scouting data without manual observation.

## Features

- **Automatic Robot Tracking**: Uses computer vision to detect and track all 6 robots throughout the match
- **Position Logging**: Records robot positions at 5Hz (every 200ms) for detailed trajectory analysis
- **Scoring Detection**: Detects scoring events and attributes them to specific robots
- **Strategy Classification**: Classifies robot behavior as scoring, defense, climb, intake, or transit
- **Multiple Output Formats**:
  - AdvantageScope-compatible logs (JSON and WPILog)
  - Excel spreadsheets with detailed statistics
  - JSON summaries for programmatic analysis
  - Human-readable text reports

## Supported Games

- **2024 Crescendo**: Speaker, Amp, Trap scoring; Stage climbing
- **2025 Reefscape**: Coral placement (L1-L4), Algae processing, Barge climbing

## Installation

### Prerequisites

- Python 3.10 or higher
- FFmpeg (for video processing)
- A Blue Alliance API key (get one at https://www.thebluealliance.com/account)

### Setup

1. Clone the repository:
```bash
git clone https://github.com/yourusername/robo-scout.git
cd robo-scout
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Set your TBA API key:
```bash
export TBA_API_KEY="your_api_key_here"
```

## Usage

### Web Interface

Start the web server:
```bash
python -m src.main serve
```

Then open http://localhost:5000 in your browser. The interface allows you to:
1. Select a game year (2024 or 2025)
2. Search and select a competition
3. Choose a match to analyze
4. Start analysis and download results

### Command Line

**Analyze a match:**
```bash
python -m src.main analyze 2024casj_qm1
```

**List events for a year:**
```bash
python -m src.main events 2024
python -m src.main events 2024 --search "Silicon"
```

**List matches for an event:**
```bash
python -m src.main matches 2024casj
```

## Output Files

### AdvantageScope Log (JSON/WPILog)

Load these files in [AdvantageScope](https://github.com/Mechanical-Advantage/AdvantageScope) to visualize:
- Robot positions on a 2D field map
- Robot trajectories over time
- Strategy changes throughout the match
- Scoring events

### Excel Spreadsheet

Contains multiple sheets:
- **Summary**: Overall match results
- **Scoring Breakdown**: Points by type (auto/teleop)
- **Robot Performance**: Per-robot statistics
- **Timeline**: Chronological event log
- **Positions**: Raw position data

### JSON Summary

Structured data for programmatic analysis:
```json
{
  "match_key": "2024casj_qm1",
  "winner": "blue",
  "red_alliance": {
    "total_points": 45,
    "teams": [...]
  },
  "blue_alliance": {
    "total_points": 52,
    "teams": [...]
  }
}
```

## Architecture

```
robo-scout/
├── src/
│   ├── api/           # TBA and video fetching
│   ├── cv/            # Computer vision modules
│   │   ├── detector.py    # Robot detection (YOLO)
│   │   ├── tracker.py     # Multi-object tracking
│   │   ├── field_mapper.py # Coordinate transformation
│   │   └── scoring_detector.py # Score event detection
│   ├── games/         # Game configurations
│   │   ├── crescendo_2024.py
│   │   └── reefscape_2025.py
│   ├── output/        # Output generators
│   └── analyzer.py    # Main analysis pipeline
└── web/               # Web interface
```

## Configuration

Environment variables:
- `TBA_API_KEY`: The Blue Alliance API key (required)
- `ROBO_SCOUT_OUTPUT_DIR`: Output directory (default: ./output)
- `ROBO_SCOUT_CACHE_DIR`: Video cache directory (default: ./cache)
- `ROBO_SCOUT_FRAME_INTERVAL`: Analysis interval in seconds (default: 0.2)
- `ROBO_SCOUT_NO_GPU`: Set to disable GPU acceleration

## Limitations

- Video quality and camera angles affect accuracy
- Requires videos from official FIRST broadcasts (via YouTube/TBA)
- Team number assignment relies on tracking and may have errors during chaotic moments
- Scoring detection works best for clear, high-resolution footage

## Future Improvements

- Custom YOLO model trained specifically on FRC robots
- OCR for score overlay reading
- Audio analysis for match start/end detection
- Multi-camera fusion for better tracking
- Real-time streaming analysis

## Contributing

Contributions are welcome! Please feel free to submit issues and pull requests.

## License

MIT License - see LICENSE file for details.

## Acknowledgments

- [The Blue Alliance](https://www.thebluealliance.com/) for match data and video links
- [AdvantageScope](https://github.com/Mechanical-Advantage/AdvantageScope) for visualization inspiration
- [Ultralytics](https://ultralytics.com/) for YOLO implementation
- The entire FRC community for their dedication to scouting
