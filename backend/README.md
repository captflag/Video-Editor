```markdown
# Backend — FastAPI + ffmpeg Video Renderer

Requirements:
- Python 3.8+
- ffmpeg and ffprobe installed on the host (system packages)
  - On macOS: brew install ffmpeg
  - On Ubuntu: sudo apt update && sudo apt install -y ffmpeg
- (Optional) Docker to run the backend container (image must have ffmpeg to actually render)

Install:
- cd backend
- python -m venv .venv
- source .venv/bin/activate
- pip install -r requirements.txt

Run:
- uvicorn main:app --reload --host 0.0.0.0 --port 8000

API:
- POST /upload
  - multipart/form-data fields:
    - video: file (required)
    - metadata: JSON string (required) — see example below
  - returns: { "job_id": "<uuid>" }

- GET /status/{job_id} -> { job_id, status, progress, error }
- GET /result/{job_id} -> serves final video (if ready)

Example metadata JSON (string in form field):
{
  "overlays": [
    { "id":"1", "type":"text", "content":"Hello world", "x":10, "y":10, "start_time":0, "end_time":4, "font_size":36 },
    { "id":"2", "type":"image", "content":"uploads/some-image.png", "x":100, "y":50, "start_time":5, "end_time":10 }
  ]
}

Notes:
- The current implementation expects image/video overlay contents to either be accessible paths on server or URLs that ffmpeg can read.
- For production, add robust storage, authentication, queueing (e.g., Celery/RQ), and persistent job state.
- ffmpeg command building is simplistic and intended as a starter scaffold.