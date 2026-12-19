# ClipGrab

**A self-hosted video and audio workspace for saving permitted YouTube content offline.**

ClipGrab pairs a responsive Flask interface with background media preparation. Paste a video link, inspect available qualities, choose an output format and save the finished file.

![ClipGrab homepage and download workspace](docs/images/homepage.png)

![ClipGrab workflow: paste a link, choose a format, save your file](docs/images/workflow.svg)

## Features

- Video and audio modes with a shared link workflow
- Best available quality or a supported resolution offered by the source
- MKV for source streams and MP4 for compatible video
- Original audio or MP3 at 128, 192, 256 or 320 kbps
- Download progress, processing status and a final save link
- Responsive homepage, format guide and support page
- Docker and Render deployment configuration

## Requirements

- Python 3.12
- FFmpeg and FFprobe recommended for local use
- [Deno](https://docs.deno.com/runtime/getting_started/installation/) for YouTube extraction support
- Internet access for retrieving permitted source media

The Python dependencies include an FFmpeg fallback through imageio-ffmpeg. A system FFmpeg installation is recommended for the full toolset.

## Run locally

### Windows PowerShell

Clone the repository and enter its directory.

```powershell
git clone https://github.com/Premraj-3390/VIDGRAB.git
cd VIDGRAB
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

### macOS or Linux

```bash
git clone https://github.com/Premraj-3390/VIDGRAB.git
cd VIDGRAB
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

## Using the workspace

1. Copy the URL of a YouTube video you have permission to save.
2. Paste it into the workspace and select **Find video**.
3. Choose **Video** or **Audio**, then select the format and available quality.
4. Select **Prepare download** and wait for processing to finish.
5. Select **Save file** when it appears.

### Format and quality guide

| Format | Best for | Notes |
| --- | --- | --- |
| MKV | Highest available source quality | Preserves source streams where possible. |
| MP4 | Compatible video playback | Available resolution depends on compatible source streams. |
| Original audio | Keeping source audio | Avoids MP3 conversion. |
| MP3 | Broad audio playback | Supports 128–320 kbps conversion. |

ClipGrab does not upscale video. Higher audio bitrates cannot restore detail absent from the source. Available qualities vary by video.

## Architecture

![Browser, Flask, media processing and temporary storage](docs/images/architecture.svg)

The browser calls Flask endpoints to retrieve video details, start a job, poll its progress and retrieve the completed file. A single application process maintains job state in memory. Temporary files expire after one hour.

## Docker

With Docker installed, build and run from the repository root.

```bash
docker build -t clipgrab .
docker run --rm -p 10000:10000 clipgrab
```

Open [http://localhost:10000](http://localhost:10000). The image includes Deno and FFmpeg.

## Deploy on Render

1. Fork or push the repository to your Git provider.
2. In Render, create a Blueprint from the repository.
3. Review the settings in `render.yaml` and select the plan appropriate for your usage.
4. Deploy and open the service URL in the Render dashboard.
5. Verify the health endpoint at `/health`.

See [Render deployment documentation](https://render.com/docs/your-first-deploy). Hosting plans have limits and may incur costs. Temporary storage is ephemeral and large downloads can exceed available resources. Review provider terms before public deployment.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `5000` locally | HTTP port used by the application. |
| `MAX_JOBS` | `2` | Maximum concurrent lookups and downloads. |
| `FFMPEG_PATH` | Automatic | Optional path to the FFmpeg executable. |

The Docker image defaults to port 10000. The included Gunicorn command uses one worker because jobs are held in memory. Restarts clear active jobs. Higher traffic requires shared job state and storage.

## Project layout

```text
VIDGRAB/
├── app.py                 Flask routes and media jobs
├── static/
│   ├── index.html         Homepage and workspace
│   ├── formats.html       Format guide
│   ├── support.html       Support page
│   ├── app.js             Workspace interactions
│   ├── style.css          Responsive styling
│   └── fonts/             Local fonts and licenses
├── docs/images/           README diagrams
├── tests/test_app.py       Automated tests
├── Dockerfile             Container build
├── render.yaml            Render Blueprint
└── requirements.txt       Python dependencies
```

## Tests

```bash
python -m unittest discover -s tests -v
```

Tests cover page routes, URL input handling, quality discovery, format selection and job creation. Extraction is mocked in tests. Real downloads depend on upstream availability and installed dependencies.

## Troubleshooting

- **FFmpeg missing:** Install FFmpeg and FFprobe, or set `FFMPEG_PATH` to the executable.
- **Video lookup fails:** Confirm the link points to an accessible YouTube video and update the installed yt-dlp dependencies when needed.
- **Workspace busy:** Wait for an active job to finish or adjust `MAX_JOBS` to match available resources.
- **File unavailable:** Jobs expire after one hour and are cleared when the server restarts.
- **Clipboard unavailable:** Paste the URL directly into the input field.

## Usage and attribution

Only download content you own or have permission to save. Applicable platform terms and creator rights may apply. ClipGrab uses Flask, yt-dlp, FFmpeg, Instrument Serif and Inter. Font licenses are included in `static/fonts/`.

## Contact

[Prem Raj on LinkedIn](https://www.linkedin.com/in/prem-raj-321093328/)
