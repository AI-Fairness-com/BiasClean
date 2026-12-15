#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BiasClean v3.0 Web Server
=========================
Minimal Flask server to serve the HTML interface and process BiasClean pipeline.

Usage:
    python biasclean_server.py

Then open: http://localhost:5010
"""

from flask import Flask, Response, render_template, request, jsonify, send_file, send_from_directory
from werkzeug.utils import secure_filename
import os
import sys
import json
import mimetypes
import shutil
import threading
import uuid
from datetime import datetime, timedelta
import logging
import traceback

# Import the BiasClean pipeline.
# NOTE: this must match the actual pipeline filename sitting alongside
# this server file. As of v3.10.1 that file is
# biasclean_v3_5_1_terminal.py (the name is a historical artifact from
# early versioning, not a "3.5.1" release) -- this import previously
# pointed at 'biasclean_v3_terminal', a name that does not match any
# pipeline file this project has actually shipped, meaning this server
# (last touched when the pipeline was v3 -> v3.5.1) may never have been
# runnable against the real pipeline in its current form. If the
# pipeline file is ever renamed, this import must be updated to match --
# a silent ModuleNotFoundError here means requests will fail at import
# time before this server even starts.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from biasclean_v3_5_1_terminal import UniversalBiasClean, smart_read_csv, __version__ as PIPELINE_VERSION
import biasclean_v3_5_1_terminal as _pipeline_module
import pandas as pd

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB max file size
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['RESULTS_FOLDER'] = 'biasclean_results'
# R23 (15 Dec 2026): results never downloaded are deleted this long after the run
app.config['RESULTS_MAX_AGE'] = timedelta(minutes=60)

# Create necessary directories
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['RESULTS_FOLDER'], exist_ok=True)

# The pipeline (biasclean_v3_5_1_terminal.py, _save_results and
# generate_report) writes its three output files to a single hardcoded
# path -- "biasclean_results/corrected_dataset.csv", "biasclean_results/
# audit_trail.json", "biasclean_results/report.pdf" -- with no run-specific
# naming and no configurable output directory. That's fine for a single
# local user, but this server runs multiple gunicorn threads: two
# concurrent /analyze requests would each write to the same three paths,
# so one run's files could silently overwrite another's before either
# user has downloaded them. Rather than modify the pipeline itself (its
# current file-writing behavior is exactly what Phase 5/6 validated),
# this lock serializes the write-then-relocate step below so only one
# request at a time can be inside the pipeline's shared output folder.
_pipeline_lock = threading.Lock()
PIPELINE_OUTPUT_DIR = "biasclean_results"
RESULT_FILES = ('corrected_dataset.csv', 'audit_trail.json', 'report.pdf')


# R23 (15 Dec 2026): a run's folder is named <YYYYmmdd_HHMMSS>_<8 hex>. One
# older than RESULTS_MAX_AGE is deleted at the next request, downloaded or not.
def _purge_old_results():
    root = app.config['RESULTS_FOLDER']
    cutoff = datetime.now() - app.config['RESULTS_MAX_AGE']
    for name in os.listdir(root):
        path = os.path.join(root, name)
        try:
            started = datetime.strptime(name[:15], '%Y%m%d_%H%M%S')
        except ValueError:
            continue
        if os.path.isdir(path) and started < cutoff:
            shutil.rmtree(path, ignore_errors=True)


@app.before_request
def _before_request():
    _purge_old_results()

# Store HTML template path
HTML_TEMPLATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'biasclean_v3_render.html')

@app.route('/')
def index():
    """Serve the main HTML interface"""
    try:
        with open(HTML_TEMPLATE_PATH, 'r', encoding='utf-8') as f:
            # R22 (15 Dec 2026): the page's version labels come from the pipeline
            return f.read().replace('__BIASCLEAN_VERSION__', PIPELINE_VERSION)
    except FileNotFoundError:
        return """
        <h1>Error: HTML template not found</h1>
        <p>Please ensure 'biasclean_v3_render.html' is in the same directory as this server.</p>
        """, 404

@app.route('/analyze', methods=['POST'])
def analyze():
    """Handle the BiasClean analysis request"""
    try:
        # Check if file is present
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Validate CSV file
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'error': 'Only CSV files are supported'}), 400
        
        # Get form parameters
        domain = request.form.get('domain', 'justice')
        target_column = request.form.get('target_column', '').strip()
        mode = request.form.get('mode', 'audit_first')

        # Required as of pipeline v3.10.1 -- BiasClean does not
        # auto-detect the target/outcome column (see that version's
        # changelog for why: no column-name pattern or statistic can
        # substitute for knowing what a dataset actually measures). The
        # HTML form already enforces this client-side, but /analyze can
        # be called directly, so it's enforced here too rather than
        # relying solely on the pipeline's own ValueError (which would
        # otherwise be caught below and returned as a generic 500).
        if not target_column:
            return jsonify({
                'error': 'Target column is required',
                'details': (
                    "BiasClean does not auto-detect the outcome/target "
                    "column. Only you know what this dataset measures "
                    "(e.g. which column records whether an applicant "
                    "received a callback, a loan was approved, or a "
                    "defendant reoffended). Please specify target_column."
                )
            }), 400
        
        # Save uploaded file
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        upload_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{timestamp}_{filename}")
        file.save(upload_path)
        
        print(f"\n{'='*80}")
        print(f"Processing: {filename}")
        print(f"Domain: {domain}")
        print(f"Mode: {mode}")
        print(f"Target: {target_column}")
        print(f"{'='*80}\n")
        
        # Load CSV -- delimiter-auto-detecting (see smart_read_csv in the
        # pipeline module for why: a plain pd.read_csv would silently
        # collapse a semicolon-delimited file like the real UCI
        # bank-full.csv into one garbage column instead of erroring).
        try:
            df = smart_read_csv(upload_path)
        except ValueError as e:
            return jsonify({
                'error': 'Could not parse this CSV',
                'details': str(e)
            }), 400
        finally:
            # R23 (15 Dec 2026): the upload is deleted as soon as it has been read
            if os.path.exists(upload_path):
                os.remove(upload_path)
        
        # Each run gets its own results subfolder (timestamp + a short
        # random suffix, so two requests in the same second still can't
        # collide). The pipeline itself always writes to the shared
        # PIPELINE_OUTPUT_DIR -- the lock below ensures no other request
        # can be mid-write there while this run's files are moved out.
        run_id = f"{timestamp}_{uuid.uuid4().hex[:8]}"
        run_dir = os.path.join(app.config['RESULTS_FOLDER'], run_id)

        with _pipeline_lock:
            # Initialize pipeline
            pipeline = UniversalBiasClean(
                domain=domain,
                mode=mode
            )

            # Process dataset
            try:
                results = pipeline.process_dataset(
                    df=df,
                    target_column=target_column,
                    auto_approve_threshold=0.80
                )
            finally:
                # Relocate this run's output files out of the shared
                # PIPELINE_OUTPUT_DIR into run_dir, still inside the lock,
                # before any other queued request's pipeline run can start
                # writing to the same shared path. R23 (15 Dec 2026): also
                # when the run fails, and with the run's log, whose handler
                # is closed first, so nothing of the run stays behind.
                os.makedirs(run_dir, exist_ok=True)
                for produced_name in RESULT_FILES:
                    produced_path = os.path.join(PIPELINE_OUTPUT_DIR, produced_name)
                    if os.path.exists(produced_path):
                        shutil.move(produced_path, os.path.join(run_dir, produced_name))
                log_path = getattr(pipeline, '_log_file_path', None)
                if log_path and os.path.exists(log_path):
                    for handler in list(_pipeline_module.logger.handlers):
                        if (isinstance(handler, logging.FileHandler)
                                and os.path.abspath(handler.baseFilename) == os.path.abspath(log_path)):
                            _pipeline_module.logger.removeHandler(handler)
                            handler.close()
                    shutil.move(log_path, os.path.join(run_dir, os.path.basename(log_path)))

        # Extract key metrics for JSON response
        response_data = {
            'success': True,
            'pipeline_version': PIPELINE_VERSION,
            'mode': mode,
            'timestamp': timestamp,
            'run_id': run_id
        }
        
        # Extract audit results if available. The pipeline returns
        # 'audit' only when mode == audit_only, or when audit_first was
        # BLOCKED (RED) -- in both cases no mitigation ran. Otherwise
        # (audit_first that passed, which still runs an audit) it's
        # under 'v3_audit' instead. Legacy mode has no audit step at
        # all, so neither key will be present for it.
        audit = results.get('audit') or results.get('v3_audit')
        if audit:
            recommendation = audit.get('recommendation', {})

            # Determine audit status from traffic light
            traffic_light = recommendation.get('traffic_light', '🟡 YELLOW')
            if '🟢' in traffic_light or 'GREEN' in traffic_light.upper():
                audit_status = 'GREEN'
            elif '🔴' in traffic_light or 'RED' in traffic_light.upper():
                audit_status = 'RED'
            else:
                audit_status = 'YELLOW'

            response_data.update({
                'audit_status': audit_status,
                'audit_score': audit.get('baseline_fairness', {}).get('aggregate_bias', 0),
                'vulnerable_groups': audit.get('vulnerable_subgroups', {}).get('count', 0),
                'recommendation': recommendation.get('action', 'Review required'),
                'bias_score': audit.get('baseline_fairness', {}).get('aggregate_bias', 0)
            })

        # Extract mitigation results if available. There is no
        # top-level 'mitigation' key anywhere in the pipeline's output
        # -- the real before/after numbers live under 'diagnostics'
        # and 'validation' at the top level of results. This previously
        # meant bias_reduction/data_retention/significant_biases always
        # silently fell back to their defaults (0.0%, 100%, 0) for
        # every run that actually performed mitigation.
        diagnostics = results.get('diagnostics', {})
        validation = results.get('validation', {})

        # R22 (15 Dec 2026): the correction fields are sent only when the
        # diagnosis and correction stage ran (Legacy, or Audit-First that
        # passed its audit); Audit-Only and a RED-blocked run send none.
        if 'significant_bias_count' in diagnostics:
            initial_score = diagnostics.get('initial_bias_score', 0)
            final_score = diagnostics.get('final_bias_score', initial_score)

            if initial_score > 0:
                bias_reduction = ((initial_score - final_score) / initial_score) * 100
            else:
                bias_reduction = 0

            response_data['bias_reduction'] = f"{bias_reduction:.1f}"
            response_data['significant_biases'] = str(diagnostics.get('significant_bias_count', 0))

            integrity = validation.get('data_integrity', {})
            if 'retention_rate' in integrity:
                response_data['data_retention'] = f"{integrity['retention_rate']:.1f}"
        # Find generated files -- now inside this run's own subfolder,
        # not the shared PIPELINE_OUTPUT_DIR (files were already moved
        # out above, inside the lock).
        files = {}

        for file_type, pattern in [
            ('report', 'report.pdf'),
            ('corrected', 'corrected_dataset.csv'),
            ('audit_trail', 'audit_trail.json'),
        ]:
            file_path = os.path.join(run_dir, pattern)
            if os.path.exists(file_path):
                files[file_type] = pattern

        response_data['files'] = files
        
        print(f"\n✅ Analysis complete!")
        print(f"Audit Status: {response_data.get('audit_status', 'N/A')}")
        print(f"Bias Reduction: {response_data.get('bias_reduction', 'N/A')}%")
        print(f"{'='*80}\n")
        
        return jsonify(response_data)
    
    except Exception as e:
        print(f"\n❌ Error during analysis: {e}")
        traceback.print_exc()
        return jsonify({
            'error': 'Analysis failed',
            'details': str(e)
        }), 500

@app.route('/download/<run_id>/<filename>')
def download_file(run_id, filename):
    """Serve generated result files for download, scoped to the run
    that produced them (see the per-run subfolder change in /analyze).
    secure_filename() on both segments, plus resolving and checking the
    final path stays inside RESULTS_FOLDER, since both are taken
    directly from the URL."""
    try:
        safe_run_id = secure_filename(run_id)
        safe_filename = secure_filename(filename)
        results_root = os.path.abspath(app.config['RESULTS_FOLDER'])
        file_path = os.path.abspath(os.path.join(results_root, safe_run_id, safe_filename))
        if not file_path.startswith(results_root + os.sep):
            return jsonify({'error': 'Invalid path'}), 400
        if os.path.exists(file_path):
            # R23 (15 Dec 2026): the file is deleted once it has been sent in
            # full (after the last chunk, so an interrupted download keeps
            # it until the 60-minute limit); the run's folder goes with its
            # last result file.
            run_dir = os.path.dirname(file_path)

            def _send_then_delete():
                with open(file_path, 'rb') as f:
                    for chunk in iter(lambda: f.read(65536), b''):
                        yield chunk
                os.remove(file_path)
                if not any(n in RESULT_FILES for n in os.listdir(run_dir)):
                    shutil.rmtree(run_dir, ignore_errors=True)

            mimetype = mimetypes.guess_type(safe_filename)[0] or 'application/octet-stream'
            return Response(_send_then_delete(), mimetype=mimetype, headers={
                'Content-Disposition': f'attachment; filename="{safe_filename}"',
                'Content-Length': str(os.path.getsize(file_path))})
        else:
            return jsonify({'error': 'File not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    print("\n" + "="*80)
    print("BiasClean v3.0 Web Server")
    print("="*80)
    print(f"\n🌐 Starting server on http://localhost:5010")
    print(f"\n📂 Upload folder: {os.path.abspath(app.config['UPLOAD_FOLDER'])}")
    print(f"📂 Results folder: {os.path.abspath(app.config['RESULTS_FOLDER'])}")
    print(f"\n✨ Open your browser and navigate to: http://localhost:5010")
    print(f"\n⚠️  Press CTRL+C to stop the server")
    print("="*80 + "\n")
    
    app.run(host='127.0.0.1', port=5010, debug=True)
