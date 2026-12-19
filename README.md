# ClipGrab

A free, ad-free video and audio workspace built with Flask. Paste a YouTube link, select a quality and format, then save the prepared file.

## Quality

- **Best available** selects the highest-ranked source video and audio streams, including 4K or 8K when offered.
- **MKV** preserves source streams without re-encoding. **MP4** prefers compatible MP4 streams and may offer a lower maximum resolution.
- **Original audio** keeps the source audio format. **MP3** supports 128–320 kbps conversion. A higher bitrate cannot restore detail absent from the source.
- Available resolutions depend on the video and the formats returned by YouTube. ClipGrab does not upscale.

## Run locally

Install Python 3.12, FFmpeg and FFprobe, and the [Deno runtime](https://docs.deno.com/runtime/getting_started/installation/). Deno and the yt-dlp default dependencies support YouTube extraction.

```bash
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000. The bundled imageio-ffmpeg package supplies a fallback FFmpeg binary if needed. Set `FFMPEG_PATH` to use a specific installation.

## Deploy on Render

The included `Dockerfile` and `render.yaml` support a Render Docker web service.

1. Push this repository to your Git provider.
2. In Render, create a Blueprint from the repository and review the free plan.
3. Deploy and open the service URL shown in the dashboard.

See [Render deployment documentation](https://render.com/docs/your-first-deploy). The [free plan](https://render.com/docs/free) has usage limits, sleeps after inactivity and uses ephemeral storage. Large downloads can exceed free resources. Hosting costs and availability depend on usage and provider policies. Review the provider's acceptable-use terms before opening the service to the public.

The container runs a single application worker because jobs are held in memory. Temporary files expire after one hour. `MAX_JOBS` controls concurrent lookups and downloads. Restarting the service clears active jobs. For higher traffic, use a shared job queue and storage.

## Verify

```bash
python -m unittest discover -s tests -v
```

The tests use mocked extraction. Real downloads depend on upstream availability, installed dependencies and the hosting provider's network.

## Usage

Download only content you own or have permission to save. YouTube's terms may apply. This project contains no ads or tracking.
