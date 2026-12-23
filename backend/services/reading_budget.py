"""Durable per-book reservations: a retry or resumed worker cannot reset spending."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import json
from typing import Any, Iterator
import uuid

from backend.services import ai_usage_ledger as ledger
from backend.services import reading_budget_grant as grants

DEFAULT_LIMIT_USD = 0.50  # Separate limit for note migration.
_trial_cap: ContextVar[tuple[str, Decimal] | None] = ContextVar("reading_trial_cap", default=None)
_owner: ContextVar[str] = ContextVar("reading_queue_owner", default="")
_current: ContextVar[str] = ContextVar("reading_budget", default="")
_attempts: ContextVar[tuple[tuple[list[str], bool], ...]] = ContextVar("reading_request_attempts", default=())


class ReadingBudgetError(RuntimeError):
    """Pause before sending a request whose cost cannot be reserved safely."""


class ReadingReservationDeclined(ReadingBudgetError):
    """This particular request was never sent. Other requests may still fit."""

    def __init__(self, reason: str, budget_id: str, required: Decimal) -> None:
        super().__init__(reason)
        self.budget_id = budget_id
        self.required = required

    def available_after_drain(self) -> Decimal:
        with ledger.connect() as db:
            return _balance(db, self.budget_id).remaining


FORECAST_PAUSE = "reading_budget_forecast_exceeded"


@dataclass
class ForecastGuard:
    """One latch shared by the worker and its copied parallel contexts."""

    job_id: str
    paused_total: float | None = None

    def check(self, balance: _Balance) -> None:
        from backend.services import llm_wiki_storage, reading_progress

        if self.paused_total is not None:
            raise ReadingBudgetError(FORECAST_PAUSE)
        job = llm_wiki_storage.get_job_status(self.job_id)
        raw_plan = job.get("reading_plan")
        plan = raw_plan if isinstance(raw_plan, dict) else {}
        projection = reading_progress.forecast(job, {
            "spent_usd": float(balance.spent), "reserved_usd": float(balance.held),
            "remaining_usd": float(balance.remaining),
        }, plan)
        total = projection.get("forecast_total_usd")
        ceiling = balance.spent + balance.held + balance.remaining
        if total is not None and total > float(ceiling) + 1e-12:
            self.paused_total = total
            raise ReadingBudgetError(FORECAST_PAUSE)


_forecast: ContextVar[ForecastGuard | None] = ContextVar("reading_forecast", default=None)


def schema(db: Any) -> None:
    db.execute("CREATE TABLE IF NOT EXISTS reading_budgets (id TEXT PRIMARY KEY, limit_usd TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS reading_reservations (
        call_id TEXT PRIMARY KEY, budget_id TEXT NOT NULL, reserved_usd TEXT NOT NULL,
        reported_usd TEXT)""")
    db.execute("CREATE TABLE IF NOT EXISTS reading_budget_books (budget_id TEXT PRIMARY KEY, book_key TEXT NOT NULL)")
    db.execute("CREATE INDEX IF NOT EXISTS reading_budget_books_key ON reading_budget_books(book_key)")
    grants.schema(db)
    db.execute("CREATE INDEX IF NOT EXISTS reading_reservations_budget ON reading_reservations(budget_id)")


@dataclass(frozen=True)
class BookAccount:
    key: str
    history: tuple[str, ...]


def _book_key(vault_root: str | Path, table_id: str, resource_id: str) -> str:
    from backend.domains.llm_wiki.contextual_reading import fingerprint
    return fingerprint([str(Path(vault_root).resolve()), table_id, resource_id])


def book_account(vault_root: str | Path, table_id: str, resource_id: str) -> BookAccount:
    from backend.services import llm_wiki_storage
    key = _book_key(vault_root, table_id, resource_id)
    return BookAccount(key, llm_wiki_storage.resource_budget_ids(table_id, resource_id))


def _members(db: Any, book_key: str) -> set[str]:
    return {r[0] for r in db.execute("SELECT budget_id FROM reading_budget_books WHERE book_key=?", (book_key,))}


def _usage(db: Any, identifiers: set[str]) -> tuple[Decimal, Decimal]:
    rows = db.execute("""SELECT reported_usd, reserved_usd FROM reading_reservations
        WHERE budget_id IN (SELECT value FROM json_each(?))""", (json.dumps(sorted(identifiers)),))
    spent, held = Decimal(0), Decimal(0)
    for reported, reserved in rows:
        if reported is None:
            held += Decimal(reserved)
        else:
            spent += Decimal(reported)
    return spent, held


