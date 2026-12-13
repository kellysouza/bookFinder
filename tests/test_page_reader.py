from collections.abc import Callable

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.agent import FinderRequest, SearchDeps, Turn, run_harness
from app.embeddings import FakeEmbedder
from app.page_reader import ChunkReader, page_reader
from app.rules.catalog import CatalogHit
from app.rules.web import (
    CHUNK_CHARS,
    HEAD_CHARS,
    MAX_CHUNKS_PER_PAGE,
    MAX_PAGE_TEXT_CHARS,
    SearchHit,
    head_and_chunks,
    page_chunks,
    page_excerpt,
    page_head,
    page_reading_mode,
    picked_chunks,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


FILLER = "People chat about the weather and their favourite cups of tea on this forum today.\n"
QUESTION = "Looking for a children's book from the nineties with a tower and colored gem magic.\n"
ANSWER = "This is The Seventh Tower by Garth Nix: the boy Tal falls from the tower of colored sunstones.\n"


def _page() -> str:
    """A question first, then many filler lines, then the answer far past 4,000 characters."""
    return QUESTION + FILLER * 80 + ANSWER + FILLER * 5


def test_the_flag_is_off_unless_page_read_is_chunks(monkeypatch):
    monkeypatch.delenv("PAGE_READ", raising=False)
    assert page_reading_mode() == "first"
    assert page_reader() is None
    monkeypatch.setenv("PAGE_READ", "Chunks ")
    assert page_reading_mode() == "chunks"
    monkeypatch.setenv("PAGE_READ", "first")
    assert page_reading_mode() == "first"


def test_chunks_cover_the_prose_after_the_head_without_cutting_words_and_stop_at_forty():
    text = _page()
    head = page_head(text)
    chunks = page_chunks(text)
    assert head.startswith("Looking for a children's book")
    assert len(head) <= HEAD_CHARS
    assert not any("Looking for a children's book" in chunk for chunk in chunks)
    assert all(len(chunk) <= CHUNK_CHARS for chunk in chunks)
    assert any("Seventh Tower" in chunk for chunk in chunks)
    assert all(chunk == chunk.strip() for chunk in chunks)
    assert len(page_chunks(FILLER * 2000)) == MAX_CHUNKS_PER_PAGE


def test_a_page_that_fits_in_four_thousand_characters_is_not_chunked():
    short = QUESTION + FILLER * 10 + ANSWER
    assert page_chunks(short) == []
    assert ChunkReader(FakeEmbedder()).read("tower", [short]) == [page_excerpt(short)]


def test_the_first_four_thousand_characters_miss_the_answer_that_chunks_find():
    text = _page()
    assert "Seventh Tower" not in page_excerpt(text)
    excerpt = ChunkReader(FakeEmbedder()).read("tower colored gem magic Seventh Tower Tal falls", [text])[0]
    assert "Seventh Tower" in excerpt
    assert excerpt.startswith(page_head(text))
    assert len(excerpt) <= MAX_PAGE_TEXT_CHARS


def test_the_closest_chunks_fill_the_room_after_the_head_in_page_order():
    head = "h" * (MAX_PAGE_TEXT_CHARS - 20)
    chunks = ["far one", "near one", "near two"]
    vectors = [[0.0, 1.0], [1.0, 0.0], [0.9, 0.1]]
    picked = picked_chunks(head, chunks, vectors, [1.0, 0.0])
    assert picked == [1]
    assert head_and_chunks("top", chunks, picked_chunks("top", chunks, vectors, [1.0, 0.0])) == (
        "top … far one … near one … near two"
    )


class _BrokenEmbedder:
    model = "broken"

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise TimeoutError("gateway slow")


def test_a_failed_embedding_falls_back_to_the_first_characters():
    text = _page()
    assert ChunkReader(_BrokenEmbedder()).read("tower", [text]) == [page_excerpt(text)]


def test_a_page_with_no_text_stays_empty():
    assert ChunkReader(FakeEmbedder()).read("tower", [""]) == [""]


class _Web:
    def search(self, query: str) -> list[SearchHit]:
        return [SearchHit("Tower question", "https://example.com/q", "Looking for a book", _page())]


class _Catalog:
    def search(self, **fields: str) -> list[CatalogHit]:
        return []


class _Store:
    def remember_search(self, session_id: int, words: str, outcome: str) -> None:
        return None


def _search_then_answer(seen: list[str]) -> FunctionModel:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        for message in messages:
            for part in message.parts:
                if isinstance(part, ToolReturnPart):
                    seen.append(str(part.content))
                    answer = {"reply": "Done.", "books": []}
                    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])
        return ModelResponse(parts=[ToolCallPart("search_web", {"query": "tower gem magic children's book"})])

    return FunctionModel(respond)


async def _page_text_read(read_pages: Callable[[str, list[str]], list[str]] | None) -> str:
    async def report(message: str) -> None:
        return None

    deps = SearchDeps(
        catalog=_Catalog(),
        web=_Web(),
        store=_Store(),
        session_id=1,
        hits=[],
        report=report,
        read_pages=read_pages,
        clue="Tal falls from the tower, magic from colored gems, The Seventh Tower",
    )
    seen: list[str] = []
    request = FinderRequest(path="suggest", turns=[Turn(speaker="member", text="tower and gem magic")])
    with override_allow_model_requests(False):
        await run_harness(request, _search_then_answer(seen), deps)
    return seen[0]


async def test_the_search_tool_reads_the_first_characters_by_default():
    assert "Seventh Tower" not in await _page_text_read(None)


async def test_the_search_tool_reads_the_closest_chunks_when_given_a_reader():
    assert "Seventh Tower" in await _page_text_read(ChunkReader(FakeEmbedder()).read)
