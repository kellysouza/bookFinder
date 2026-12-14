"""FastAPI routes and the page. No business rules here."""

import functools
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from psycopg import Connection
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.agent import FinderRequest, gateway_model
from app.db import DatabaseUnavailable, connection, postgres_answers
from app.embeddings import Embedder, GatewayEmbedder
from app.finder import InquireResult, Summarize, WebSearch, prepare, watch
from app.library import PassageHit, PostgresLibrary, SavedBook, SaveRejected, save_book
from app.openlibrary import OpenLibraryCatalog
from app.readback import friendly_phrase
from app.rules.catalog import CatalogRecord
from app.spoilers import SpoilerCheck, asks_for_spoiler
from app.summary import NoDescription, SummarySource, write_new_summary, write_summary
from app.telemetry import configure_tracing, instrument_app
from app.voice import ElevenLabsVoice, Guide, VoiceUnavailable
from app.websearch import TavilySearch

configure_tracing()


class Settings(BaseSettings):
    """Settings read from the environment.

    `openapi_url` defaults to `/openapi.json`. An empty `OPENAPI_URL` hides
    `/docs`, `/redoc`, and `/openapi.json`. The routes stay available.
    """

    model_config = SettingsConfigDict(env_ignore_empty=False)

    openapi_url: str = "/openapi.json"


app = FastAPI(openapi_url=Settings().openapi_url or None)
instrument_app(app)
PAGE = Path(__file__).parent / "page.html"
SAVED_PAGE = Path(__file__).parent / "saved.html"
ICON = Path(__file__).parent / "favicon.svg"
THEME_CSS = Path(__file__).parent / "theme.css"
THEME_JS = Path(__file__).parent / "theme.js"


class SaveRequest(BaseModel):
    """The nomination form. Title and author come from Open Library and are not edited."""

    model_config = ConfigDict(extra="forbid")

    session_id: int | None = None
    title: str
    author: str
    page_count: int | None = None
    isbn: str | None = None
    open_library_description: str | None = None
    member_description: str


class NewSummaryRequest(BaseModel):
    """The book on the Add to shelf form and the description the member wants replaced."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(max_length=500)
    author: str = Field(max_length=500)
    open_library_description: str | None = Field(default=None, max_length=10000)
    previous: str = Field(default="", max_length=2000)


class NewSummary(BaseModel):
    """A fresh summary for the description box."""

    summary: str


class ReadBackRequest(BaseModel):
    """A search query the guide is about to read back."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(max_length=500)


class ReadBack(BaseModel):
    """The query as the guide says it, or an empty phrase when there is none."""

    phrase: str


ReadBackWriter = Callable[[str, Model], Awaitable[str]]

NewSummarize = Callable[[str, str, str | None, str, Model], Awaitable[tuple[str, SummarySource]]]
NO_NEW_SUMMARY = "No new description this time. Yours is unchanged."
NO_DESCRIPTION = "Open Library has no description of this book to write from. Yours is unchanged."


class SearchRequest(BaseModel):
    """A search by meaning over stored descriptions."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(max_length=500)


class SpeakRequest(BaseModel):
    """One guide reply to read aloud. Only the first 400 characters are spoken."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=2000)
    guide: Guide
    # True for practice runs (the page opened with ?voice=test): the cheaper fast model for every guide.
    fast: bool = False


def get_model() -> Model:
    """Return the model the finder agent uses."""
    return gateway_model()


def get_search() -> TavilySearch:
    """Return the web search used when the member wants a suggestion."""
    return TavilySearch()


@functools.cache
def get_voice() -> ElevenLabsVoice:
    """Return the voice that reads the guide's replies aloud: one for the process, so its cache of lines lasts."""
    return ElevenLabsVoice()


def get_catalog() -> OpenLibraryCatalog:
    """Return the Open Library catalog."""
    return OpenLibraryCatalog()


def get_embedder() -> Embedder:
    """Return the course gateway embedder."""
    return GatewayEmbedder()


def get_connection() -> Iterator[Connection]:
    """Yield one Postgres connection, or 503 when Postgres cannot be opened."""
    try:
        yield from connection()
    except DatabaseUnavailable as error:
        raise HTTPException(status_code=503, detail="Postgres is unavailable.") from error


def get_summarizer() -> Summarize:
    """Return the summary call. Tests replace it so they do not need a second model shape."""
    return write_summary


def get_readback_writer() -> ReadBackWriter:
    """Return the call that turns a search query into friendly words. Tests replace it."""
    return friendly_phrase


def get_spoiler_check() -> SpoilerCheck:
    """Return the call that reads a follow-up for a spoiler question. Tests replace it."""
    return asks_for_spoiler


def get_new_summarizer() -> NewSummarize:
    """Return the call that writes a fresh summary for the Add to shelf form."""
    return write_new_summary


def get_store(
    opened: Annotated[Connection, Depends(get_connection)],
) -> PostgresLibrary:
    """Return the Postgres store for this request."""
    return PostgresLibrary(opened, get_embedder())


@app.get("/health/postgres")
def health_postgres(
    opened: Annotated[Connection, Depends(get_connection)],
) -> dict[str, bool]:
    """Report whether the finder database answers."""
    if not postgres_answers(opened):
        raise HTTPException(status_code=503, detail="Postgres is unavailable.")
    return {"ok": True}


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    """Answer the browser's icon request so a missing file is not a 404 trace."""
    return Response(status_code=204)


@app.get("/favicon.svg", include_in_schema=False)
def favicon_svg() -> Response:
    """Return the book icon shown in the browser tab."""
    return Response(ICON.read_text(encoding="utf-8"), media_type="image/svg+xml")


