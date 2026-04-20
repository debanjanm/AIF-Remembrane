from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve .env relative to the project root (two levels above this file)
# so it works regardless of the working directory when the server starts.
_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,   # OPENROUTER_API_KEY == openrouter_api_key
    )

    # ── OpenRouter ──────────────────────────────────────────────────────────────
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # Both LLM_MODEL and OPENROUTER_MODEL are accepted (first non-default wins)
    llm_model: str = "anthropic/claude-3-5-sonnet"
    openrouter_model: Optional[str] = None   # alias env var for llm_model
    embedding_model: str = "openai/text-embedding-3-small"
    embedding_dimensions: int = 1536

    # ── ChromaDB ────────────────────────────────────────────────────────────────
    chroma_persist_path: str = "./data/chroma"
    chroma_collection: str = "memories"

    # ── Neo4j AuraDB ────────────────────────────────────────────────────────────
    # AuraDB exports NEO4J_URI / NEO4J_USERNAME / NEO4J_PASSWORD / NEO4J_DATABASE.
    # Username and database name vary per instance — always use values from
    # the AuraDB console credentials panel, not assumed defaults.
    # Priority for auth user: NEO4J_AUTH_USER > NEO4J_USERNAME > "neo4j"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_auth_user: str = ""            # reads NEO4J_AUTH_USER
    neo4j_username: str = ""             # reads NEO4J_USERNAME (AuraDB fallback)
    neo4j_password: str = ""             # reads NEO4J_PASSWORD
    neo4j_database: str = ""             # reads NEO4J_DATABASE

    # ── FastAPI ─────────────────────────────────────────────────────────────────
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_secret_key: str = "change-me"
    api_key_auth_enabled: bool = False
    api_key: str = ""

    @model_validator(mode="after")
    def resolve_aliases(self) -> "Settings":
        # OPENROUTER_MODEL → llm_model (if LLM_MODEL not explicitly set)
        if self.openrouter_model and self.llm_model == "anthropic/claude-3-5-sonnet":
            self.llm_model = self.openrouter_model
        # NEO4J_AUTH_USER → NEO4J_USERNAME → "neo4j" fallback chain
        if not self.neo4j_auth_user:
            self.neo4j_auth_user = self.neo4j_username or "neo4j"
        # NEO4J_DATABASE fallback — use auth user name if not set (AuraDB pattern)
        if not self.neo4j_database:
            self.neo4j_database = self.neo4j_auth_user
        return self

    @property
    def neo4j_user(self) -> str:
        """Convenience alias used by the Neo4j client."""
        return self.neo4j_auth_user


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