@dataclass(frozen=True)
class _Balance:
    limit: Decimal
    spent: Decimal
    held: Decimal
    allowance: grants.Allowance | None

    @property
    def remaining(self) -> Decimal:
        room = self.limit - self.spent - self.held
        if self.allowance:
            room = min(room, self.allowance.additional_remaining)
        return max(Decimal(0), room)


def _balance(db: Any, identifier: str, account: BookAccount | None = None) -> _Balance:
    current = db.execute("""SELECT b.limit_usd, m.book_key FROM reading_budgets b
        LEFT JOIN reading_budget_books m ON m.budget_id=b.id WHERE b.id=?""", (identifier,)).fetchone()
    if not current:
        raise ReadingBudgetError("reading_budget_missing")
    limit = Decimal(current[0])
    cap = _trial_cap.get()
    if cap and cap[0] == identifier:
        limit = min(limit, cap[1])
    key = account.key if account else current[1]
    identifiers = {identifier}
    if key:
        identifiers.update(_members(db, key))
    if account:
        identifiers.update(account.history)
    allowance = grants.allowance(db, key, identifiers) if key else None
    if key and allowance:
        limit = min(limit, allowance.total)
    spent, held = _usage(db, identifiers)
    return _Balance(limit, spent, held, allowance)


def totals(db: Any, identifier: str, account: BookAccount | None = None) -> dict[str, Any]:
    balance = _balance(db, identifier, account)
    result: dict[str, Any] = {"id": identifier, "limit_usd": float(balance.limit), "spent_usd": float(balance.spent),
                              "reserved_usd": float(balance.held), "remaining_usd": float(balance.remaining)}
    if balance.allowance:
        result.update(authorized_limit_usd=float(balance.allowance.total),
                      additional_remaining_usd=float(balance.allowance.additional_remaining))
    return result


def status(identifier: str, account: BookAccount | None = None) -> dict[str, Any]:
    with ledger.connect() as db:
        schema(db)
        return totals(db, identifier, account)


def book_status(identifier: str, vault_root: str | Path, table_id: str, resource_id: str) -> dict[str, Any] | None:
    with ledger.connect() as db:
        schema(db)
        linked = db.execute("SELECT book_key FROM reading_budget_books WHERE budget_id=?", (identifier,)).fetchone()
        if linked:
            if linked[0] != _book_key(vault_root, table_id, resource_id):
                raise ReadingBudgetError("reading_budget_book_mismatch")
            return totals(db, identifier)
        account = book_account(vault_root, table_id, resource_id)
        if not identifier:
            # A crash can persist the job before its budget ID. The latest
            # ledger row supplies its limit; every book member contributes usage.
            members = set(account.history) | _members(db, account.key)
            row = db.execute("""SELECT id FROM reading_budgets WHERE id IN
                (SELECT value FROM json_each(?)) ORDER BY rowid DESC LIMIT 1""",
                (json.dumps(sorted(members)),)).fetchone()
            if not row:
                return None
            identifier = row[0]
        return totals(db, identifier, account)


def _attach_book(db: Any, identifier: str, account: BookAccount) -> None:
    for member in {identifier, *account.history}:
        row = db.execute("SELECT id FROM reading_budgets WHERE id=?", (member,)).fetchone()
        if not row:
            raise ReadingBudgetError("reading_budget_missing")
        db.execute("INSERT OR IGNORE INTO reading_budget_books VALUES (?,?)", (member, account.key))
        mapped, = db.execute("SELECT book_key FROM reading_budget_books WHERE budget_id=?", (member,)).fetchone()
        if mapped != account.key:
            raise ReadingBudgetError("reading_budget_book_mismatch")


