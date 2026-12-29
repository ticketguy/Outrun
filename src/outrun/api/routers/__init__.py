"""API routers for Outrun."""

from .assets import router as assets_router
from .events import router as events_router
from .health import router as health_router
from .instruments import router as instruments_router
from .issuers import router as issuers_router
from .markets import router as markets_router
from .observations import router as observations_router
from .search import router as search_router
from .sources import router as sources_router
from .venues import router as venues_router

__all__ = [
    "assets_router",
    "events_router",
    "health_router",
    "instruments_router",
    "issuers_router",
    "markets_router",
    "observations_router",
    "search_router",
    "sources_router",
    "venues_router",
]
