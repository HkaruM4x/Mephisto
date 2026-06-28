from nicegui import ui

@ui.page('/')
def dashboard_clean():
    ui.add_css('''
        @import url('https://fonts.googleapis.com/css2?family=Share+Tech+Mono&display=swap');

        body, .nicegui-content { background: #000 !important; }

        .status-bar {
            font-family: 'Share Tech Mono', monospace;
            font-size: 11px;
            letter-spacing: 3px;
            color: #00ff00;
            padding: 8px 0;
            border-bottom: 1px solid #00ff00;
            margin-bottom: 32px;
        }

        .title {
            font-family: 'Share Tech Mono', monospace;
            font-size: 28px;
            font-weight: bold;
            letter-spacing: 8px;
            color: #00ff00;
            margin-bottom: 4px;
        }

        .grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 16px;
            width: 100%;
            max-width: 860px;
            margin: 0 auto;
        }

        .panel {
            border: 1px solid #00ff00;
            padding: 24px;
            cursor: pointer;
            background: #000;
            transition: background 0.15s;
        }

        .panel:hover {
            background: #001a00;
        }

        .panel-label {
            font-family: 'Share Tech Mono', monospace;
            font-size: 13px;
            letter-spacing: 3px;
            color: #00ff00;
            margin-bottom: 12px;
            text-transform: uppercase;
        }

        .panel-desc {
            font-family: 'Share Tech Mono', monospace;
            font-size: 11px;
            color: #007700;
            line-height: 1.6;
        }

        .footer {
            font-family: 'Share Tech Mono', monospace;
            font-size: 10px;
            letter-spacing: 2px;
            color: #004400;
            margin-top: 32px;
            text-align: center;
        }
    ''')

    with ui.column().classes('w-full min-h-screen').style('background:#000; padding:24px; box-sizing:border-box; align-items:center;'):

        ui.label('MEPHISTO').classes('title')
        ui.label('MILITARY AI AGENT — LOCAL / AIRGAPPED — ONLINE').classes('status-bar')

        with ui.element('div').classes('grid'):

            with ui.element('div').classes('panel').on('click', lambda: ui.navigate.to('/rag')):
                ui.label('DOCTRINE SEARCH').classes('panel-label')
                ui.label('Retrieve tactics from indexed military doctrine.').classes('panel-desc')

            with ui.element('div').classes('panel').on('click', lambda: ui.navigate.to('/mgrs')):
                ui.label('MGRS CONVERT').classes('panel-label')
                ui.label('Convert between MGRS and lat/lon coordinates.').classes('panel-desc')

            with ui.element('div').classes('panel').on('click', lambda: ui.navigate.to('/pace')):
                ui.label('PACE PLAN').classes('panel-label')
                ui.label('Build a PACE communications plan.').classes('panel-desc')

            with ui.element('div').classes('panel').on('click', lambda: ui.navigate.to('/opord')):
                ui.label('OPORD BUILDER').classes('panel-label')
                ui.label('Generate an operations order from inputs.').classes('panel-desc')

        ui.label('// ALL PROCESSING LOCAL — NO NETWORK REQUIRED //').classes('footer')


ui.run(title='MEPHISTO CLEAN', dark=True, reload=False)