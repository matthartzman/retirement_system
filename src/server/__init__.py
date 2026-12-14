"""Local stdlib application package for the retirement dashboard/API."""
from __future__ import annotations

from .app_core import app, BASE_DIR, _bootstrap_workspace, _runtime_config

# Import route modules for registration. The order is the dispatch order (the first registered rule that matches a
# path wins), so keep it; each route's remote decision and write class is declared beside it (route_registry.py).
from . import base_routes as _base_routes
from . import workbook_routes as _workbook_routes
from . import runtime_routes as _runtime_routes
from . import holdings_routes as _holdings_routes
from . import pricing_routes as _pricing_routes
from . import plan_routes as _plan_routes
from . import plan_config_routes as _plan_config_routes
from . import rental_routes as _rental_routes
from . import strategy_asset_routes as _strategy_asset_routes
from . import housing_routes as _housing_routes
from . import ytd_routes as _ytd_routes
from . import sales_routes as _sales_routes
from . import cash_routes as _cash_routes
from . import reconcile_routes as _reconcile_routes
from . import attention_routes as _attention_routes
from . import spending_routes as _spending_routes
from . import plans_registry_routes as _plans_registry_routes
from . import import_export_routes as _import_export_routes
from . import admin_routes as _admin_routes
from . import monarch_routes as _monarch_routes
from . import draw_forecast_routes as _draw_forecast_routes

def create_app():
    """WSGI application factory."""
    return app

application = create_app()

__all__ = ["app", "application", "create_app"]
