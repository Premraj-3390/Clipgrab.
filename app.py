"""ClipGrab - a small local web app: paste a YouTube link, download video (up to 4K) or MP3.
Requires: Python 3.9+, ffmpeg on PATH, and `pip install -r requirements.txt`.
"""
import os, re, shutil, tempfile, threading, time, uuid
from flask import Flask, jsonify, request, send_file, send_from_directory, abort
import yt_dlp

app = Flask(__name__, static_folder="static", static_url_path="")
WORK = os.path.join(tempfile.gettempdir(), "clipgrab")
os.makedirs(WORK, exist_ok=True)
JOBS = {}          # id -> dict(status, percent, speed, eta, file, title, error, created)
LOCK = threading.Lock()
MAX_AGE = 60 * 60  # delete finished files after 1 hour

YT_RE = re.compile(r"^https?://((www|m|music)\.)?(youtube\.com|youtu\.be)/", re.I)
RESOLUTIONS = [2160, 1440, 1080, 720, 480, 360]


def find_ffmpeg():
    """Return path to ffmpeg: FFMPEG_PATH env var, system PATH, common install spots, then bundled fallback."""
    p = os.environ.get("FFMPEG_PATH")
    if p and os.path.exists(p): return p
    p = shutil.which("ffmpeg")
    if p: return p
    for c in (r"C:\ffmpeg\bin\ffmpeg.exe", r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
              os.path.expanduser(r"~\scoop\shims\ffmpeg.exe"), "/opt/homebrew/bin/ffmpeg",
              "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if os.path.exists(c): return c
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


FFMPEG = find_ffmpeg()


def valid_url(u): return bool(u and YT_RE.match(u.strip()))


def base_opts():
    return {"quiet": True, "no_warnings": True, "noplaylist": True}


def fmt_dur(s):
    if not s: return ""
    s = int(s); h, r = divmod(s, 3600); m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


@app.get("/")
def index(): return send_from_directory("static", "index.html")


@app.post("/api/info")
def info():
    url = (request.json or {}).get("url", "").strip()
    if not valid_url(url):
        return jsonify(error="That doesn't look like a YouTube link."), 400
    try:
        with yt_dlp.YoutubeDL(base_opts()) as y:
            d = y.extract_info(url, download=False)
    except Exception as e:
        return jsonify(error=clean_err(e)), 400
    heights = {f.get("height") for f in d.get("formats", []) if f.get("vcodec") not in (None, "none") and f.get("height")}
    avail = [h for h in RESOLUTIONS if any(x >= h for x in heights)]
    # exact tiers actually offered (e.g. 2160 only if >=2160 exists)
    avail = [h for h in RESOLUTIONS if any(x and x >= h * 0.95 for x in heights)]
    return jsonify(title=d.get("title"), channel=d.get("uploader"), duration=fmt_dur(d.get("duration")),
                   thumbnail=d.get("thumbnail"), resolutions=avail, max_height=max(heights) if heights else None)


def clean_err(e):
    m = re.sub(r"\x1b\[[0-9;]*m", "", str(e))
    m = m.replace("ERROR: ", "")
    return m[:300]


def run_job(jid, url, kind, height, abr):
    job = JOBS[jid]
    outdir = os.path.join(WORK, jid); os.makedirs(outdir, exist_ok=True)

    def hook(d):
        if d["status"] == "downloading":
            tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            job["percent"] = round(d.get("downloaded_bytes", 0) / tot * 100, 1) if tot else job["percent"]
            job["speed"] = d.get("_speed_str", "").strip()
            job["eta"] = d.get("_eta_str", "").strip()
            job["status"] = "downloading"
        elif d["status"] == "finished":
            job["status"] = "processing"

    opts = base_opts() | {
        "outtmpl": os.path.join(outdir, "%(title).150B.%(ext)s"),
        "progress_hooks": [hook], "restrictfilenames": False, "windowsfilenames": True,
        "concurrent_fragment_downloads": 4,
        "ffmpeg_location": FFMPEG,
    }
    if kind == "mp3":
        opts |= {"format": "bestaudio/best",
                 "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": str(abr)},
                                    {"key": "FFmpegMetadata"}, {"key": "EmbedThumbnail"}],
                 "writethumbnail": True}
    else:
        opts |= {"format": f"bv*[height<={height}][ext=mp4]+ba[ext=m4a]/bv*[height<={height}]+ba/b[height<={height}]/b",
                 "merge_output_format": "mp4"}
    try:
        try:
            with yt_dlp.YoutubeDL(opts) as y:
                d = y.extract_info(url, download=True)
        except Exception:
            if kind != "mp3": raise
            # thumbnail embedding can fail on some setups; retry without it
            opts["postprocessors"] = [p for p in opts["postprocessors"] if p["key"] != "EmbedThumbnail"]
            opts["writethumbnail"] = False
            with yt_dlp.YoutubeDL(opts) as y:
                d = y.extract_info(url, download=True)
        want = (".mp3",) if kind == "mp3" else (".mp4", ".mkv", ".webm")
        files = [f for f in os.listdir(outdir) if f.lower().endswith(want)]
        if not files: raise RuntimeError("Download finished but no output file was produced. Is ffmpeg installed?")
        job["file"] = os.path.join(outdir, files[0])
        job["title"] = d.get("title")
        job["percent"] = 100; job["status"] = "done"
    except Exception as e:
        job["status"] = "error"; job["error"] = clean_err(e)
    job["finished"] = time.time()


@app.post("/api/download")
def download():
    j = request.json or {}
    url, kind = j.get("url", "").strip(), j.get("kind", "video")
    if not valid_url(url): return jsonify(error="Invalid YouTube link."), 400
    if kind not in ("video", "mp3"): return jsonify(error="Bad type."), 400
    if not FFMPEG:
        return jsonify(error="ffmpeg was not found. Run: pip install imageio-ffmpeg  then restart the app."), 500
    height = int(j.get("height", 1080)); abr = int(j.get("abr", 192))
    height = height if height in RESOLUTIONS else 1080
    abr = abr if abr in (128, 192, 256, 320) else 192
    jid = uuid.uuid4().hex[:12]
    with LOCK:
        JOBS[jid] = dict(status="starting", percent=0, speed="", eta="", file=None, title=None, error=None, created=time.time())
    threading.Thread(target=run_job, args=(jid, url, kind, height, abr), daemon=True).start()
    return jsonify(id=jid)


@app.get("/api/progress/<jid>")
def progress(jid):
    j = JOBS.get(jid) or abort(404)
    return jsonify({k: j[k] for k in ("status", "percent", "speed", "eta", "title", "error")})


@app.get("/api/file/<jid>")
def get_file(jid):
    j = JOBS.get(jid) or abort(404)
    if j["status"] != "done" or not j["file"] or not os.path.exists(j["file"]): abort(404)
    return send_file(j["file"], as_attachment=True, download_name=os.path.basename(j["file"]))


def janitor():
    while True:
        time.sleep(300)
        now = time.time()
        for jid, j in list(JOBS.items()):
            if now - j.get("finished", j["created"] + 6 * 3600) > MAX_AGE:
                shutil.rmtree(os.path.join(WORK, jid), ignore_errors=True); JOBS.pop(jid, None)


if __name__ == "__main__":
    threading.Thread(target=janitor, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    print(f"\n  ffmpeg: {FFMPEG or 'NOT FOUND'}")
    print(f"\n  ClipGrab running -> http://127.0.0.1:{port}\n")
    app.run(host="127.0.0.1", port=port, threaded=True)
