from fastapi import APIRouter

from app.api.routes import admin, chat, conversations, models, system

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(system.router)
api_router.include_router(chat.router)
api_router.include_router(conversations.router)
api_router.include_router(models.router)
api_router.include_router(admin.router)