@app.get("/theme.css", include_in_schema=False)
def theme_css() -> Response:
    """Return the look shared by the finder and the shelf."""
    return Response(THEME_CSS.read_text(encoding="utf-8"), media_type="text/css")


@app.get("/theme.js", include_in_schema=False)
def theme_js() -> Response:
    """Return the theme switch and the pixel sprites shared by both pages."""
    return Response(THEME_JS.read_text(encoding="utf-8"), media_type="text/javascript")


@app.get("/")
def home() -> HTMLResponse:
    """Return the book finder page."""
    return HTMLResponse(PAGE.read_text(encoding="utf-8"))


@app.get("/saved")
def saved() -> HTMLResponse:
    """Return the nominations list, separate from the chat."""
    return HTMLResponse(SAVED_PAGE.read_text(encoding="utf-8"))


@app.post("/inquire")
async def inquire(
    request: FinderRequest,
    model: Annotated[Model, Depends(get_model)],
    catalog: Annotated[OpenLibraryCatalog, Depends(get_catalog)],
    store: Annotated[PostgresLibrary, Depends(get_store)],
    summarize: Annotated[Summarize, Depends(get_summarizer)],
    search: Annotated[WebSearch, Depends(get_search)],
    spoiler_check: Annotated[SpoilerCheck, Depends(get_spoiler_check)],
) -> InquireResult:
    """Answer the member, confirm books in Open Library, and store the search."""
    try:
        return await prepare(request, model, catalog, store, summarize, search, spoiler_check=spoiler_check)
    except AgentRunError as error:
        raise HTTPException(
            status_code=502, detail="The book finder model is unavailable."
        ) from error


@app.post("/inquire/progress")
async def inquire_progress(
    request: FinderRequest,
    model: Annotated[Model, Depends(get_model)],
    catalog: Annotated[OpenLibraryCatalog, Depends(get_catalog)],
    store: Annotated[PostgresLibrary, Depends(get_store)],
    summarize: Annotated[Summarize, Depends(get_summarizer)],
    search: Annotated[WebSearch, Depends(get_search)],
    spoiler_check: Annotated[SpoilerCheck, Depends(get_spoiler_check)],
) -> StreamingResponse:
    """Stream the status lines, then the same result `POST /inquire` returns."""

    async def body() -> AsyncIterator[str]:
        async for event in watch(request, model, catalog, store, summarize, search, spoiler_check):
            yield json.dumps(event) + "\n"

    return StreamingResponse(body(), media_type="application/x-ndjson")


@app.post("/summary/new")
async def new_summary(
    body: NewSummaryRequest,
    model: Annotated[Model, Depends(get_model)],
    summarize: Annotated[NewSummarize, Depends(get_new_summarizer)],
) -> NewSummary:
    """Write a fresh summary for the form.

    422 when Open Library has no usable description, and 502 when none comes back.
    """
    try:
        text, _source = await summarize(
            body.title, body.author, body.open_library_description, body.previous, model
        )
    except NoDescription as error:
        raise HTTPException(status_code=422, detail=NO_DESCRIPTION) from error
    if not text:
        raise HTTPException(status_code=502, detail=NO_NEW_SUMMARY)
    return NewSummary(summary=text)


@app.post("/readback")
async def read_back(
    body: ReadBackRequest,
    model: Annotated[Model, Depends(get_model)],
    write: Annotated[ReadBackWriter, Depends(get_readback_writer)],
) -> ReadBack:
    """Say the search in friendly words. The search itself is unchanged; an empty phrase means say nothing."""
    return ReadBack(phrase=await write(body.query, model))


@app.post("/speak")
def speak(body: SpeakRequest, voice: Annotated[ElevenLabsVoice, Depends(get_voice)]) -> Response:
    """Return the reply read aloud as MP3, or 503 when there is no voice. The page then stays silent."""
    try:
        audio = voice.speak(body.text, body.guide, fast=body.fast)
    except VoiceUnavailable as error:
        raise HTTPException(status_code=503, detail="The guide has no voice right now.") from error
    return Response(content=audio, media_type="audio/mpeg")


@app.get("/nominations")
def read_nominations(store: Annotated[PostgresLibrary, Depends(get_store)]) -> list[SavedBook]:
    """Return the nominations the member can reopen."""
    return store.nominations()


@app.post("/nominations")
def create_nomination(
    body: SaveRequest, store: Annotated[PostgresLibrary, Depends(get_store)]
) -> dict[str, bool]:
    """Save one nomination, or 400 when the save is rejected and nothing changes."""
    record = CatalogRecord(
        title=body.title,
        author=body.author,
        year=None,
        page_count=body.page_count,
        isbn=body.isbn,
        description=body.open_library_description,
    )
    try:
        save_book(store, body.session_id, record, body.member_description)
    except SaveRejected as error:
        raise HTTPException(status_code=400, detail=error.message) from error
    return {"ok": True}


@app.delete("/nominations/{nomination_id}")
def delete_nomination(
    nomination_id: int, store: Annotated[PostgresLibrary, Depends(get_store)]
) -> dict[str, bool]:
    """Delete one nomination, or 404 when no nomination has this id."""
    if not store.delete_nomination(nomination_id):
        raise HTTPException(status_code=404, detail="That book is not on the shelf.")
    return {"ok": True}


@app.post("/nominations/search")
def search_nominations(
    body: SearchRequest, store: Annotated[PostgresLibrary, Depends(get_store)]
) -> list[SavedBook]:
    """Return the saved nominations close in meaning to the query, nearest first."""
    return store.search_nominations(body.query)


@app.post("/similar")
def similar(
    body: SearchRequest, store: Annotated[PostgresLibrary, Depends(get_store)]
) -> list[PassageHit]:
    """Return stored descriptions close in meaning to the query."""
    return store.search(body.query)
