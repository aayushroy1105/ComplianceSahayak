from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # App Settings
    PROJECT_NAME: str = "Legal Metrology AI Service"
    VERSION: str = "0.1.0"
    
    # Flags
    MOCK_AI: bool = False
    
    # OCR Integration
    OCR_SERVICE_URL: str = "http://localhost:8001"
    OCR_TIMEOUT: int = 30
    
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
