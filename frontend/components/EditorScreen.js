import React, { useState, useRef } from 'react';
import './EditorScreen.css';

/*
  EditorScreen (frontend-only preview):
  - Pick a video file from device
  - Add overlays (text, image, video) via simple forms
  - Each overlay has position (drag) and start/end time
  - A submit button posts the original video file and overlay metadata to the backend
*/

export default function EditorScreen() {
  const [video, setVideo] = useState(null);
  const [overlays, setOverlays] = useState([]);
  const [addingType, setAddingType] = useState(null);
  const [textValue, setTextValue] = useState('');
  const [startTime, setStartTime] = useState('0');
  const [endTime, setEndTime] = useState('3');
  const videoRef = useRef(null);

  const pickVideo = async () => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'video/*';
    input.onchange = (e) => {
      const file = e.target.files[0];
      if (file) {
        const uri = URL.createObjectURL(file);
        setVideo({ uri, name: file.name, size: file.size, file });
      }
    };
    input.click();
  };

  const addTextOverlay = () => {
    if (!textValue) {
      alert('Enter text first');
      return;
    }
    const overlay = {
      id: Date.now().toString(),
      type: 'text',
      content: textValue,
      x: 30,
      y: 30,
      start_time: parseFloat(startTime) || 0,
      end_time: parseFloat(endTime) || 3,
      color: 'white',
      font_size: 24,
    };
    setOverlays([...overlays, overlay]);
    setTextValue('');
    setAddingType(null);
  };

  const removeOverlay = (id) => {
    setOverlays(overlays.filter(o => o.id !== id));
  };

  const submitRender = async () => {
    if (!video) {
      alert('Please select a video first');
      return;
    }

    const formData = new FormData();
    formData.append('file', video.file, video.name);
    formData.append('metadata', JSON.stringify({ overlays }));

    try {
      const response = await fetch('http://localhost:8000/render', {
        method: 'POST',
        body: formData,
      });
      const data = await response.json();
      if (data.job_id) {
        alert(`Render started! Job ID: ${data.job_id}`);
      }
    } catch (error) {
      alert(`Error: ${error.message}`);
    }
  };

  return (
    <div className="editor-screen">
      <h1>Video Editor</h1>
      
      <div className="section">
        <h2>1. Select Video</h2>
        <button onClick={pickVideo} className="btn-primary">
          {video ? `Selected: ${video.name}` : 'Pick Video'}
        </button>
        {video && (
          <div className="video-preview">
            <video ref={videoRef} width="400" controls>
              <source src={video.uri} type="video/mp4" />
              Your browser does not support the video tag.
            </video>
          </div>
        )}
      </div>

      <div className="section">
        <h2>2. Add Overlays</h2>
        <div className="button-group">
          <button 
            onClick={() => setAddingType('text')} 
            className={`btn ${addingType === 'text' ? 'active' : ''}`}
          >
            Add Text
          </button>
          <button 
            onClick={() => setAddingType('image')} 
            className={`btn ${addingType === 'image' ? 'active' : ''}`}
            disabled
          >
            Add Image (Coming Soon)
          </button>
          <button 
            onClick={() => setAddingType('video')} 
            className={`btn ${addingType === 'video' ? 'active' : ''}`}
            disabled
          >
            Add Video (Coming Soon)
          </button>
        </div>

        {addingType === 'text' && (
          <div className="form">
            <input
              type="text"
              placeholder="Enter text"
              value={textValue}
              onChange={(e) => setTextValue(e.target.value)}
              className="form-input"
            />
            <input
              type="number"
              placeholder="Start time (s)"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              step="0.1"
              className="form-input"
            />
            <input
              type="number"
              placeholder="End time (s)"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              step="0.1"
              className="form-input"
            />
            <button onClick={addTextOverlay} className="btn-primary">
              Add Text Overlay
            </button>
          </div>
        )}
      </div>

      <div className="section">
        <h2>3. Overlays ({overlays.length})</h2>
        {overlays.length === 0 ? (
          <p className="empty-message">No overlays added yet</p>
        ) : (
          <div className="overlays-list">
            {overlays.map((overlay) => (
              <div key={overlay.id} className="overlay-item">
                <div className="overlay-info">
                  <strong>{overlay.type}</strong>: {overlay.content}
                  <br />
                  <small>Time: {overlay.start_time}s - {overlay.end_time}s</small>
                </div>
                <button 
                  onClick={() => removeOverlay(overlay.id)} 
                  className="btn-danger"
                >
                  Remove
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="section">
        <h2>4. Render</h2>
        <button onClick={submitRender} className="btn-primary btn-large">
          Submit for Rendering
        </button>
      </div>
    </div>
  );
}