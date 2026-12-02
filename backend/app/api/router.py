from fastapi import APIRouter

from app.api.routes import files, webhooks

api_router = APIRouter()
api_router.include_router(webhooks.router)
api_router.include_router(files.router)
