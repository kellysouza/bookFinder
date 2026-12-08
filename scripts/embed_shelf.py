"""Store embeddings for shelf books that have none, so search by meaning can find them.

Run from the repo root: uv run python scripts/embed_shelf.py
It reads DATABASE_URL, LLM_API_GATEWAY and LLM_API_TOKEN from the environment.
Books that already have a stored description are left alone, so running it twice adds nothing.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pgvector.psycopg import register_vector

from app.db import connect
from app.embeddings import GatewayEmbedder
from app.library import PostgresLibrary


def main() -> None:
    with connect() as connection:
        register_vector(connection)
        titles = PostgresLibrary(connection, GatewayEmbedder()).embed_missing_descriptions()
    if titles:
        print("Embedded:", ", ".join(titles))
    else:
        print("Every shelf book already has a stored description.")


if __name__ == "__main__":
    main()
