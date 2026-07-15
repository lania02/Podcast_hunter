"""Local transcript proxy server — optional fallback for blocked networks.

For a normal local run you don't need this: the pipeline fetches captions
in-process (TRANSCRIPT_PROVIDER=direct). This server only matters if the
pipeline ever runs on a blocked cloud IP — then a machine on a clean
residential/office IP runs this script and the pipeline calls it as a proxy;
this server fetches captions from YouTube using youtube-transcript-api.

Quick start:
    pip install youtube-transcript-api flask
    python tools/local_transcript_server.py

    # Optional: specify a port
    python tools/local_transcript_server.py --port 8765

    # If the pipeline host can't reach this machine's LAN IP, expose via:
    #   ngrok:     ngrok http 8765  -> set TRANSCRIPT_LOCAL_URL=https://xxxx.ngrok.io
    #   tailscale: just use your tailscale IP

Then in the pipeline's .env:
    TRANSCRIPT_PROVIDER=local           (or "local,supadata" to fall back to Supadata)
    TRANSCRIPT_LOCAL_URL=http://<this-machine-ip>:8765

Supported endpoints:
    GET /health                 — liveness check, returns {"status": "ok"}
    GET /transcript?url=<url>&lang=<lang>
                                — returns {"segments": [{"start": float, "text": str}]}
                                  or {"error": "message"} with HTTP 422/500

Dependencies:
    youtube-transcript-api>=0.6
    flask>=2.0
"""
from __future__ import annotations

import argparse
import re
import urllib.parse

try:
    from flask import Flask, request, jsonify
except ImportError:
    raise SystemExit("Run: pip install flask youtube-transcript-api")

try:
    from youtube_transcript_api import YouTubeTranscriptApi, NoTranscriptFound, VideoUnavailable
except ImportError:
    raise SystemExit("Run: pip install youtube-transcript-api")

app = Flask(__name__)

_YT_ID_RE = re.compile(
    r"(?:v=|youtu\.be/|embed/|shorts/)([A-Za-z0-9_-]{11})"
)


def _extract_video_id(url: str) -> str | None:
    m = _YT_ID_RE.search(url)
    return m.group(1) if m else None


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.get("/transcript")
def transcript():
    url = request.args.get("url", "")
    lang = request.args.get("lang", "en")

    if not url:
        return jsonify({"error": "missing ?url= parameter"}), 400

    video_id = _extract_video_id(url)
    if not video_id:
        return jsonify({"error": f"could not extract YouTube video ID from: {url}"}), 422

    try:
        raw = YouTubeTranscriptApi.get_transcript(video_id, languages=[lang, "en"])
    except NoTranscriptFound:
        return jsonify({"error": f"no transcript found for video {video_id} in lang={lang}"}), 422
    except VideoUnavailable:
        return jsonify({"error": f"video {video_id} is unavailable"}), 422
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    segments = [{"start": float(item["start"]), "text": item["text"]} for item in raw]
    return jsonify({"segments": segments, "video_id": video_id, "lang": lang})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local YouTube transcript proxy")
    parser.add_argument("--host", default="0.0.0.0",
                        help="Bind host (default 0.0.0.0 = all interfaces)")
    parser.add_argument("--port", type=int, default=8765,
                        help="Port to listen on (default 8765)")
    args = parser.parse_args()

    print(f"\n  Local transcript proxy running on http://{args.host}:{args.port}")
    print(f"  Health check:  http://localhost:{args.port}/health")
    print(f"  Test:          http://localhost:{args.port}/transcript?url=https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    print(f"\n  In the pipeline's .env, set:")
    print(f"    TRANSCRIPT_PROVIDER  = local")
    print(f"    TRANSCRIPT_LOCAL_URL = http://<this-machine-ip>:{args.port}")
    print()

    app.run(host=args.host, port=args.port)
