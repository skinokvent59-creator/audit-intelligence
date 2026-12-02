from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Audit Intelligence"
    app_env: str = "development"
    secret_key: str = "dev-only-change-this-secret"
    database_url: str = "sqlite:///./audit_intelligence.db"
    admin_email: str = "admin@example.com"
    admin_password: str = "ChangeMe123!"
    sync_interval_hours: int = 12

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.app_env.lower() == "production":
            if len(self.secret_key) < 32 or self.secret_key == "dev-only-change-this-secret":
                raise ValueError("SECRET_KEY must be a unique random value of at least 32 characters in production")
            if len(self.admin_password) < 14 or self.admin_password == "ChangeMe123!":
                raise ValueError("ADMIN_PASSWORD must be unique and at least 14 characters in production")
            if self.database_url.startswith("sqlite"):
                raise ValueError("Production must use PostgreSQL; SQLite is not supported for deployment")
        return self


settings = Settings()
