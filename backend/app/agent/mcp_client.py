"""One authenticated Streamable HTTP client per turn. Never take an endpoint from chat."""

import asyncio
from contextlib import asynccontextmanager
from time import monotonic

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import ValidationError

from ..config import Problem
from ..mcp.contracts import Failure
from ..mcp.tools import TOOLS


class CommerceClient:
    def __init__(self, session, limit, log, emit):
        self.session, self.limit, self.log, self.emit = session, limit, log, emit

    async def call(self, name, **arguments):
        if len(self.log) >= self.limit:
            raise Problem(
                "TOOL_LIMIT", "That request needs more steps. Check the cart before continuing."
            )
        tool = TOOLS[name]
        record = {"name": name, "elapsed_ms": 0, "error": None}
        self.log.append(record)
        start = monotonic()
        record["arguments"] = {
            key: arg
            for key, arg in arguments.items()
            if key
            in {
                "dish_id",
                "restaurant_id",
                "new_dish_id",
                "quantity",
                "budget",
                "max_eta",
                "min_spice",
                "max_spice",
                "max_price",
                "diet",
                "limit",
                "expected_version",
            }
            and arg is not None
        }
        self.emit("tool_start", {"name": name, "arguments": record["arguments"]})
        try:
            args = tool.request.model_validate(arguments, strict=True).model_dump(
                mode="json", exclude_none=True
            )
            async with asyncio.timeout(10):
                result = await self.session.call_tool(name, args)
            if result.isError:
                failure = Failure.model_validate(result.structuredContent["error"])
                raise Problem(failure.code, failure.message)
            data = tool.response.model_validate(result.structuredContent).model_dump(mode="json")
            if "restaurants" in data:
                record["summary"] = f"{len(data['restaurants'])} restaurants"
            elif "dishes" in data:
                record["summary"] = f"{len(data['dishes'])} dishes"
            elif "status" in data:
                record["summary"] = data["status"].replace("_", " ").title()
            elif "items" in data:
                record["summary"] = (
                    f"{sum(line['quantity'] for line in data['items'])} items · ₹{data['total']:g}"
                )
            else:
                record["summary"] = (
                    "Second approval needed" if data.get("second_approval_required") else "Approved"
                )
            return data
        except Problem as exc:
            record["error"] = exc.code
            raise
        except asyncio.CancelledError:
            record["error"] = "INTERRUPTED"
            raise
        except Exception as exc:
            record["error"] = (
                "TOOL_CONTRACT" if isinstance(exc, ValidationError) else "TOOL_UNAVAILABLE"
            )
            raise Problem(
                record["error"],
                "I couldn't verify the result. Check your cart and orders before retrying.",
            ) from exc
        finally:
            record["elapsed_ms"] = round((monotonic() - start) * 1000)
            self.emit("tool_error" if record["error"] else "tool_result", record)


@asynccontextmanager
async def connect(settings, token, log, emit):
    # Exit the SDK's task groups normally before propagating a domain failure.
    failure = None
    async with httpx.AsyncClient(
        headers={"Authorization": "Bearer " + token},
        timeout=12,
        trust_env=False,
        follow_redirects=False,
    ) as http:
        async with streamable_http_client(settings.genie_mcp_url, http_client=http) as (
            read,
            write,
            _,
        ):
            async with ClientSession(read, write) as session:
                async with asyncio.timeout(10):
                    await session.initialize()
                    definitions = (await session.list_tools()).tools
                if not TOOLS.keys() <= {t.name for t in definitions if t.outputSchema}:
                    raise Problem("TOOL_CONTRACT", "The commerce server is missing required tools.")
                try:
                    yield CommerceClient(session, settings.genie_tool_limit, log, emit)
                except Problem as exc:
                    failure = exc
    if failure:
        raise failure
