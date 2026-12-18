import asyncio
from typing import Any, cast

import pytest

from app import finder
from app.agent import FinderRequest


def test_a_search_stops_when_the_page_stops_listening(monkeypatch: pytest.MonkeyPatch) -> None:
    cancelled = asyncio.Event()

    async def slow_prepare(*args: Any, **kwargs: Any) -> None:
        report = args[-1]
        await report("Searching for a ship that sinks")
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    monkeypatch.setattr(finder, "prepare", slow_prepare)
    request = FinderRequest.model_validate(
        {"path": "find", "turns": [{"speaker": "member", "text": "a ship sinks"}], "books": []}
    )
    unused = cast(Any, None)

    async def listen_then_stop() -> dict[str, object]:
        events = finder.watch(request, unused, unused, unused, unused, None)
        first = await anext(events)
        await events.aclose()
        return first

    assert asyncio.run(listen_then_stop()) == {"status": "Searching for a ship that sinks"}
    assert cancelled.is_set()
