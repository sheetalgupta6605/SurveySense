# from functools import lru_cache
# from pathlib import Path
# from typing import List
# from urllib.parse import quote_plus

# from pydantic_settings import BaseSettings, SettingsConfigDict


# BASE_DIR = Path(__file__).resolve().parent.parent.parent


# class Settings(BaseSettings):
#     APP_NAME: str = "Smart Survey & Live Field Survey Management System"
#     ENVIRONMENT: str = "development"
#     DEBUG: bool = True

#     DB_HOST: str = "127.0.0.1"
#     DB_PORT: int = 3306
#     DB_USER: str = "root"
#     DB_PASSWORD: str = ""
#     DB_NAME: str = "smart_survey"

#     JWT_SECRET_KEY: str = "dev-secret-change-in-production"
#     JWT_ALGORITHM: str = "HS256"
#     ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

#     FRONTEND_URL: str = "http://localhost:5173"
#     CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
#     GOOGLE_CLIENT_ID: str = ""
#     GOOGLE_CLIENT_SECRET: str = ""
#     GOOGLE_REDIRECT_URI: str = ""
#     GOOGLE_TOKEN_ENCRYPTION_KEY: str = ""

#     SMTP_HOST: str = ""
#     SMTP_PORT: int = 587
#     SMTP_USER: str = ""
#     SMTP_PASSWORD: str = ""
#     SMTP_FROM_EMAIL: str = "noreply@smartsurvey.com"
#     SMTP_FROM_NAME: str = "Smart Survey System"
#     SMTP_USE_TLS: bool = True

#     DEFAULT_ADMIN_NAME: str = "System Administrator"
#     DEFAULT_ADMIN_EMAIL: str = "admin@smartsurvey.com"
#     DEFAULT_ADMIN_PASSWORD: str = "Admin@123456"
#     DEFAULT_ADMIN_PHONE: str = "+919000000000"

#     UPLOAD_DIR: str = "uploads"
#     MAX_UPLOAD_SIZE_MB: int = 5

#     model_config = SettingsConfigDict(
#         env_file=str(BASE_DIR / ".env"),
#         env_file_encoding="utf-8",
#         extra="ignore",
#     )

#     # @property
#     # def database_url(self) -> str:
#     #     user = quote_plus(self.DB_USER)
#     #     password = quote_plus(self.DB_PASSWORD)
#     #     return (
#     #         f"mysql+pymysql://{user}:{password}@{self.DB_HOST}:{self.DB_PORT}"
#     #         f"/{self.DB_NAME}?charset=utf8mb4"
#     #     )

# @property
# def database_url(self) -> str:
#     user = quote_plus(self.DB_USER)
#     password = quote_plus(self.DB_PASSWORD)

#     database_url = (
#         f"mysql+pymysql://{user}:{password}@"
#         f"{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
#     )

#     # Enable TLS certificate verification for TiDB Cloud
#     if "tidbcloud.com" in self.DB_HOST:
#         ca_path = Path(__file__).resolve().parents[2] / "certs" / "tidb-ca.pem"

#         database_url += (
#             f"&ssl_ca={quote_plus(str(ca_path))}"
#             "&ssl_verify_cert=true"
#             "&ssl_verify_identity=true"
#         )

#     return database_url
#     @property
#     def cors_origins_list(self) -> List[str]:
#         return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

#     @property
#     def upload_path(self) -> Path:
#         p = Path(self.UPLOAD_DIR)
#         if not p.is_absolute():
#             p = BASE_DIR / p
#         p.mkdir(parents=True, exist_ok=True)
#         return p


# @lru_cache
# def get_settings() -> Settings:
#     return Settings()








from functools import lru_cache
from pathlib import Path
from typing import List
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    APP_NAME: str = "Smart Survey & Live Field Survey Management System"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "smart_survey"

    JWT_SECRET_KEY: str = "dev-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_PUBLIC_URL: str = ""
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""
    GOOGLE_TOKEN_ENCRYPTION_KEY: str = ""

    BREVO_API_KEY: str = ""
    BREVO_FROM_EMAIL: str = ""

    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = ""

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@smartsurvey.com"
    SMTP_FROM_NAME: str = "Smart Survey System"
    SMTP_USE_TLS: bool = True

    DEFAULT_ADMIN_NAME: str = "System Administrator"
    DEFAULT_ADMIN_EMAIL: str = "admin@smartsurvey.com"
    DEFAULT_ADMIN_PASSWORD: str = "Admin@123456"
    DEFAULT_ADMIN_PHONE: str = "+919000000000"

    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = 5

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def database_url(self) -> str:
        user = quote_plus(self.DB_USER)
        password = quote_plus(self.DB_PASSWORD)

        database_url = (
            f"mysql+pymysql://{user}:{password}@"
            f"{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
        )

        # Enable verified TLS for TiDB Cloud
        if "tidbcloud.com" in self.DB_HOST:
            ca_path = BASE_DIR / "certs" / "tidb-ca.pem"

            database_url += (
                f"&ssl_ca={quote_plus(str(ca_path))}"
                "&ssl_verify_cert=true"
                "&ssl_verify_identity=true"
            )

        return database_url

    @property
    def cors_origins_list(self) -> List[str]:
        # The deployed SurveySense frontend is trusted in addition to explicitly
        # configured origins. Match exact origins; never allow arbitrary sites.
        origins = [origin.strip().rstrip("/") for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
        frontend = self.FRONTEND_URL.strip().rstrip("/")
        if frontend and frontend not in origins:
            origins.append(frontend)
        deployed_frontend = "https://surveysense-frontend.onrender.com"
        if deployed_frontend not in origins:
            origins.append(deployed_frontend)
        return origins

    @property
    def upload_path(self) -> Path:
        path = Path(self.UPLOAD_DIR)

        if not path.is_absolute():
            path = BASE_DIR / path

        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
