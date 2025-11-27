from pydantic import BaseModel
from typing import List, Optional, Literal

class Overlay(BaseModel):
    id: Optional[str]
    type: Literal['text', 'image', 'video']
    content: str  # for text: the string; for image/video: a URL or uploaded filename
    x: Optional[int] = 30
    y: Optional[int] = 30
    start_time: float
    end_time: float
    color: Optional[str] = "white"
    font_size: Optional[int] = 24

class UploadResponse(BaseModel):
    job_id: str