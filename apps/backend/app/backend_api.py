import asyncio
import os

from fastapi import Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.api.dependencies import get_db
from app.core.config import settings
from app.api.router import api_router
from app.clients.ai_client import AIServiceClient
from app.services.legal_ruleset import SUPPORTED_VERSIONS, active_ruleset

if os.getenv("ENVIRONMENT") == "production":
    settings.validate_production()

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

# CSRF Middleware for state-changing requests
@app.middleware("http")
async def csrf_origin_validation(request: Request, call_next):
    if request.method in ["POST", "PUT", "PATCH", "DELETE"]:
        origin = request.headers.get("origin")
        trusted_origins = settings.BACKEND_CORS_ORIGINS
        
        # Allow requests without Origin (e.g. non-browser API clients, tests)
        # or requests with a trusted Origin
        if origin is not None and origin not in trusted_origins:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "CSRF origin validation failed"}
            )
    response = await call_next(request)
    if request.url.path.startswith(f"{settings.API_V1_STR}/"):
        response.headers["Cache-Control"] = "no-store"
    return response

# Set all CORS enabled origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(settings.ABSOLUTE_UPLOAD_DIR, exist_ok=True)

app.include_router(api_router, prefix=settings.API_V1_STR)

@app.get("/api/v1/health")
async def health_check():
    return {"status": "alive"}


@app.get("/api/v1/ready")
async def readiness_check(db=Depends(get_db)):
    try:
        async with asyncio.timeout(5):
            if await active_ruleset(db) in SUPPORTED_VERSIONS and await AIServiceClient().health_check():
                return {"status": "ready"}
    except Exception:
        # Readiness is public. Never disclose connection or configuration errors.
        pass
    return JSONResponse(status_code=503, content={"status": "unavailable"})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
