from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
import json
import logging
from typing import Dict, Any

from app.schemas import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    OpenAICompatibleRequest
)
from app.services import ChatService

router = APIRouter(tags=["Chat"])
logger = logging.getLogger(__name__)

@router.post("/chat/completion", response_model=ChatCompletionResponse)
async def chat_completion(request: ChatCompletionRequest):
    """
    Чат-комплетирование с моделью
    
    Отправляет запрос к выбранной модели и возвращает ответ.
    Поддерживает историю сообщений и настройки модели.
    """
    try:
        response = await ChatService.chat_completion(request)
        return response
    except Exception as e:
        logger.error(f"Chat completion error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Chat completion failed: {str(e)}"
        )

@router.post("/chat/completion/stream")
async def chat_completion_stream(request: ChatCompletionRequest):
    """
    Потоковое чат-комплетирование
    
    Возвращает ответ в формате Server-Sent Events (SSE).
    Каждая часть ответа отправляется по мере генерации.
    """
    try:
        async def event_generator():
            async for chunk in ChatService.chat_completion_stream(request):
                yield chunk
        
        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"  # Для nginx
            }
        )
    except Exception as e:
        logger.error(f"Stream chat completion error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Stream chat completion failed: {str(e)}"
        )

@router.post("/chat/openai/completion")
async def openai_compatible_completion(
    request: OpenAICompatibleRequest,
    raw_request: Request
):
    """
    OpenAI-совместимый endpoint
    
    Поддерживает тот же формат запросов и ответов, что и OpenAI API.
    Полезно для интеграции с существующими клиентами OpenAI.
    """
    try:
        # Проверяем, нужен ли потоковый ответ
        if request.stream:
            async def openai_stream_generator():
                async for chunk in ChatService.openai_compatible_completion(request):
                    if isinstance(chunk, str):
                        yield chunk
                    else:
                        # Если сервис вернул не генератор
                        yield f"data: {json.dumps(chunk)}\n\n"
                yield "data: [DONE]\n\n"
            
            return StreamingResponse(
                openai_stream_generator(),
                media_type="text/event-stream"
            )
        else:
            response = await ChatService.openai_compatible_completion(request)
            return response
            
    except Exception as e:
        logger.error(f"OpenAI compatible completion error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"OpenAI compatible completion failed: {str(e)}"
        )

@router.get("/chat/models")
async def get_chat_models():
    """
    Получение списка моделей, доступных для чата
    
    Аналогично /api/v1/models/, но возвращает упрощенный список
    для выбора в интерфейсе чата.
    """
    try:
        from app.services import ModelService
        result = await ModelService.list_models()
        
        # Форматируем для чат-интерфейса
        chat_models = [
            {
                "id": model["name"],
                "name": model["name"].split(":")[0],  # Убираем тег версии
                "description": f"Model: {model['name']}",
                "size": model.get("size", 0)
            }
            for model in result.get("models", [])
        ]
        
        return {
            "object": "list",
            "data": chat_models
        }
    except Exception as e:
        logger.error(f"Error getting chat models: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get chat models: {str(e)}"
        )