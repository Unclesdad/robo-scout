// RoboScout Frontend Application

class RoboScout {
    constructor() {
        this.selectedYear = null;
        this.selectedEvent = null;
        this.selectedMatch = null;
        this.events = [];
        this.matches = [];
        this.analysisInterval = null;

        this.init();
    }

    init() {
        // Year selection
        document.querySelectorAll('.year-btn').forEach(btn => {
            btn.addEventListener('click', () => this.selectYear(parseInt(btn.dataset.year)));
        });

        // Event search
        const eventSearch = document.getElementById('event-search');
        eventSearch.addEventListener('input', (e) => this.filterEvents(e.target.value));

        // Match filters
        document.querySelectorAll('.filter-btn').forEach(btn => {
            btn.addEventListener('click', () => this.filterMatches(btn.dataset.level));
        });

        // Start analysis button
        document.getElementById('start-analysis').addEventListener('click', () => this.startAnalysis());
    }

    async selectYear(year) {
        this.selectedYear = year;

        // Update UI
        document.querySelectorAll('.year-btn').forEach(btn => {
            btn.classList.toggle('active', parseInt(btn.dataset.year) === year);
        });

        // Show game info
        const gameInfo = document.getElementById('game-info');
        const games = await this.fetchApi('/api/games');
        const game = games.find(g => g.year === year);
        if (game) {
            gameInfo.innerHTML = `
                <h3>${game.name} (${game.year})</h3>
                <p>Field: ${game.field_width.toFixed(2)}m x ${game.field_height.toFixed(2)}m</p>
            `;
            gameInfo.classList.remove('hidden');
        }

        // Load events
        await this.loadEvents(year);

        // Show event section
        document.getElementById('event-selection').classList.remove('hidden');
        document.getElementById('match-selection').classList.add('hidden');
        document.getElementById('analysis-section').classList.add('hidden');
        document.getElementById('results-section').classList.add('hidden');
    }

    async loadEvents(year) {
        const eventsList = document.getElementById('events-list');
        eventsList.innerHTML = '<div class="list-item">Loading events...</div>';

        try {
            this.events = await this.fetchApi(`/api/events/${year}`);
            this.renderEvents(this.events);
        } catch (error) {
            eventsList.innerHTML = `<div class="list-item">Error loading events: ${error.message}</div>`;
        }
    }

    renderEvents(events) {
        const eventsList = document.getElementById('events-list');

        if (events.length === 0) {
            eventsList.innerHTML = '<div class="list-item">No events found</div>';
            return;
        }

        eventsList.innerHTML = events.map(event => `
            <div class="list-item" data-key="${event.key}">
                <div class="title">${event.name}</div>
                <div class="subtitle">${event.city || ''}, ${event.state_prov || ''} | ${event.start_date}</div>
            </div>
        `).join('');

        // Add click handlers
        eventsList.querySelectorAll('.list-item').forEach(item => {
            item.addEventListener('click', () => this.selectEvent(item.dataset.key));
        });
    }

    filterEvents(query) {
        const filtered = this.events.filter(e =>
            e.name.toLowerCase().includes(query.toLowerCase()) ||
            (e.city && e.city.toLowerCase().includes(query.toLowerCase()))
        );
        this.renderEvents(filtered);
    }

    async selectEvent(eventKey) {
        this.selectedEvent = this.events.find(e => e.key === eventKey);

        // Update UI
        document.querySelectorAll('#events-list .list-item').forEach(item => {
            item.classList.toggle('selected', item.dataset.key === eventKey);
        });

        // Load matches
        await this.loadMatches(eventKey);

        // Show match section
        document.getElementById('match-selection').classList.remove('hidden');
        document.getElementById('analysis-section').classList.add('hidden');
        document.getElementById('results-section').classList.add('hidden');
    }

    async loadMatches(eventKey) {
        const matchesList = document.getElementById('matches-list');
        matchesList.innerHTML = '<div class="list-item">Loading matches...</div>';

        try {
            this.matches = await this.fetchApi(`/api/matches/${eventKey}`);
            this.renderMatches(this.matches);
        } catch (error) {
            matchesList.innerHTML = `<div class="list-item">Error loading matches: ${error.message}</div>`;
        }
    }

    renderMatches(matches, levelFilter = 'all') {
        const matchesList = document.getElementById('matches-list');

        let filtered = matches;
        if (levelFilter === 'qm') {
            filtered = matches.filter(m => m.comp_level === 'qm');
        } else if (levelFilter === 'playoff') {
            filtered = matches.filter(m => ['ef', 'qf', 'sf', 'f'].includes(m.comp_level));
        }

        if (filtered.length === 0) {
            matchesList.innerHTML = '<div class="list-item">No matches found</div>';
            return;
        }

        matchesList.innerHTML = filtered.map(match => `
            <div class="list-item match-item ${match.has_video ? '' : 'no-video'}" data-key="${match.key}">
                <div class="match-info">
                    <div class="title">${match.display_name}</div>
                    ${!match.has_video ? '<div class="no-video">No video available</div>' : ''}
                </div>
                <div class="match-teams">
                    <span class="alliance red">${match.red_teams.join(', ')}</span>
                    <span class="alliance blue">${match.blue_teams.join(', ')}</span>
                </div>
            </div>
        `).join('');

        // Add click handlers
        matchesList.querySelectorAll('.list-item').forEach(item => {
            item.addEventListener('click', () => this.selectMatch(item.dataset.key));
        });
    }

    filterMatches(level) {
        // Update filter buttons
        document.querySelectorAll('.filter-btn').forEach(btn => {
            btn.classList.toggle('active', btn.dataset.level === level);
        });

        this.renderMatches(this.matches, level);
    }