def configure(limit: float, identifier: str = "", *, book: BookAccount | None = None) -> str:
    amount = ledger.decimal_cost(limit)
    if amount is None or amount <= 0:
        raise ValueError("reading_budget_invalid")
    identifier = identifier or uuid.uuid4().hex
    with ledger.connect() as db:
        schema(db)
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO reading_budgets VALUES (?, ?)", (identifier, str(amount)))
        if book:
            _attach_book(db, identifier, book)
        balance = _balance(db, identifier)
        if book and balance.allowance:
            ceiling = balance.allowance.total
            # Recover an unchanged API value before it can cross a half-cent
            # boundary through float serialization.
            if amount == ledger.decimal_cost(float(ceiling)):
                amount = ceiling
            # Compare the USD limits in cents, but never round up the
            # authorization or a reservation in the ledger.
            cent = Decimal("0.01")
            if amount > ceiling and (
                amount - ceiling >= cent
                or amount.quantize(cent, rounding=ROUND_HALF_UP) > ceiling.quantize(cent, rounding=ROUND_HALF_UP)
            ):
                raise ReadingBudgetError("reading_budget_exceeds_book_limit")
            amount = min(amount, ceiling)
        if amount < balance.spent + balance.held:
            raise ReadingBudgetError("reading_budget_below_committed_cost")
        db.execute("UPDATE reading_budgets SET limit_usd=? WHERE id=?", (str(amount), identifier))
    return identifier


@contextmanager
def session(identifier: str, *, queue_owner: str = "", forecast: ForecastGuard | None = None) -> Iterator[None]:
    if (cap := _trial_cap.get()) and cap[0] != identifier:
        raise ReadingBudgetError("reading_trial_budget_changed")
    forecast_token = _forecast.set(forecast)
    owner_token = _owner.set(queue_owner)
    token = _current.set(identifier)
    try:
        yield
    finally:
        _current.reset(token)
        _owner.reset(owner_token)
        _forecast.reset(forecast_token)


@contextmanager
def trial_limit(identifier: str, cumulative_usd: Decimal) -> Iterator[None]:
    """Tighten the active ledger ceiling, including earlier spend and unresolved calls."""
    if not identifier or identifier != _current.get() or not cumulative_usd.is_finite() or cumulative_usd <= 0:
        raise ReadingBudgetError("reading_trial_invalid_limit")
    previous = _trial_cap.get()
    if previous:
        if previous[0] != identifier:
            raise ReadingBudgetError("reading_trial_budget_changed")
        cumulative_usd = min(previous[1], cumulative_usd)
    token = _trial_cap.set((identifier, cumulative_usd))
    try:
        yield
    finally:
        _trial_cap.reset(token)


def active() -> bool:
    return bool(_current.get())


@contextmanager
def attempted_requests(*, include_free: bool = False) -> Iterator[list[str]]:
    """Observe paid requests by default. Qualification also needs zero-cost transport IDs."""
    requests: list[str] = []
    token = _attempts.set((*_attempts.get(), (requests, include_free)))
    try:
        yield requests
    finally:
        _attempts.reset(token)


def _record_attempt(call_id: str, amount: Decimal) -> None:
    for requests, include_free in _attempts.get():
        if amount > 0 or include_free:
            requests.append(call_id)


@dataclass(frozen=True)
class ReservationQuote:
    amount: Decimal
    text_bound: int


def reservation_quote(messages: Any, parameters: dict[str, Any], rates: dict[str, Any] | None,
                       provider: str, model: str = "", *, direct_openai: bool = True) -> ReservationQuote:
    """Quote an operation without opening a reservation or recording an attempt."""
    output = parameters.get("max_completion_tokens", parameters.get("max_tokens", parameters.get("max_output_tokens")))
    if provider in {"local", "ollama", "lmstudio", "llama-cpp", "llama.cpp"}:
        return ReservationQuote(Decimal(0), 0)
    if not rates or not isinstance(output, int) or isinstance(output, bool) or output <= 0:
        raise ReadingBudgetError("reading_budget_unknown_price_or_output_limit")
    cost_in, cost_out = ledger.decimal_cost(rates.get("cost_in")), ledger.decimal_cost(rates.get("cost_out"))
    if cost_in is None or cost_out is None:
        raise ReadingBudgetError("reading_budget_unknown_price_or_output_limit")
    # Strip base64 image data URLs (including nested LangChain message batches) and
    # reserve a conservative vision-token allowance per image. Use the offline
    # tokenizer when available so text prompts do not falsely trigger LONG_INPUT.
    from backend.services.agent_context_budget import (
        _IMAGE_TOKEN_ALLOWANCE,
        _strip_data_url_images,
        reading_price_counter,
    )
    sanitized_messages, image_count = _strip_data_url_images(messages)
    payload = json.dumps([sanitized_messages, parameters], default=lambda v: v.model_dump() if hasattr(v, "model_dump") else str(v), ensure_ascii=False)
    counter, method = reading_price_counter(provider, model)
    text_bound = int(counter(payload) * 1.15) if method != "utf8-conservative-upper-bound" else len(payload.encode("utf-8"))
    input_bound = text_bound + image_count * _IMAGE_TOKEN_ALLOWANCE + 4096
    from backend.services.openai_usage_pricing import LONG_INPUT, reading_model
    direct_model = reading_model(provider, model) if direct_openai else ""
    if direct_model:
        options = parameters.get("prompt_cache_options") or {}
        # Reserve cache writes as well as ordinary input; never assume hits.
        # The explicitly bound native tier determines the quoted tariff.
        cost_in *= Decimal("2.5") if options.get("ttl") == "12h" else Decimal("1.25")
        if input_bound > LONG_INPUT:
            cost_in *= 2
            cost_out *= Decimal("1.5")
        from backend.services.reading_performance import eligible
        if parameters.get("service_tier") == "flex" and eligible(provider, model):
            # Native Flex is explicitly bound, with no automatic Standard
            # fallback. Reserve its published tariff, including every write.
            # A body override must never invalidate the priced request.
            if parameters.get("extra_body"):
                raise ReadingBudgetError("reading_budget_body_override")
            cost_in *= Decimal("0.5")
            cost_out *= Decimal("0.5")
    amount = (Decimal(input_bound)*cost_in + Decimal(output)*cost_out) / Decimal(1_000_000) * Decimal("1.10")
    return ReservationQuote(amount, text_bound)


