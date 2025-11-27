import os
import uuid
import shutil
import threading
import subprocess
import json
import re
from typing import Dict, Any, List

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from models import Overlay
from fastapi.middleware.cors import CORSMiddleware

UPLOAD_DIR = 'uploads'
OUTPUT_DIR = 'outputs'
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

app = FastAPI(title="Video Render Backend")

# Enable CORS for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Simple in-memory job store. For production, replace with persistent DB or queue.
jobs: Dict[str, Dict[str, Any]] = {}

def _get_duration_seconds(path: str) -> float:
    """Get duration using ffprobe."""
    try:
        cmd = [
            'ffprobe', '-v', 'error', '-show_entries',
            'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', path
        ]
        p = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(p.stdout.strip())
    except Exception:
        return 0.0

def _parse_ffmpeg_time(stderr_line: str) -> float:
    # parse 'time=00:00:05.00' pattern
    m = re.search(r'time=(\d+):(\d+):([\d.]+)', stderr_line)
    if not m:
        return None
    hh, mm, ss = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return hh*3600 + mm*60 + ss

def _run_render(job_id: str, input_video_path: str, metadata: Dict[str, Any], asset_files: List[str]):
    """
    Build ffmpeg command with overlays:
    - Input 0 = main video
    - Additional inputs = overlay images/videos (if provided as uploaded files)
    - overlay text via drawtext with enable between(t,start,end)
    - overlay images/videos via overlay filter with enable
    """
    jobs[job_id]['status'] = 'processing'
    jobs[job_id]['progress'] = 0.0
    overlays: List[Dict] = metadata.get('overlays', [])

    # map overlay content that are uploaded asset filenames -> index map for extra ffmpeg inputs
    extra_inputs = []
    for asset in asset_files:
        extra_inputs.append(asset)

    cmd = ['ffmpeg', '-y', '-hide_banner', '-nostats', '-i', input_video_path]

    # For overlays whose content is a server-side file (uploaded), append as extra input
    overlay_input_map = {}
    next_input_index = 1
    for ov in overlays:
        if ov['type'] in ('image', 'video'):
            # if content is a local path (starts with uploads/), use it
            c = ov['content']
            if os.path.exists(c):
                cmd += ['-i', c]
                overlay_input_map[ov['id']] = next_input_index
                next_input_index += 1
            else:
                # If content is a URL, we rely on ffmpeg to read URLs if allowed, or we skip
                # For now, pass URL as input (ffmpeg can handle http if compiled with curl)
                # But primary expected flow is uploaded resources
                cmd += ['-i', c]
                overlay_input_map[ov['id']] = next_input_index
                next_input_index += 1

    # Build filter_complex
    filter_parts = []
    current_stream = '[0:v]'
    stream_idx = 0
    last_stream = current_stream
    # We'll progressively overlay onto video
    for i, ov in enumerate(overlays):
        if ov['type'] == 'text':
            # drawtext works directly on last stream
            txt = ov['content'].replace(":", "\\:").replace("'", "\\'")
            fontcolor = ov.get('color', 'white')
            fontsize = ov.get('font_size', 24)
            enable = f"between(t,{ov['start_time']},{ov['end_time']})"
            draw = f"{last_stream}drawtext=text='{txt}':x={ov.get('x',30)}:y={ov.get('y',30)}:fontsize={fontsize}:fontcolor={fontcolor}:enable='{enable}'[v{stream_idx+1}]"
            filter_parts.append(draw)
            last_stream = f"[v{stream_idx+1}]"
            stream_idx += 1
        elif ov['type'] in ('image', 'video'):
            input_idx = overlay_input_map.get(ov['id'], None)
            if input_idx is None:
                # skip if no input
                continue
            # overlay filter needs two inputs: base and overlay-input
            enable = f"between(t,{ov['start_time']},{ov['end_time']})"
            overlay_filter = f"{last_stream}[{input_idx}:v]overlay=x={ov.get('x',30)}:y={ov.get('y',30)}:enable='{enable}'[v{stream_idx+1}]"
            filter_parts.append(overlay_filter)
            last_stream = f"[v{stream_idx+1}]"
            stream_idx += 1

    # If no filters, just copy
    filter_complex = ';'.join(filter_parts) if filter_parts else None

    output_file = os.path.join(OUTPUT_DIR, f"{job_id}.mp4")

    ffmpeg_cmd = list(cmd)
    if filter_complex:
        ffmpeg_cmd += ['-filter_complex', filter_complex, '-map', last_stream, '-map', '0:a?', '-c:v', 'libx264', '-c:a', 'aac', '-movflags', '+faststart', output_file]
    else:
        # simple copy if no overlays
        ffmpeg_cmd += ['-c', 'copy', output_file]

    # Get duration of input to compute progress
    total_dur = _get_duration_seconds(input_video_path) or 1.0

    # Run ffmpeg and parse stderr time= to estimate progress
    proc = subprocess.Popen(ffmpeg_cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    try:
        # read stderr lines
        for line in proc.stderr:
            # parse time=
            t = _parse_ffmpeg_time(line)
            if t is not None and total_dur > 0:
                progress = min(100.0, (t / total_dur) * 100.0)
                jobs[job_id]['progress'] = round(progress, 2)
        proc.wait()
        if proc.returncode == 0:
            jobs[job_id]['status'] = 'done'
            jobs[job_id]['progress'] = 100.0
            jobs[job_id]['output'] = output_file
        else:
            jobs[job_id]['status'] = 'failed'
            jobs[job_id]['error'] = f"ffmpeg failed with code {proc.returncode}"
    except Exception as e:
        jobs[job_id]['status'] = 'failed'
        jobs[job_id]['error'] = str(e)
    finally:
        try:
            proc.kill()
        except Exception:
            pass

@app.post("/render")
@app.post("/upload")
async def upload(video: UploadFile = File(...), metadata: str = Form(...)):
    """
    Accepts:
    - video (file)
    - metadata (form field, JSON string with overlays list)
    Returns: { "job_id": "..." }
    Overlay metadata example:
    {
      "overlays": [
        { "id":"1", "type":"text", "content":"Hello", "x":10, "y":10, "start_time":0, "end_time":3 },
        { "id":"2", "type":"image", "content":"uploads/abc.png", "x":50, "y":50, "start_time":2, "end_time":6 }
      ]
    }
    For image/video overlays you can either:
    1) Upload them separately and set "content" to the saved path (preferred), OR
    2) Provide a remote URL (ffmpeg must be compiled with network support)
    """
    try:
        metadata_obj = json.loads(metadata)
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid metadata JSON")

    job_id = str(uuid.uuid4())
    job_dir = os.path.join(UPLOAD_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    video_path = os.path.join(job_dir, video.filename)
    with open(video_path, "wb") as f:
        shutil.copyfileobj(video.file, f)

    # Save metadata and any referenced files (if they are data URIs or come from client later)
    # For now assume overlays content pointing to 'uploads/...' relative paths refer to files
    # If overlay content is a base64 or url, client should pre-upload or provide accessible URL
    jobs[job_id] = {
        'status': 'queued',
        'progress': 0.0,
        'input': video_path,
        'metadata': metadata_obj,
        'output': None,
        'error': None
    }

    # Collect overlay asset files to pass to ffmpeg (if overlays content refer to local paths)
    asset_files = []
    for ov in metadata_obj.get('overlays', []):
        if ov.get('type') in ('image', 'video'):
            c = ov.get('content')
            # If client included a path relative to the job uploads folder, resolve to absolute
            # Example: client might have uploaded overlay images in same request separately and returned paths 'uploads/{job_id}/img.png'
            if isinstance(c, str) and os.path.exists(c):
                asset_files.append(c)
            # else: if client gave data uri or http url, we just pass that string to ffmpeg inputs

    # Launch rendering in background
    thread = threading.Thread(target=_run_render, args=(job_id, video_path, metadata_obj, asset_files), daemon=True)
    thread.start()

    return JSONResponse({"job_id": job_id})

@app.get("/status/{job_id}")
async def status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="job_id not found")
    j = jobs[job_id]
    return {
        "job_id": job_id,
        "status": j['status'],
        "progress": j.get('progress', 0.0),
        "error": j.get('error')
    }

@app.get("/result/{job_id}")
async def result(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="job_id not found")
    j = jobs[job_id]
    if j['status'] != 'done' or not j.get('output'):
        raise HTTPException(status_code=400, detail="Result not ready")
    return FileResponse(j['output'], filename=os.path.basename(j['output']), media_type='video/mp4')