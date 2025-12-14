#!/usr/bin/env python3
"""
RoboScout - Automatic FRC Match Scouting using CV and AI

Main entry point for the application.
"""

import argparse
import sys
from pathlib import Path


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="RoboScout - Automatic FRC Match Scouting",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  robo-scout serve                    Start the web interface
  robo-scout analyze 2024casj_qm1    Analyze a specific match
  robo-scout events 2024             List events for a year
  robo-scout matches 2024casj        List matches for an event
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # Serve command
    serve_parser = subparsers.add_parser('serve', help='Start the web server')
    serve_parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
    serve_parser.add_argument('--port', type=int, default=5000, help='Port to listen on')
    serve_parser.add_argument('--debug', action='store_true', help='Enable debug mode')

    # Analyze command
    analyze_parser = subparsers.add_parser('analyze', help='Analyze a match')
    analyze_parser.add_argument('match_key', help='TBA match key (e.g., 2024casj_qm1)')
    analyze_parser.add_argument('--output', '-o', help='Output directory')
    analyze_parser.add_argument('--format', choices=['all', 'json', 'excel', 'wpilog'],
                               default='all', help='Output format')

    # Events command
    events_parser = subparsers.add_parser('events', help='List events for a year')
    events_parser.add_argument('year', type=int, help='Competition year')
    events_parser.add_argument('--search', '-s', help='Search query')

    # Matches command
    matches_parser = subparsers.add_parser('matches', help='List matches for an event')
    matches_parser.add_argument('event_key', help='TBA event key (e.g., 2024casj)')

    args = parser.parse_args()

    if args.command == 'serve':
        run_server(args)
    elif args.command == 'analyze':
        run_analyze(args)
    elif args.command == 'events':
        run_events(args)
    elif args.command == 'matches':
        run_matches(args)
    else:
        parser.print_help()
        sys.exit(1)


def run_server(args):
    """Run the web server"""
    from web.app import create_app
    from src.utils import Config

    config = Config.from_env()
    config.host = args.host
    config.port = args.port
    config.debug = args.debug

    app = create_app(config)
    print(f"Starting RoboScout server at http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port, debug=args.debug)


def run_analyze(args):
    """Run match analysis from CLI"""
    from src.analyzer import MatchAnalyzer, AnalysisProgress
    from src.utils import Config

    config = Config.from_env()
    if args.output:
        config.output_dir = Path(args.output)

    analyzer = MatchAnalyzer(config)

    print(f"Analyzing match: {args.match_key}")
    print("-" * 50)

    def progress_callback(progress: AnalysisProgress):
        bar_width = 30
        filled = int(bar_width * progress.progress)
        bar = "█" * filled + "░" * (bar_width - filled)
        print(f"\r[{bar}] {progress.progress*100:.0f}% - {progress.message}", end="", flush=True)

    result = analyzer.analyze_match(args.match_key, progress_callback)
    print()  # New line after progress bar

    if result.success:
        print("\nAnalysis complete!")
        print(f"\nResults:")
        if result.summary:
            print(f"  Red Alliance: {result.summary.red_alliance.total_points} points")
            print(f"  Blue Alliance: {result.summary.blue_alliance.total_points} points")
            print(f"  Winner: {result.summary.winner}")

        print(f"\nOutput files:")
        for name, path in result.output_files.items():
            print(f"  {name}: {path}")

        print(f"\nStatistics:")
        for key, value in result.stats.items():
            print(f"  {key}: {value}")
    else:
        print(f"\nAnalysis failed: {result.error}")
        sys.exit(1)


def run_events(args):
    """List events for a year"""
    from src.api import TBAClient

    client = TBAClient()

    if args.search:
        events = client.search_events(args.year, args.search)
    else:
        events = client.get_events_by_year(args.year)

    print(f"Events for {args.year}:")
    print("-" * 60)

    for event in sorted(events, key=lambda e: e.start_date):
        location = f"{event.city}, {event.state_prov}" if event.city else "TBD"
        print(f"  {event.key:20} {event.name[:35]:35} {location}")


def run_matches(args):
    """List matches for an event"""
    from src.api import TBAClient

    client = TBAClient()
    matches = client.get_event_matches(args.event_key)

    # Sort matches
    level_order = {'qm': 0, 'ef': 1, 'qf': 2, 'sf': 3, 'f': 4}
    matches.sort(key=lambda m: (level_order.get(m.comp_level, 5), m.set_number, m.match_number))

    print(f"Matches for {args.event_key}:")
    print("-" * 80)

    for match in matches:
        red = ", ".join(str(t) for t in match.get_teams("red"))
        blue = ", ".join(str(t) for t in match.get_teams("blue"))
        video = "✓" if match.get_youtube_id() else " "
        print(f"  [{video}] {match.key:25} {match.display_name:20} Red: {red:15} Blue: {blue}")


if __name__ == "__main__":
    main()
