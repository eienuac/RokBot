from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import os
import threading

# Import the shared state
from core.app_state import active_bots

app = FastAPI()

# Allow CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Endpoints
@app.get("/api/status")
def get_status():
    return active_bots

# We can add start/stop endpoints later by communicating with the main loop
# but for now, we will just read the status

# Serve frontend static files
dashboard_dir = os.path.join(os.path.dirname(__file__), "dashboard")
if not os.path.exists(dashboard_dir):
    os.makedirs(dashboard_dir)

app.mount("/static", StaticFiles(directory=dashboard_dir), name="static")

@app.get("/")
def read_root():
    index_path = os.path.join(dashboard_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Dashboard not found."}

def run_server():
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="error")

def start_web_server():
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    return server_thread

if __name__ == "__main__":
    run_server()
