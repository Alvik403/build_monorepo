from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles  # ДОБАВИТЬ ЭТО
from pydantic import BaseModel
from typing import Optional, List
import httpx
import os

app = FastAPI(title="Ollama Service")

# Получаем путь к текущей директории
current_dir = os.path.dirname(os.path.abspath(__file__))

# Добавляем CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # В продакшене заменить на конкретные домены
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Конфигурация
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://ollama:11434")

# Монтируем статические файлы (если они есть)
static_dir = os.path.join(current_dir, "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

class ChatMessage(BaseModel):
    role: str  # "user" или "assistant"
    content: str

class ChatRequest(BaseModel):
    model: str = "llama2"  # Модель по умолчанию
    messages: List[ChatMessage]
    stream: bool = False  # Потоковый ответ или нет

class GenerateRequest(BaseModel):
    model: str = "llama2"
    prompt: str
    stream: bool = False

# Главная страница - возвращаем HTML
@app.get("/", response_class=HTMLResponse)
async def read_root():
    with open("static/ollama.html", "r", encoding="utf-8") as f:
        html_content = f.read()
    return HTMLResponse(content=html_content)

@app.get("/health")
async def health_check():
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{OLLAMA_URL}/api/tags", timeout=5.0)
            if response.status_code == 200:
                return {
                    "status": "healthy",
                    "service": "ollama",
                    "ollama_connected": True
                }
            else:
                return {
                    "status": "degraded",
                    "service": "ollama",
                    "ollama_connected": False,
                    "error": f"Ollama API returned {response.status_code}"
                }
    except Exception as e:
        return {
            "status": "unhealthy",
            "service": "ollama",
            "ollama_connected": False,
            "error": str(e)
        }

@app.get("/api/tags")
async def get_models():
    """Получить список доступных моделей"""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{OLLAMA_URL}/api/tags")
            response.raise_for_status()
            return response.json()
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot connect to Ollama: {str(e)}"
        )
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Ollama API error: {str(e)}"
        )

@app.post("/api/chat")
async def chat_completion(request: ChatRequest):
    """Отправить сообщение в чат"""
    try:
        ollama_request = {
            "model": request.model,
            "messages": [msg.dict() for msg in request.messages],
            "stream": request.stream
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json=ollama_request,
                timeout=60.0
            )
            response.raise_for_status()
            
            return response.json()
                
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot connect to Ollama: {str(e)}"
        )
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Ollama API error: {str(e)}"
        )

@app.post("/api/generate")
async def generate_text(request: GenerateRequest):
    """Сгенерировать текст по промпту"""
    try:
        ollama_request = {
            "model": request.model,
            "prompt": request.prompt,
            "stream": request.stream
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{OLLAMA_URL}/api/generate",
                json=ollama_request,
                timeout=60.0
            )
            response.raise_for_status()
            
            return response.json()
                
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot connect to Ollama: {str(e)}"
        )
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Ollama API error: {str(e)}"
        )

@app.get("/api/version")
async def get_ollama_version():
    """Получить версию Ollama"""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{OLLAMA_URL}/api/version")
            response.raise_for_status()
            return response.json()
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot connect to Ollama: {str(e)}"
        )
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Ollama API error: {str(e)}"
        )