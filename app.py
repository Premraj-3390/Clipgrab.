"""ClipGrab video and audio workspace."""
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, request, send_file, send_from_directory
import yt_dlp

app = Flask(__name__, static_folder="static", static_url_path="")
WORK = os.path.join(tempfile.gettempdir(), "clipgrab")
os.makedirs(WORK, exist_ok=True)
JOBS = {}
LOCK = threading.Lock()
SLOTS = threading.BoundedSemaphore(max(1, int(os.environ.get("MAX_JOBS", "2"))))
MAX_AGE = 3600
RESOLUTIONS = (4320, 2880, 2160, 1440, 1080, 720, 480, 360, 240, 144)


def find_ffmpeg():
    path = os.environ.get("FFMPEG_PATH")
    if path and os.path.exists(path):
        return path
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return None


FFMPEG = find_ffmpeg()


def valid_url(url):
    try:
        parsed = urlparse(url)
        return (parsed.scheme in ("http", "https")
                and parsed.hostname in ("youtube.com", "www.youtube.com", "m.youtube.com",
                                        "music.youtube.com", "youtu.be")
                and bool(parsed.path.strip("/")))
    except (ValueError, TypeError):
        return False


def base_opts():
    return {"quiet": True, "no_warnings": True, "noplaylist": True}


def fmt_dur(seconds):
    if not seconds:
        return ""
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def clean_err(error):
    return re.sub(r"\x1b\[[0-9;]*m", "", str(error)).replace("ERROR: ", "")[:300]


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/formats")
def formats():
    return send_from_directory(app.static_folder, "formats.html")


@app.get("/support")
def support():
    return send_from_directory(app.static_folder, "support.html")


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.post("/api/info")
def info():
    data = request.get_json(silent=True) or {}
    url = str(data.get("url", "")).strip()
    if not valid_url(url):
        return jsonify(error="Enter a valid YouTube video link."), 400
    if not SLOTS.acquire(blocking=False):
        return jsonify(error="The workspace is busy. Please try again shortly."), 503
    try:
        with yt_dlp.YoutubeDL(base_opts()) as downloader:
            video = downloader.extract_info(url, download=False)
        heights = {f["height"] for f in video.get("formats", [])
                   if f.get("vcodec") not in (None, "none") and f.get("height")}
        return jsonify(title=video.get("title"), channel=video.get("uploader"),
                       duration=fmt_dur(video.get("duration")), thumbnail=video.get("thumbnail"),
                       resolutions=[h for h in RESOLUTIONS if h in heights],
                       max_height=max(heights) if heights else None)
    except Exception as error:
        return jsonify(error=clean_err(error)), 400
    finally:
        SLOTS.release()


def video_selector(height, container):
    limit = "" if height == "best" else f"[height<={height}]"
    if container == "mp4":
        return (f"bv{limit}[ext=mp4][vcodec^=avc1]+ba[ext=m4a]/"
                f"bv{limit}[ext=mp4]+ba[ext=m4a]/b{limit}[ext=mp4]")
    return f"bv{limit}+ba/b{limit}"


def run_job(jid, url, kind, height, container, abr):
    job = JOBS[jid]
    outdir = os.path.join(WORK, jid)
    os.makedirs(outdir, exist_ok=True)

    def hook(data):
        if data.get("status") == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            job["percent"] = round(data.get("downloaded_bytes", 0) / total * 100, 1) if total else 0
            job["speed"] = (data.get("_speed_str") or "").strip()
            job["eta"] = (data.get("_eta_str") or "").strip()
            job["status"] = "downloading"
        elif data.get("status") == "finished":
            job["status"] = "processing"

    opts = base_opts() | {
        "outtmpl": os.path.join(outdir, "%(title).150B.%(ext)s"),
        "progress_hooks": [hook], "windowsfilenames": True,
        "ffmpeg_location": FFMPEG,
    }
    if kind == "audio":
        opts["format"] = "bestaudio/best"
        if container == "mp3":
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                                       "preferredquality": str(abr)}]
    else:
        opts["format"] = video_selector(height, container)
        opts["merge_output_format"] = container
        opts["postprocessors"] = [{"key": "FFmpegVideoRemuxer", "preferedformat": container}]
    try:
        with yt_dlp.YoutubeDL(opts) as downloader:
            video = downloader.extract_info(url, download=True)
        files = [os.path.join(outdir, name) for name in os.listdir(outdir)
                 if not name.endswith((".part", ".ytdl", ".tmp"))]
        if not files:
            raise RuntimeError("No output file was produced.")
        job.update(file=max(files, key=os.path.getsize), title=video.get("title"),
                   percent=100, status="done")
    except Exception as error:
        job.update(status="error", error=clean_err(error))
    finally:
        job["finished"] = time.time()
        SLOTS.release()


@app.post("/api/download")
def download():
    data = request.get_json(silent=True) or {}
    url = str(data.get("url", "")).strip()
    kind = data.get("kind", "video")
    container = data.get("format", "mkv" if kind == "video" else "original")
    height = data.get("height", "best")
    abr = data.get("abr", 320)
    if not valid_url(url):
        return jsonify(error="Enter a valid YouTube video link."), 400
    if kind not in ("video", "audio") or container not in (
        ("mkv", "mp4") if kind == "video" else ("original", "mp3")
    ):
        return jsonify(error="Choose a supported file format."), 400
    if height != "best" and height not in RESOLUTIONS:
        return jsonify(error="Choose a supported resolution."), 400
    if abr not in (128, 192, 256, 320):
        return jsonify(error="Choose a supported audio bitrate."), 400
    if not FFMPEG:
        return jsonify(error="FFmpeg is required. Install it and restart ClipGrab."), 503
    if not SLOTS.acquire(blocking=False):
        return jsonify(error="The workspace is busy. Please try again shortly."), 503
    jid = uuid.uuid4().hex
    with LOCK:
        JOBS[jid] = dict(status="starting", percent=0, speed="", eta="", file=None,
                         title=None, error=None, created=time.time())
    threading.Thread(target=run_job, args=(jid, url, kind, height, container, abr), daemon=True).start()
    return jsonify(id=jid)


@app.get("/api/progress/<jid>")
def progress(jid):
    with LOCK:
        job = JOBS.get(jid)
        if not job:
            abort(404)
        return jsonify({k: job.get(k) for k in ("status", "percent", "speed", "eta", "title", "error")})


@app.get("/api/file/<jid>")
def get_file(jid):
    job = JOBS.get(jid)
    if not job or job["status"] != "done" or not job["file"] or not os.path.exists(job["file"]):
        abort(404)
    return send_file(job["file"], as_attachment=True, download_name=os.path.basename(job["file"]))


def janitor():
    while True:
        time.sleep(300)
        now = time.time()
        with LOCK:
            expired = [jid for jid, job in JOBS.items()
                       if job.get("finished") and now - job["finished"] > MAX_AGE]
            for jid in expired:
                JOBS.pop(jid, None)
        for jid in expired:
            shutil.rmtree(os.path.join(WORK, jid), ignore_errors=True)
        # Remove leftover temporary files from previous application restarts.
        for entry in os.scandir(WORK):
            if (entry.is_dir() and re.fullmatch(r"[0-9a-f]{32}", entry.name)
                    and entry.name not in JOBS and now - entry.stat().st_mtime > MAX_AGE):
                shutil.rmtree(entry.path, ignore_errors=True)


threading.Thread(target=janitor, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"ClipGrab running at http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, threaded=True)
