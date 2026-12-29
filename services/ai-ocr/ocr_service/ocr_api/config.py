from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "SIH OCR Service"
    VERSION: str = "0.1.0"
    PORT: int = 8001

    OCR_ENGINE: str = "onnxruntime"  # "paddle" selects Paddle inference; both use PP-OCRv6 medium
    OCR_ENHANCED: bool = True
    OCR_PASS1_MAX_SIDE: int = 1280
    OCR_CROP_MAX_DIM: int = 1280
    OCR_TILE_MIN_LONG_SIDE: int = 2000
    OCR_TILE_SIZE: int = 1280
    OCR_TILE_OVERLAP: float = 0.2
    OCR_MAX_TILES: int = 4
    OCR_MAX_ROI_RETRIES: int = 4
    OCR_ROI_UPSCALE: float = 2.0
    OCR_TIME_BUDGET_S: float = 25.0
    OCR_SMALL_TEXT_FRAC: float = 0.012
    OCR_LOWRES_MAX_SIDE: int = 448  # second look at the whole photo, reduced; 0 = off
    
    class Config:
        env_file = ".env"

settings = Settings()