def fits_remaining(amount: Decimal) -> bool:
    """Advisory only. Each real request must still reserve atomically."""
    if not (identifier := _current.get()):
        return True
    with ledger.connect() as db:
        return amount <= _balance(db, identifier).remaining


def reserve(call_id: str, messages: Any, parameters: dict[str, Any], rates: dict[str, Any] | None,
            provider: str, model: str = "", *, direct_openai: bool = True) -> None:
    identifier = _current.get()
    if not identifier:
        return
    amount = reservation_quote(messages, parameters, rates, provider, model, direct_openai=direct_openai).amount
    with ledger.connect() as db:
        schema(db)
        db.execute("BEGIN IMMEDIATE")
        from backend.domains.llm_wiki.reading_concurrency import check_reading_stop
        check_reading_stop()
        if db.execute("SELECT 1 FROM reading_reservations WHERE call_id=?", (call_id,)).fetchone():
            _record_attempt(call_id, amount)
            return
        balance = _balance(db, identifier)
        if guard := _forecast.get():
            guard.check(balance)
        if amount > balance.remaining:
            reason = "reading_budget_pending_cost" if balance.held else "reading_budget_exhausted"
            raise ReadingReservationDeclined(reason, identifier, amount)
        if owner := _owner.get():
            from backend.services import reading_queue
            if not reading_queue.try_reserve(db, owner, call_id, amount):
                # Commit only the queue pause before refusing the unreserved call.
                db.commit()
                raise ReadingBudgetError("reading_queue_budget_exhausted")
        db.execute("INSERT INTO reading_reservations VALUES (?,?,?,NULL)", (call_id, identifier, str(amount)))
        _record_attempt(call_id, amount)


def settled_without_charge(call_ids: list[str]) -> bool:
    """Replay only when every previously reserved attempt is proven free."""
    if not call_ids:
        return False
    with ledger.connect() as db:
        schema(db)
        for call_id in call_ids:
            row = db.execute("SELECT reported_usd FROM reading_reservations WHERE call_id=?", (call_id,)).fetchone()
            if row is None or ledger.decimal_cost(row["reported_usd"]) != 0:
                return False
    return True


def settle(db: Any, call_id: str, cost: Any) -> None:
    amount = ledger.decimal_cost(cost)
    if amount is not None:
        schema(db)
        db.execute("UPDATE reading_reservations SET reported_usd=? WHERE call_id=?", (str(amount), call_id))


def refine_reservation(db: Any, call_id: str, upper_bound: Any) -> None:
    """Replace a maximum-output hold with a conservative terminal-usage bound."""
    amount = ledger.decimal_cost(upper_bound)
    if amount is None or amount <= 0:
        return
    schema(db)
    row = db.execute("SELECT reserved_usd,reported_usd FROM reading_reservations WHERE call_id=?", (call_id,)).fetchone()
    if row is not None and row["reported_usd"] is None and amount != Decimal(row["reserved_usd"]):
        db.execute("UPDATE reading_reservations SET reserved_usd=? WHERE call_id=?", (str(amount), call_id))
