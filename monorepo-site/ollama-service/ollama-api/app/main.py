from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, StreamingResponse
from contextlib import asynccontextmanager
import httpx
import os
import json
from typing import List, Optional, AsyncGenerator, Union
from pydantic import BaseModel, Field
from loguru import logger
import asyncio
from pathlib import Path

# Настройка логгера
logger.add("logs/api.log", rotation="500 MB", retention="10 days")

# Модели Pydantic
class ModelPullRequest(BaseModel):
    model_name: str
    version: Optional[str] = "latest"

class ChatRequest(BaseModel):
    model: str
    prompt: str
    stream: Optional[bool] = False
    system: Optional[str] = None

class ChatStreamRequest(BaseModel):
    model: str
    prompt: str
    system: Optional[str] = None

class ModelInfo(BaseModel):
    name: str
    size: Optional[Union[int, str]] = None  # Изменено на Union[int, str]
    modified: Optional[str] = None
    digest: Optional[str] = None
    status: str = "loaded"

# Конфигурация
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
API_TIMEOUT = 300  # 5 минут для загрузки моделей

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Проверяем подключение к Ollama при старте"""
    logger.info("Checking Ollama connection...")
    
    max_retries = 30
    for i in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{OLLAMA_HOST}/api/tags")
                if response.status_code == 200:
                    logger.info(f"Connected to Ollama at {OLLAMA_HOST}")
                    break
        except Exception as e:
            if i < max_retries - 1:
                logger.warning(f"Ollama not ready, retrying... ({i+1}/{max_retries})")
                await asyncio.sleep(2)
            else:
                logger.error(f"Failed to connect to Ollama after {max_retries} retries: {e}")
    
    yield
    
    logger.info("Shutting down...")

app = FastAPI(
    title="Ollama API Service",
    description="API для работы с Ollama моделями",
    version="1.0.0",
    lifespan=lifespan
)

# HTTP клиент для Ollama
client = httpx.AsyncClient(
    base_url=OLLAMA_HOST,
    timeout=API_TIMEOUT,
    headers={"Content-Type": "application/json"}
)

@app.get("/")
async def root():
    return {
        "message": "Ollama API Service",
        "version": "1.0.0",
        "ollama_host": OLLAMA_HOST,
        "endpoints": {
            "GET /models": "Список доступных моделей",
            "POST /models/pull": "Загрузить модель",
            "POST /chat": "Общаться с моделью",
            "POST /chat/stream": "Стриминг ответа",
            "GET /models/{model_name}": "Информация о модели",
            "DELETE /models/{model_name}": "Удалить модель",
            "GET /health": "Проверка здоровья"
        }
    }

@app.get("/health")
async def health_check():
    """Проверка здоровья сервиса"""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            # Проверяем Ollama
            response = await client.get(f"{OLLAMA_HOST}/api/tags")
            ollama_status = "healthy" if response.status_code == 200 else "unhealthy"
            
            return {
                "status": "healthy",
                "ollama": ollama_status,
                "api": "running",
                "timestamp": asyncio.get_event_loop().time()
            }
    except Exception as e:
        return {
            "status": "unhealthy",
            "ollama": "unreachable",
            "api": "running",
            "error": str(e)
        }

def format_size(size_bytes: Union[int, str]) -> str:
    """Форматирует размер в читаемый вид"""
    try:
        if isinstance(size_bytes, str):
            size_bytes = int(size_bytes)
        
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} PB"
    except (ValueError, TypeError):
        return str(size_bytes)

@app.get("/models")
async def list_models():
    """Получить список всех доступных моделей"""
    try:
        response = await client.get("/api/tags")
        response.raise_for_status()
        
        models_data = response.json()
        models = []
        
        for model in models_data.get("models", []):
            size_value = model.get("size")
            # Форматируем размер для вывода
            formatted_size = format_size(size_value) if size_value else None
            
            models.append(ModelInfo(
                name=model.get("name"),
                size=formatted_size,  # Используем форматированный размер
                modified=model.get("modified_at", ""),
                digest=model.get("digest", ""),
                status="loaded"
            ))
        
        return models
        
    except httpx.RequestError as e:
        logger.error(f"Error connecting to Ollama: {e}")
        raise HTTPException(
            status_code=503,
            detail=f"Cannot connect to Ollama server at {OLLAMA_HOST}"
        )
    except httpx.HTTPStatusError as e:
        logger.error(f"Ollama API error: {e}")
        raise HTTPException(status_code=e.response.status_code, detail=str(e))
    except Exception as e:
        logger.error(f"Error listing models: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/models/pull")
async def pull_model(request: ModelPullRequest, background_tasks: BackgroundTasks):
    """Загрузить модель"""
    try:
        full_model_name = request.model_name
        if request.version and request.version != "latest":
            full_model_name = f"{request.model_name}:{request.version}"
        
        # Запускаем загрузку в фоне
        background_tasks.add_task(download_model_background, full_model_name)
        
        return {
            "message": f"Model {full_model_name} download started",
            "status": "queued",
            "model_name": request.model_name,
            "full_name": full_model_name,
            "note": "Check /models endpoint for progress"
        }
        
    except Exception as e:
        logger.error(f"Error starting model pull: {e}")
        raise HTTPException(status_code=500, detail=str(e))

async def download_model_background(full_model_name: str):
    """Фоновая задача для загрузки модели"""
    try:
        logger.info(f"Starting download of {full_model_name}")
        
        async with httpx.AsyncClient(base_url=OLLAMA_HOST, timeout=None) as bg_client:
            # Отправляем запрос на загрузку
            response = await bg_client.post(
                "/api/pull",
                json={"name": full_model_name},
                timeout=None  # Без таймаута для длительных операций
            )
            
            if response.status_code == 200:
                logger.info(f"Model {full_model_name} downloaded successfully")
            else:
                logger.error(f"Failed to download model {full_model_name}: {response.text}")
                
    except Exception as e:
        logger.error(f"Error in background download: {e}")

@app.post("/chat")
async def chat_with_model(request: ChatRequest):
    """Общаться с моделью (без стриминга)"""
    try:
        # Проверяем, существует ли модель
        try:
            response = await client.get("/api/tags")
            models_data = response.json()
            model_exists = any(
                model.get("name") == request.model 
                for model in models_data.get("models", [])
            )
            
            if not model_exists:
                raise HTTPException(
                    status_code=404,
                    detail=f"Model {request.model} not found. Pull it first using /models/pull"
                )
        except httpx.RequestError:
            raise HTTPException(
                status_code=503,
                detail="Cannot connect to Ollama server"
            )
        
        # Подготавливаем запрос
        chat_data = {
            "model": request.model,
            "prompt": request.prompt,
            "stream": False
        }
        
        if request.system:
            chat_data["system"] = request.system
        
        # Отправляем запрос
        response = await client.post("/api/generate", json=chat_data)
        response.raise_for_status()
        
        result = response.json()
        
        return {
            "model": request.model,
            "response": result.get("response", ""),
            "prompt": request.prompt,
            "total_duration": result.get("total_duration", 0),
            "load_duration": result.get("load_duration", 0),
            "prompt_eval_count": result.get("prompt_eval_count", 0),
            "prompt_eval_duration": result.get("prompt_eval_duration", 0),
            "eval_count": result.get("eval_count", 0),
            "eval_duration": result.get("eval_duration", 0)
        }
        
    except httpx.RequestError as e:
        logger.error(f"Network error in chat: {e}")
        raise HTTPException(status_code=503, detail="Cannot connect to Ollama server")
    except httpx.HTTPStatusError as e:
        logger.error(f"Ollama API error in chat: {e}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=e.response.text
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in chat: {e}")
        raise HTTPException(status_code=500, detail=str(e))

async def stream_response(model: str, prompt: str, system: Optional[str] = None) -> AsyncGenerator[str, None]:
    """Генератор для стриминга ответа"""
    try:
        chat_data = {
            "model": model,
            "prompt": prompt,
            "stream": True
        }
        
        if system:
            chat_data["system"] = system
        
        async with httpx.AsyncClient(base_url=OLLAMA_HOST, timeout=None) as stream_client:
            async with stream_client.stream("POST", "/api/generate", json=chat_data) as response:
                async for line in response.aiter_lines():
                    if line.strip():
                        try:
                            data = json.loads(line)
                            if "response" in data:
                                yield f"data: {json.dumps(data)}\n\n"
                            if data.get("done", False):
                                yield f"data: {json.dumps({'done': True})}\n\n"
                                break
                        except json.JSONDecodeError:
                            continue
        
    except Exception as e:
        yield f"data: {json.dumps({'error': str(e)})}\n\n"

@app.post("/chat/stream")
async def chat_stream(request: ChatStreamRequest):
    """Стриминг ответа от модели"""
    return StreamingResponse(
        stream_response(request.model, request.prompt, request.system),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

@app.get("/models/{model_name}")
async def get_model_info(model_name: str):
    """Получить информацию о конкретной модели"""
    try:
        # Сначала проверяем список моделей
        response = await client.get("/api/tags")
        models_data = response.json()
        
        for model in models_data.get("models", []):
            if model.get("name") == model_name:
                # Получаем детальную информацию
                info_response = await client.post(
                    "/api/show",
                    json={"name": model_name}
                )
                
                if info_response.status_code == 200:
                    info_data = info_response.json()
                    return {
                        "name": model_name,
                        "status": "loaded",
                        "details": info_data,
                        "metadata": {
                            "size": format_size(model.get("size", "")),
                            "modified": model.get("modified_at", ""),
                            "digest": model.get("digest", "")
                        }
                    }
        
        raise HTTPException(
            status_code=404,
            detail=f"Model {model_name} not found. Pull it first using /models/pull"
        )
        
    except httpx.RequestError as e:
        logger.error(f"Network error getting model info: {e}")
        raise HTTPException(status_code=503, detail="Cannot connect to Ollama server")
    except httpx.HTTPStatusError as e:
        logger.error(f"Ollama API error getting model info: {e}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=e.response.text
        )

@app.delete("/models/{model_name}")
async def delete_model(model_name: str):
    """Удалить модель"""
    try:
        # Для DELETE запросов используем data вместо json
        response = await client.request(
            "DELETE",
            "/api/delete",
            data=json.dumps({"name": model_name}),
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code == 200:
            return {"message": f"Model {model_name} deleted successfully"}
        else:
            error_data = response.json() if response.content else {}
            raise HTTPException(
                status_code=response.status_code,
                detail=error_data.get("error", "Unknown error")
            )
            
    except httpx.RequestError as e:
        logger.error(f"Network error deleting model: {e}")
        raise HTTPException(status_code=503, detail="Cannot connect to Ollama server")
    except httpx.HTTPStatusError as e:
        logger.error(f"Ollama API error deleting model: {e}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=e.response.text
        )
    except Exception as e:
        logger.error(f"Error deleting model: {e}")
        raise HTTPException(status_code=500, detail=str(e))