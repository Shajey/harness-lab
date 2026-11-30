"""One model call, with the budget and the trace wrapped around it.

Why this exists: the kernel loop is one way to use a model; the council is another. Both
need the same guarantees on every call: the budget ledger checks the worst case before
sending, the trace records exactly what was sent and returned, and the real cost is
recorded afterwards. This function is that shared primitive, so a new capability gets the
guarantees by calling it instead of re-implementing them.

(The kernel still has its own copy of these steps from increment 2. Moving it onto this
function is a small follow-up refactor.)
"""

from __future__ import annotations

from .budget import BudgetLedger
from .config import ModelSpec
from .providers.base import ModelRequest, ModelResponse, Provider
from .trace import Trace


def call_model(
    provider: Provider,
    model: ModelSpec,
    request: ModelRequest,
    trace: Trace,
    budget: BudgetLedger,
    purpose: str,
) -> ModelResponse:
    """Send one request. Raises BudgetExceeded or SoftStopReached before sending if the
    worst case could overspend; in that case nothing is sent and nothing is spent."""
    trace.record(
        "model_request",
        purpose=purpose,
        model=model.name,
        n_messages=len(request.messages),
        n_tools=len(request.tools),
        system=request.system,
        messages=request.messages,
    )
    worst = budget.check(model, request)
    trace.record("budget_checked", purpose=purpose, worst_case_usd=worst, spent_usd=budget.spent())

    response = provider.complete(request)

    cost = budget.record(model, response.usage)
    trace.record(
        "model_response",
        purpose=purpose,
        stop_reason=response.stop_reason,
        text=response.text(),
        content=response.content,
        usage=response.usage,
        model_id=response.model_id,
        cost_usd=cost,
    )
    return response
