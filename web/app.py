"""Flask web application for RoboScout"""

import os
import json
import threading
from pathlib import Path
from flask import Flask, render_template, request, jsonify, send_file
from flask_cors import CORS

from src.analyzer import MatchAnalyzer, AnalysisProgress
from src.games import SUPPORTED_GAMES
from src.utils import Config


def create_app(config: Config | None = None) -> Flask:
    """Create and configure the Flask application"""

    app = Flask(__name__,
                template_folder='templates',
                static_folder='static')
    CORS(app)

    # Load config
    app.config['ROBO_SCOUT'] = config or Config.from_env()

    # Initialize analyzer (lazily)
    analyzer = None
    analysis_status = {}

    def get_analyzer():
        nonlocal analyzer
        if analyzer is None:
            analyzer = MatchAnalyzer(app.config['ROBO_SCOUT'])
        return analyzer

    @app.route('/')
    def index():
        """Main page with match selection interface"""
        return render_template('index.html',
                             supported_years=list(SUPPORTED_GAMES.keys()))

    @app.route('/api/games')
    def get_games():
        """Get list of supported games"""
        games = []
        for year, game_cls in SUPPORTED_GAMES.items():
            game = game_cls()
            games.append({
                "year": year,
                "name": game.name,
                "field_width": game.field_width,
                "field_height": game.field_height,
            })
        return jsonify(games)

    @app.route('/api/events/<int:year>')
    def get_events(year: int):
        """Get all events for a year"""
        try:
            events = get_analyzer().get_events(year)
            return jsonify([{
                "key": e.key,
                "name": e.name,
                "city": e.city,
                "state_prov": e.state_prov,
                "start_date": e.start_date,
                "end_date": e.end_date,
            } for e in events])
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route('/api/events/<int:year>/search')
    def search_events(year: int):
        """Search events by name"""
        query = request.args.get('q', '')
        try:
            events = get_analyzer().search_events(year, query)
            return jsonify([{
                "key": e.key,
                "name": e.name,
                "city": e.city,
                "state_prov": e.state_prov,
                "start_date": e.start_date,
            } for e in events])
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route('/api/matches/<event_key>')
    def get_matches(event_key: str):
        """Get all matches for an event"""
        try:
            matches = get_analyzer().get_available_matches(event_key)

            # Sort matches by comp level and number
            level_order = {'qm': 0, 'ef': 1, 'qf': 2, 'sf': 3, 'f': 4}
            matches.sort(key=lambda m: (level_order.get(m.comp_level, 5), m.set_number, m.match_number))

            return jsonify([{
                "key": m.key,
                "display_name": m.display_name,
                "comp_level": m.comp_level,
                "match_number": m.match_number,
                "red_teams": m.get_teams("red"),
                "blue_teams": m.get_teams("blue"),
                "has_video": m.get_youtube_id() is not None,
            } for m in matches])
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route('/api/analyze', methods=['POST'])
    def start_analysis():
        """Start analysis of a match"""
        data = request.get_json()
        match_key = data.get('match_key')

        if not match_key:
            return jsonify({"error": "match_key is required"}), 400

        # Check if already analyzing
        if match_key in analysis_status and analysis_status[match_key].get('running'):
            return jsonify({"error": "Analysis already in progress"}), 409

        # Initialize status
        analysis_status[match_key] = {
            "running": True,
            "progress": 0,
            "stage": "starting",
            "message": "Initializing...",
            "error": None,
            "result": None,
        }

        def progress_callback(progress: AnalysisProgress):
            analysis_status[match_key].update({
                "progress": progress.progress,
                "stage": progress.stage,
                "message": progress.message,
                "current_time": progress.current_timestamp,
                "total_duration": progress.total_duration,
            })

        def run_analysis():
            try:
                result = get_analyzer().analyze_match(match_key, progress_callback)
                analysis_status[match_key]["running"] = False
                analysis_status[match_key]["result"] = {
                    "success": result.success,
                    "error": result.error,
                    "stats": result.stats,
                    "output_files": {k: str(v) for k, v in result.output_files.items()},
                    "summary": result.summary.to_dict() if result.summary else None,
                }
            except Exception as e:
                analysis_status[match_key]["running"] = False
                analysis_status[match_key]["error"] = str(e)

        # Run in background thread
        thread = threading.Thread(target=run_analysis)
        thread.start()

        return jsonify({"status": "started", "match_key": match_key})

    @app.route('/api/status/<match_key>')
    def get_status(match_key: str):
        """Get analysis status for a match"""
        if match_key not in analysis_status:
            return jsonify({"error": "No analysis found"}), 404
        return jsonify(analysis_status[match_key])

    @app.route('/api/results/<match_key>')
    def get_results(match_key: str):
        """Get analysis results for a match"""
        if match_key not in analysis_status:
            return jsonify({"error": "No analysis found"}), 404

        status = analysis_status[match_key]
        if status.get('running'):
            return jsonify({"error": "Analysis still in progress"}), 202

        if status.get('error'):
            return jsonify({"error": status['error']}), 500

        return jsonify(status.get('result', {}))

    @app.route('/api/download/<match_key>/<file_type>')
    def download_file(match_key: str, file_type: str):
        """Download an output file"""
        if match_key not in analysis_status:
            return jsonify({"error": "No analysis found"}), 404

        result = analysis_status[match_key].get('result', {})
        output_files = result.get('output_files', {})

        if file_type not in output_files:
            return jsonify({"error": f"File type '{file_type}' not found"}), 404

        file_path = Path(output_files[file_type])
        if not file_path.exists():
            return jsonify({"error": "File not found on disk"}), 404

        return send_file(file_path, as_attachment=True)

    @app.route('/api/health')
    def health():
        """Health check endpoint"""
        return jsonify({"status": "ok"})

    return app


# Create default app instance
app = create_app()


if __name__ == '__main__':
    config = Config.from_env()
    app = create_app(config)
    app.run(host=config.host, port=config.port, debug=config.debug)