    selectMatch(matchKey) {
        this.selectedMatch = this.matches.find(m => m.key === matchKey);

        // Update UI
        document.querySelectorAll('#matches-list .list-item').forEach(item => {
            item.classList.toggle('selected', item.dataset.key === matchKey);
        });

        // Show analysis section
        const analysisSection = document.getElementById('analysis-section');
        analysisSection.classList.remove('hidden');

        const matchInfo = document.getElementById('selected-match-info');
        matchInfo.innerHTML = `
            <h3>${this.selectedMatch.display_name}</h3>
            <p><strong>Event:</strong> ${this.selectedEvent.name}</p>
            <div class="match-teams">
                <span class="alliance red">Red: ${this.selectedMatch.red_teams.join(', ')}</span>
                <span class="alliance blue">Blue: ${this.selectedMatch.blue_teams.join(', ')}</span>
            </div>
            ${!this.selectedMatch.has_video ?
                '<p class="no-video">Warning: No video available for this match</p>' : ''}
        `;

        // Enable/disable start button
        document.getElementById('start-analysis').disabled = !this.selectedMatch.has_video;

        // Hide results
        document.getElementById('results-section').classList.add('hidden');
        document.getElementById('progress-container').classList.add('hidden');
    }

    async startAnalysis() {
        if (!this.selectedMatch) return;

        const startBtn = document.getElementById('start-analysis');
        startBtn.disabled = true;
        startBtn.textContent = 'Starting...';

        const progressContainer = document.getElementById('progress-container');
        progressContainer.classList.remove('hidden');

        try {
            await this.fetchApi('/api/analyze', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ match_key: this.selectedMatch.key })
            });

            // Start polling for status
            this.pollAnalysisStatus();

        } catch (error) {
            this.showError(`Failed to start analysis: ${error.message}`);
            startBtn.disabled = false;
            startBtn.textContent = 'Start Analysis';
        }
    }

    pollAnalysisStatus() {
        this.analysisInterval = setInterval(async () => {
            try {
                const status = await this.fetchApi(`/api/status/${this.selectedMatch.key}`);

                // Update progress
                const progressFill = document.getElementById('progress-fill');
                const progressMessage = document.getElementById('progress-message');

                progressFill.style.width = `${status.progress * 100}%`;
                progressMessage.textContent = status.message;

                // Check if complete
                if (!status.running) {
                    clearInterval(this.analysisInterval);

                    if (status.error) {
                        this.showError(status.error);
                    } else {
                        this.showResults(status.result);
                    }

                    document.getElementById('start-analysis').disabled = false;
                    document.getElementById('start-analysis').textContent = 'Start Analysis';
                }

            } catch (error) {
                clearInterval(this.analysisInterval);
                this.showError(`Status check failed: ${error.message}`);
            }
        }, 1000);
    }

    showResults(result) {
        const resultsSection = document.getElementById('results-section');
        resultsSection.classList.remove('hidden');

        const summaryDiv = document.getElementById('results-summary');
        const downloadDiv = document.getElementById('download-buttons');

        if (result.summary) {
            const summary = result.summary;
            summaryDiv.innerHTML = `
                <div class="result-card">
                    <h3>Match Results</h3>
                    <div class="score-display">
                        <span class="red">${summary.red_alliance.total_points}</span>
                        <span>-</span>
                        <span class="blue">${summary.blue_alliance.total_points}</span>
                    </div>
                    <p style="text-align: center; color: ${summary.winner === 'red' ? 'var(--red-alliance)' : 'var(--blue-alliance)'}">
                        Winner: ${summary.winner.toUpperCase()}
                    </p>
                </div>

                <div class="result-card">
                    <h3>Analysis Statistics</h3>
                    <div class="stats-grid">
                        <div class="stat-item">
                            <div class="value">${result.stats.frames_processed}</div>
                            <div class="label">Frames Analyzed</div>
                        </div>
                        <div class="stat-item">
                            <div class="value">${result.stats.scoring_events}</div>
                            <div class="label">Scoring Events</div>
                        </div>
                        <div class="stat-item">
                            <div class="value">${(result.stats.analysis_quality * 100).toFixed(0)}%</div>
                            <div class="label">Analysis Quality</div>
                        </div>
                    </div>
                </div>
            `;
        }

        // Download buttons
        const fileTypes = [
            { key: 'excel', label: 'Excel Spreadsheet', icon: '📊' },
            { key: 'json', label: 'JSON Log', icon: '📄' },
            { key: 'advantagescope_json', label: 'AdvantageScope', icon: '🔬' },
            { key: 'wpilog', label: 'WPILog', icon: '📁' },
            { key: 'report', label: 'Text Report', icon: '📝' }
        ];

        downloadDiv.innerHTML = fileTypes
            .filter(ft => result.output_files[ft.key])
            .map(ft => `
                <a href="/api/download/${this.selectedMatch.key}/${ft.key}"
                   class="download-btn">
                    ${ft.icon} ${ft.label}
                </a>
            `).join('');
    }

    showError(message) {
        const resultsSection = document.getElementById('results-section');
        resultsSection.classList.remove('hidden');

        const summaryDiv = document.getElementById('results-summary');
        summaryDiv.innerHTML = `
            <div class="result-card" style="background: #ffebee;">
                <h3 style="color: var(--danger-color);">Analysis Failed</h3>
                <p>${message}</p>
            </div>
        `;

        document.getElementById('download-buttons').innerHTML = '';
    }

    async fetchApi(url, options = {}) {
        const response = await fetch(url, options);
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || 'Request failed');
        }

        return data;
    }
}

// Initialize app
document.addEventListener('DOMContentLoaded', () => {
    window.roboScout = new RoboScout();
});
