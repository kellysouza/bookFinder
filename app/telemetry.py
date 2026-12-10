"""Send traces to Logfire when a write token is in the environment.

The token is `LOGFIRE_TOKEN` in `.env`. Without it, the app still runs and nothing is sent.
"""

from collections.abc import Collection, Sequence

import logfire
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequestPart,
    ModelResponsePart,
    RetryPromptPart,
    ToolCallPart,
    ToolReturnPart,
)

STEP_CHARS = 80


def configure_tracing() -> None:
    """Record agent runs, HTTP calls, and database queries.

    Cloud Run's front end puts its own trace header on each request, and marks some
    requests as not sampled. Logfire would follow that mark and drop those requests,
    so the header is ignored and every request starts its own trace.
    """
    load_dotenv()
    logfire.configure(
        service_name="bookfinder",
        send_to_logfire="if-token-present",
        distributed_tracing=False,
    )
    logfire.instrument_pydantic_ai()
    logfire.instrument_httpx()
    logfire.instrument_psycopg()


def instrument_app(app: FastAPI) -> None:
    """Record one span for each HTTP request, and send what is buffered when the app stops.

    Cloud Run stops an old instance during a deploy. Without the flush, the last turns it
    handled can be lost from Logfire.
    """
    logfire.instrument_fastapi(app)
    app.router.on_shutdown.append(flush_traces)


def flush_traces() -> None:
    """Send every buffered span and log to Logfire now."""
    logfire.force_flush()


def _short(text: str) -> str:
    """Put the text on one line and cut it to STEP_CHARS, so each step stays one log line."""
    flat = " ".join(text.split())
    return flat if len(flat) <= STEP_CHARS else flat[:STEP_CHARS] + "..."


def _step(part: ModelRequestPart | ModelResponsePart) -> tuple[str, str, str] | None:
    """Return the log template, tool name, and detail for a tool call, result, or retry; None otherwise."""
    if isinstance(part, ToolCallPart):
        return "MODEL ASKED : {tool} {detail}", part.tool_name, _short(str(part.args_as_dict()))
    if isinstance(part, ToolReturnPart):
        return "HARNESS RAN : {tool} -> {detail}", part.tool_name, _short(part.model_response_str())
    if isinstance(part, RetryPromptPart) and part.tool_name:
        return "HARNESS RAN : {tool} -> retry: {detail}", part.tool_name, _short(str(part.content))
    return None


def tool_steps(messages: Sequence[ModelMessage], tools: Collection[str]) -> list[tuple[str, str, str]]:
    """Return each call the model asked for and what the tool gave back, in order.

    Only the named tools are listed; the call that carries the final answer is left out.
    """
    steps = [_step(part) for message in messages for part in message.parts]
    return [step for step in steps if step is not None and step[1] in tools]


def log_tool_steps(messages: Sequence[ModelMessage], tools: Collection[str]) -> None:
    """Log one line per tool step, so the server log shows what ran, as Logfire does."""
    for template, tool, detail in tool_steps(messages, tools):
        logfire.info(template, tool=tool, detail=detail)
