from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # App Settings
    PROJECT_NAME: str = "Legal Metrology AI Service"
    VERSION: str = "0.1.0"
    
    # Flags
    MOCK_AI: bool = False
    
    # OCR Integration
    OCR_SERVICE_URL: str = "http://localhost:8001"
    # Each outer limit must exceed the inner worst case:
    # OCR pass 1 plus its 25 s recovery budget < OCR_TIMEOUT
    # < AI_REQUEST_BUDGET_S + OCR_TIMEOUT < backend AI_READ_TIMEOUT < demo proxy timeout.
    OCR_TIMEOUT: int = 90
    AI_REQUEST_BUDGET_S: int = 480  # no new photo or recovery stage starts after this
    
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
