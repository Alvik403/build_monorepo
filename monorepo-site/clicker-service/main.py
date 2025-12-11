from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict

app = FastAPI(title="Clicker Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory storage for clicks
click_counter: Dict[str, int] = {"total_clicks": 0}

class ClickRequest(BaseModel):
    user_id: str
    clicks: int = 1

@app.get("/")
def read_root():
    return {
        "service": "clicker",
        "total_clicks": click_counter["total_clicks"],
        "endpoints": {
            "click": "POST /click",
            "stats": "GET /stats",
            "reset": "POST /reset"
        }
    }

@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "clicker"}

@app.get("/stats")
def get_stats():
    return click_counter

@app.post("/click")
def add_click(request: ClickRequest):
    click_counter["total_clicks"] += request.clicks
    if request.user_id not in click_counter:
        click_counter[request.user_id] = 0
    click_counter[request.user_id] += request.clicks
    
    return {
        "message": "Click registered",
        "user_id": request.user_id,
        "user_clicks": click_counter[request.user_id],
        "total_clicks": click_counter["total_clicks"]
    }

@app.post("/reset")
def reset_counter():
    global click_counter
    click_counter = {"total_clicks": 0}
    return {"message": "Counter reset"}