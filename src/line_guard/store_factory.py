"""Select the persistent platform store for the current runtime."""

from .platform_store import PlatformStore
from .postgres_platform_store import PostgresPlatformStore


def create_platform_store(database_path, database_url: str | None = None):
    """Use Supabase PostgreSQL when configured; retain SQLite for local tests."""
    if database_url and database_url.strip():
        return PostgresPlatformStore(database_url)
    return PlatformStore(database_path)
