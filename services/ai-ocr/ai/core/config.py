from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # App Settings
    PROJECT_NAME: str = "Legal Metrology AI Service"
    VERSION: str = "0.1.0"
    
    # Flags
    MOCK_AI: bool = False
    
    # OCR Integration
    OCR_SERVICE_URL: str = "http://localhost:8001"
    # OCR pass 1 plus its 25 s recovery budget fits inside OCR_TIMEOUT, and the backend
    # AI_READ_TIMEOUT and demo proxy timeout are longer than AI_REQUEST_BUDGET_S. The budget is
    # checked before each photo and recovery stage, not inside one, so a stage of several OCR
    # calls that starts late can still overrun the backend timeout on very large dossiers.
    OCR_TIMEOUT: int = 90
    AI_REQUEST_BUDGET_S: int = 480  # no new photo or recovery stage starts after this

    # Optional local vision model. Empty VLM_MODEL_DIR means off. It runs in its own process and venv,
    # inside what is left of AI_REQUEST_BUDGET_S.
    VLM_MODEL_DIR: str = ""
    VLM_PYTHON: str = str(Path(__file__).resolve().parents[2] / "vlm/venv/bin/python")
    VLM_WORKER: str = str(Path(__file__).resolve().parents[2] / "vlm/worker.py")
    VLM_TIMEOUT_S: int = 180
    
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
