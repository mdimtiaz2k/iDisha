from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "iDisha API"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str
    REDIS_URL: str = "redis://localhost:6379"
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "idisha_careers"

    GROQ_API_KEY: str = ""
    DEEPSEEK_API_KEY: str = ""
    HUGGINGFACE_API_KEY: str = ""
    DEFAULT_LLM_PROVIDER: str = "groq"
    DEFAULT_LLM_MODEL: str = "llama-3.1-70b-versatile"

    MSG91_API_KEY: str = ""
    MSG91_SENDER_ID: str = "IDISHA"

    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@idisha.in"
    MSG91_OTP_TEMPLATE_ID: str = ""

    FRONTEND_STUDENT_URL: str = "http://localhost:3000"
    FRONTEND_COUNSELOR_URL: str = "http://localhost:3001"
    FRONTEND_ADMIN_URL: str = "http://localhost:3002"
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:3002",
    ]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
