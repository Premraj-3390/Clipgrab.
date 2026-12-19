# ClipGrab

Paste a YouTube link, then save the video (360p up to 4K) or an MP3.

## Setup (once)
1. Install **Python 3.9+** and **ffmpeg** (https://ffmpeg.org/download.html).
   - Windows: `winget install ffmpeg`  - macOS: `brew install ffmpeg`  - Linux: `sudo apt install ffmpeg`
2. In this folder:
   ```
   pip install -r requirements.txt
   python app.py
   ```
3. Open http://127.0.0.1:5000

## Notes
- 4K only appears if the video itself was uploaded in 4K.
- 1440p/4K comes as VP9/AV1, merged into .mp4. If a player dislikes it, use VLC.
- If downloads suddenly fail, update the engine: `pip install -U yt-dlp` (YouTube changes often).
- Single videos only (playlists are ignored on purpose).
- Only download content you have the right to save. This may violate YouTube's Terms of Service.
