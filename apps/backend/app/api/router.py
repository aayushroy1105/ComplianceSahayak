from fastapi import APIRouter
from app.api.routes import auth, users, inspections, manufacturers, analytics

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(inspections.router, prefix="/inspections", tags=["inspections"])
api_router.include_router(manufacturers.router, prefix="/manufacturers", tags=["manufacturers"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])

from app.api.routes import workflow
api_router.include_router(workflow.router, prefix="/inspections", tags=["workflow"])

from app.core.config import settings

if settings.REMEDIATION_REVIEW_ENABLED:
    from app.api.routes import remediation
    api_router.include_router(remediation.router, prefix="/inspections", tags=["remediation review"])

if settings.SHADOW_EVALUATION_ENABLED:
    from app.api.routes import shadow
    api_router.include_router(shadow.router, prefix="/inspections", tags=["shadow evaluation"])
