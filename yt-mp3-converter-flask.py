"""
YT -> MP3 Converter (single-file Flask app)

DISCLAIMER: This tool can be used to download audio only from videos you own or that are
free/copyright-permitted to download. Downloading copyrighted content without permission
may violate YouTube's Terms of Service and local law. Use responsibly.

Requirements:
  - Python 3.9+
  - pip install -r requirements.txt

requirements.txt:
flask
yt-dlp
pydub

Notes:
  - This example uses yt-dlp (actively maintained fork of youtube-dl) to fetch the video
    and ffmpeg (external program) to convert to mp3. Make sure ffmpeg is installed on the
    host system and available on PATH.
  - This is a minimal example intended for personal/self-hosted use. Do not deploy to a
    public server without adding authentication, rate-limiting, and legal safeguards.

Run:
  python yt-mp3-converter-flask.py
  then open http://127.0.0.1:5000
"""

import os
import tempfile
import shutil
import subprocess
from flask import Flask, request, send_file, render_template_string, flash, redirect, url_for
from yt_dlp import YoutubeDL

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET', 'dev-secret')

# Simple HTML template (kept inline so the file is self-contained)
HTML = """
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>YT → MP3 Converter</title>
    <style>
      body{font-family:system-ui,Segoe UI,Roboto,Helvetica,Arial;margin:2rem;background:#f7f8fb}
      .card{max-width:680px;margin:2rem auto;padding:2rem;background:white;border-radius:12px;box-shadow:0 6px 18px rgba(30,30,60,0.08)}
      input[type=text]{width:100%;padding:0.75rem;margin-top:0.5rem;border-radius:8px;border:1px solid #ddd}
      button{padding:0.75rem 1rem;border-radius:8px;border:0;background:#2563eb;color:white;font-weight:600}
      p.note{color:#555}
      .error{color:#b91c1c}
    </style>
  </head>
  <body>
    <div class="card">
      <h1>YouTube → MP3</h1>
      <p class="note">Paste a YouTube (or supported) video URL below. Only use for content you have the right to download.</p>

      {% with messages = get_flashed_messages(with_categories=true) %}
        {% if messages %}
          {% for category, message in messages %}
            <p class="{{ category }}">{{ message }}</p>
          {% endfor %}
        {% endif %}
      {% endwith %}

      <form method="POST" action="/download">
        <label for="url">Video URL</label>
        <input id="url" name="url" type="text" placeholder="https://www.youtube.com/watch?v=..." required>
        <div style="margin-top:1rem">
          <label><input type="checkbox" name="high_quality"> Prefer highest audio quality (may take longer)</label>
        </div>
        <div style="margin-top:1rem">
          <button type="submit">Convert to MP3</button>
        </div>
      </form>

      <hr>
      <small>Server-side conversion. This demo stores temporary files and deletes them after sending.</small>
    </div>
  </body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/download', methods=['POST'])
def download():
    url = request.form.get('url')
    high_quality = bool(request.form.get('high_quality'))

    if not url:
        flash(('error', 'Please provide a video URL.'))
        return redirect(url_for('index'))

    # Create a temporary working directory
    workdir = tempfile.mkdtemp(prefix='ytmp3_')
    try:
        # Output template inside our temp dir
        out_template = os.path.join(workdir, '%(title)s.%(ext)s')

        ydl_opts = {
            'outtmpl': out_template,
            'format': 'bestaudio/best',
            'quiet': True,
            'no_warnings': True,
            # don't write thumbnails/metadata files we don't need
            'writethumbnail': False,
            'writeinfojson': False,
        }

        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)

        # Find the downloaded file (audio format from yt-dlp)
        downloaded_files = [f for f in os.listdir(workdir) if os.path.isfile(os.path.join(workdir, f))]
        if not downloaded_files:
            flash(('error', 'Failed to download audio stream.'))
            return redirect(url_for('index'))

        source_path = os.path.join(workdir, downloaded_files[0])

        # Ensure ffmpeg is available
        if shutil.which('ffmpeg') is None:
            flash(('error', 'ffmpeg is not installed on the server. Please install ffmpeg.'))
            return redirect(url_for('index'))

        # Build output mp3 filename
        title = info.get('title') or 'audio'
        safe_title = ''.join(c for c in title if c.isalnum() or c in (' ', '-', '_')).rstrip()
        out_mp3 = os.path.join(workdir, f"{safe_title}.mp3")

        # ffmpeg command to convert to mp3
        # Use -b:a for bitrate if not preferring highest quality
        cmd = [
            'ffmpeg', '-y', '-i', source_path,
            '-vn',  # no video
        ]
        if high_quality:
            cmd += ['-q:a', '0']  # highest variable quality for libmp3lame
        else:
            cmd += ['-b:a', '192k']
        cmd += [out_mp3]

        proc = subprocess.run(cmd, capture_output=True)
        if proc.returncode != 0 or not os.path.exists(out_mp3):
            flash(('error', 'Conversion to MP3 failed on the server.'))
            return redirect(url_for('index'))

        # Send the file as attachment
        return send_file(out_mp3, as_attachment=True, download_name=os.path.basename(out_mp3))

    finally:
        # very small delay could be added here if you need to ensure file sent; we rely on WSGI server
        # Clean up temporary directory -- remove all files
        try:
            shutil.rmtree(workdir)
        except Exception:
            pass

if __name__ == '__main__':
    # For development only. Use gunicorn/uvicorn + proper config for production.
    app.run(host='0.0.0.0', port=5000, debug=True)
