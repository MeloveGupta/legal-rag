from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr | None = None
    """Postgres connection string. Without it the API serves the invented sample Act."""

    cloudflare_account_id: str | None = None
    cloudflare_api_token: SecretStr | None = None
    cloudflare_model: str = "@cf/google/gemma-4-26b-a4b-it"

    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"
    """Used when Cloudflare is out of quota or fails."""

    questions_per_visitor: int = 20
    """New answers for one visitor in a day. Repeated questions do not count."""
