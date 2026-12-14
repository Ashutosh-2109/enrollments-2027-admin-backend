from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    """Application settings loaded from environment variables / `.env`.

    Attributes:
        app_env (str): The application runtime environment.
            Defaults to "development".

        port (int): The port on which the application server runs.
            Defaults to 8000.

        cors_origins (str): A comma-separated list of allowed origins
            for Cross-Origin Resource Sharing (CORS).
            Defaults to "http://localhost:8080".

        firebase_project_id (str): The Firebase project identifier.
            Defaults to an empty string.

        google_application_credentials (str | None): Path to the
            Google Application Credentials JSON file.
            Defaults to None.

        firebase_credentials_json (str | None): Firebase service account
            credentials provided as a JSON string.
            Defaults to None.

        allowed_email_domains (str): A comma-separated list of email
            domains permitted for application access.
            Defaults to "vitstudent.ac.in".
    """

    app_env: str = "development"
    port: int = 8000

    cors_origins: str = "http://localhost:8080"

    firebase_project_id: str = ""
    google_application_credentials: str | None = None
    firebase_credentials_json: str | None = None

    allowed_email_domains: str = "vitstudent.ac.in"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_email_domain_list(self) -> list[str]:
        return [
            domain.strip().lower()
            for domain in self.allowed_email_domains.split(",")
            if domain.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    """
    Fetch the settings as configured in the above class
    """
    return Settings()
