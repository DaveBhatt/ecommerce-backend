from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.cart import router as cart_router
from app.api.v1.category import router as category_router
from app.api.v1.orders import router as orders_router
from app.api.v1.products import router as product_router
from app.api.v1.users import router as users_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(category_router)
api_router.include_router(users_router)
api_router.include_router(product_router)
api_router.include_router(cart_router)
api_router.include_router(orders_router)
