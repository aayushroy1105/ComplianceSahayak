from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List
from urllib.parse import urlsplit
from sqlalchemy.engine import URL

class Settings(BaseSettings):
    PROJECT_NAME: str = "Legal Metrology Packaged Commodity Compliance System"
    API_V1_STR: str = "/api/v1"
    
    # SECURITY WARNING: don't run with debug turned on in production!
    DEBUG: bool = False
    
    # Authentication
    SECRET_KEY: str = Field(min_length=1)  # environment or .env; there is no default
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8  # 8 days
    
    # PostgreSQL
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = Field(min_length=1)  # environment or .env; there is no default
    POSTGRES_DB: str = "sih_db"
    POSTGRES_PORT: int = 5432
    
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        return self._database_uri("postgresql+asyncpg")
        
    @property
    def SYNC_SQLALCHEMY_DATABASE_URI(self) -> str:
        return self._database_uri("postgresql")

    def _database_uri(self, driver: str) -> str:
        return URL.create(driver, username=self.POSTGRES_USER, password=self.POSTGRES_PASSWORD,
                          host=self.POSTGRES_SERVER, port=self.POSTGRES_PORT,
                          database=self.POSTGRES_DB).render_as_string(hide_password=False)

    # AI Service Configuration
    AI_SERVICE_URL: str = "http://localhost:8002"
    AI_CONNECT_TIMEOUT: float = 5.0
    AI_READ_TIMEOUT: float = 600.0
    MOCK_AI: bool = False
    REMEDIATION_REVIEW_ENABLED: bool = False
    DEMO_DOSSIER_DELETE_ENABLED: bool = False
    SHADOW_EVALUATION_ENABLED: bool = False
    SHADOW_MAPPING_PATH: str | None = None
    SHADOW_MAPPING_SHA256: str | None = None

    # CORS
    BACKEND_CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Image Upload Configuration
    UPLOAD_DIR: str = "uploads"
    @property
    def ABSOLUTE_UPLOAD_DIR(self) -> str:
        from pathlib import Path
        base_dir = Path(__file__).resolve().parent.parent.parent
        return str(base_dir / self.UPLOAD_DIR)
        
    MAX_IMAGE_SIZE_MB: int = 5
    ALLOWED_IMAGE_TYPES: list = ["image/jpeg", "image/png", "image/webp"]
    ALLOWED_IMAGE_EXTENSIONS: list = [".jpg", ".jpeg", ".png", ".webp"]

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")

    def validate_production(self):
        if self.DEMO_DOSSIER_DELETE_ENABLED:
            raise RuntimeError("Dossier deletion is restricted to the local demo")
        # The first value is a former built-in default, still readable in git history.
        if (len(self.SECRET_KEY) < 32 or self.SECRET_KEY == "a-very-secret-key-change-in-production"
                or self.SECRET_KEY.startswith("your-")):
            raise RuntimeError("Configure a unique production SECRET_KEY")
        if self.POSTGRES_PASSWORD == "your-secure-password":
            raise RuntimeError("Configure a production database password")
        if self.DEBUG or self.MOCK_AI:
            raise RuntimeError("Disable DEBUG and MOCK_AI in production")
        if not self.BACKEND_CORS_ORIGINS or any(
            origin.scheme != "https" or not origin.hostname or origin.username or origin.password
            or origin.path or origin.query or origin.fragment
            for origin in map(urlsplit, self.BACKEND_CORS_ORIGINS)
        ):
            raise RuntimeError("Configure exact HTTPS frontend origins for production")

settings = Settings()
