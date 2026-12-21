"""Screen management API routes."""

from drivers.routers.screens.routes import router
from drivers.routers.screens.websocket_routes import router as websocket_router

router.include_router(websocket_router)

__all__ = ["router"]
