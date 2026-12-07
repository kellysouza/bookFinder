"""Send traces to Logfire when a write token is in the environment.

The token is `LOGFIRE_TOKEN` in `.env`. Without it, the app still runs and nothing is sent.
"""

import logfire
from dotenv import load_dotenv
from fastapi import FastAPI


def configure_tracing() -> None:
    """Record agent runs, HTTP calls, and database queries."""
    load_dotenv()
    logfire.configure(service_name="bookfinder", send_to_logfire="if-token-present")
    logfire.instrument_pydantic_ai()
    logfire.instrument_httpx()
    logfire.instrument_psycopg()


def instrument_app(app: FastAPI) -> None:
    """Record one span for each HTTP request."""
    logfire.instrument_fastapi(app)
