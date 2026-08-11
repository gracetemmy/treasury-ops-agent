"""
Thin wrapper around KeeperHub's MCP server (https://app.keeperhub.com/mcp).

This is the ONE file that knows how to reach KeeperHub. Everything else
(tools/keeperhub_tools.py, agents/crew.py) calls through call_tool() below
so the rest of the project doesn't care how the transport works.

We deliberately do NOT hand the raw MCP tools straight to the CrewAI
agents. Our own @tool wrappers in tools/keeperhub_tools.py call
call_tool() directly and do the audit logging themselves - that keeps
execution + audit trail writing deterministic instead of depending on the
LLM remembering to report back accurately.

WHY WE TALK TO MCP DIRECTLY (verified 2026-08-05)
--------------------------------------------------
We originally used crewai_tools.MCPServerAdapter. It cannot express an
*absent* optional argument: any field you don't supply is sent as an
explicit JSON null, and KeeperHub rejects null for every optional field
("expected string, received null"). That is fatal for native ETH
transfers, where `token_address` must be genuinely omitted:

  token_address omitted   -> success, status "simulated"
  token_address ""        -> 400, "must be a valid hex address"
  token_address 0x000...0 -> 500 (treated as an ERC20 contract)
  token_address null      -> MCP -32602 validation error

So we drive the MCP protocol ourselves and only send the keys we actually
mean. Any kwarg passed as None here is dropped before the call.
"""
import asyncio
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

# Load .env on import so behavior doesn't depend on the caller having
# already done it. Env vars that are already set win (override=False).
load_dotenv(Path(__file__).parent / ".env", override=False)

DEFAULT_MCP_URL = "https://app.keeperhub.com/mcp"

MAX_RETRIES = 4
BASE_BACKOFF_SECONDS = 2

# Errors that will never succeed on retry - bad input, bad auth, or a
# transaction that would revert. Retrying these just wastes time and, in
# a live demo, looks like the agent is stuck.
_PERMANENT_ERROR_MARKERS = (
    "validation error",
    "invalid arguments",
    "invalid field",
    "invalid input",
    "must be a valid",
    "unauthorized",
    "forbidden",
    "not found",
    "insufficient funds",
    "would revert",
    # An idempotency-key conflict. This MUST carry surrounding context: a
    # bare "409" substring-matched against the whole response body once
    # flagged a perfectly good transfer as permanently failed, because its
    # transaction hash happened to contain those digits
    # (0xbe21acb9852c2e1ed07119dd4090aecf...). The funds had already moved.
    "409 conflict",
    "http 409",
    "status 409",
    "status code 409",
    "code: 409",
)

# A response that reports success is not an error, whatever substrings its
# hex happens to contain. Checked BEFORE the markers so a settled transfer
# can never be reclassified as a failure by coincidence.
_SUCCESS_STATUSES = ("completed", "success", "confirmed", "simulated")



class KeeperHubMCPError(Exception):
    """Any failure reaching or executing against KeeperHub."""


class KeeperHubPermanentError(KeeperHubMCPError):
    """A failure that retrying cannot fix - fail fast instead of backing off."""


def _mcp_url() -> str:
    return os.environ.get("KEEPERHUB_MCP_URL") or DEFAULT_MCP_URL


def _headers() -> dict:
    """Read the key at CALL time, not import time.

    Reading it into a module constant meant the value was frozen on first
    import, so any caller that imported this module before calling
    load_dotenv() would silently get an empty key and fail auth.
    """
    api_key = os.environ.get("KEEPERHUB_API_KEY", "")
    if not api_key:
        raise KeeperHubMCPError("KEEPERHUB_API_KEY is not set - check .env")
    return {"Authorization": f"Bearer {api_key}"}


def _reports_success(message: str) -> bool:
    """True if the payload states a successful status.

    Parsed as JSON where possible so we're reading the actual `status`
    field rather than substring-hunting through a body that also contains
    64 hex characters of transaction hash.
    """
    try:
        blob = json.loads(message)
    except (TypeError, ValueError):
        return False
    if not isinstance(blob, dict):
        return False
    status = str(blob.get("status", "")).strip().lower()
    return status in _SUCCESS_STATUSES


def _is_permanent(message: str) -> bool:
    # A settled transaction is never a permanent error, no matter what its
    # hex digits spell. This check must come first: it is what stops a real
    # disbursement from being recorded as execution_failed.
    if _reports_success(message):
        return False
    lowered = message.lower()
    return any(marker in lowered for marker in _PERMANENT_ERROR_MARKERS)


async def _call_tool_async(name: str, arguments: dict) -> str:
    async with streamablehttp_client(_mcp_url(), headers=_headers()) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments)
            return "\n".join(
                block.text for block in result.content if getattr(block, "text", None)
            )


async def _list_tool_names_async() -> list:
    async with streamablehttp_client(_mcp_url(), headers=_headers()) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listing = await session.list_tools()
            return [t.name for t in listing.tools]


def list_tool_names() -> list:
    """Cheap connectivity check: list what the server exposes, no execution."""
    return asyncio.run(_list_tool_names_async())


def call_tool(name: str, **kwargs) -> str:
    """Run an MCP tool by name.

    kwargs set to None are DROPPED rather than sent as JSON null, because
    KeeperHub rejects null for optional fields. Pass a value only when you
    actually mean it (e.g. omit token_address for a native transfer).
    """
    arguments = {k: v for k, v in kwargs.items() if v is not None}
    try:
        response = asyncio.run(_call_tool_async(name, arguments))
    except Exception as e:  # noqa: BLE001 - transport layer raises a wide variety
        raise KeeperHubMCPError(f"'{name}' transport failure: {e}") from e

    if _is_permanent(response):
        raise KeeperHubPermanentError(f"'{name}' rejected: {response}")
    return response


def call_tool_with_backoff(name: str, **kwargs) -> str:
    """call_tool with exponential backoff on *transient* failures only.

    Congestion, timeouts and transport blips are worth retrying. Malformed
    input, bad auth, or a tx that would revert are not - those raise
    immediately, so a payroll run fails loudly in seconds instead of
    limping through ~30s of pointless retries and reporting a misleading
    "transport failure".
    """
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            return call_tool(name, **kwargs)
        except KeeperHubPermanentError:
            raise  # never retry - the answer will not change
        except KeeperHubMCPError as e:
            last_error = e
            if attempt < MAX_RETRIES - 1:
                time.sleep(BASE_BACKOFF_SECONDS * (2 ** attempt))
    raise KeeperHubMCPError(f"'{name}' failed after {MAX_RETRIES} attempts: {last_error}")
