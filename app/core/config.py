from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables (or a .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://ticketing:ticketing@localhost:5432/ticketing"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "dev-only-secret-change-me-in-prod-minimum-32-bytes!!"
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 60
    admin_email: str = "admin@ticketing.local"
    admin_password: str = "Admin@12345"
    booking_hold_minutes: int = 10   # how long a PENDING booking reserves its seat


settings = Settings()
