from fastapi import APIRouter

from app.api.routes import invoice_routes, upload_routes, webhook_routes

api_router = APIRouter()
api_router.include_router(webhook_routes.router)
api_router.include_router(invoice_routes.router)
api_router.include_router(upload_routes.router)
