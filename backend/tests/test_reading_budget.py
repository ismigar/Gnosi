"""Protect money at the SDK boundary, including retries and durable reservations."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from types import SimpleNamespace
import uuid

import httpx
from langchain_openai import ChatOpenAI
import pytest

from backend.services import ai_usage_ledger as ledger, reading_budget as budget
from backend.services.ai_usage_transport import instrument


@pytest.mark.parametrize('asynchronous', [False, True])
def test_truncated_structured_response_records_reasoning_cost_and_settles_reservation(asynchronous):
    import asyncio
    from openai import LengthFinishReasonError
    from backend.domains.agent.structured_output import constrain_output
    requests = []
    def respond(request):
        requests.append(request)
        return httpx.Response(200, json={
            'id': 'gen-truncated', 'model': 'test', 'object': 'chat.completion', 'created': 1, 'is_byok': False,
            'choices': [{'index': 0, 'finish_reason': 'length',
                         'message': {'role': 'assistant', 'content': ''}}],
            'usage': {'prompt_tokens': 14441, 'completion_tokens': 16384, 'total_tokens': 30825,
                      'completion_tokens_details': {'reasoning_tokens': 16384}, 'cost': .01035815},
        })
    async def invoke_async(model):
        await model.ainvoke('source')
    identifier = budget.configure(.1)
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        model = instrument(ChatOpenAI(model='test', api_key='fake', base_url='https://test.invalid',
            max_tokens=16384, http_client=client,
            http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(respond))), 'openrouter', 'test')
        model = constrain_output(model, 'openrouter', {'type': 'object', 'properties': {
            'notes': {'type': 'string'}}, 'required': ['notes'], 'additionalProperties': False})
        with budget.session(identifier), pytest.raises(LengthFinishReasonError):
            asyncio.run(invoke_async(model)) if asynchronous else model.invoke('source')
    assert len(requests) == 1  # Never charge a hidden retry for a truncated response.
    with ledger.connect() as db:
        rows = [dict(row) for row in db.execute('select * from usage_calls')]
    assert len(rows) == 1
    assert rows[0]['status'] == 'failed'
    assert rows[0]['input_tokens'] == 14441 and rows[0]['reasoning_tokens'] == 16384
    assert rows[0]['cost_usd'] == '0.01035815' and rows[0]['cost_source'] == 'reported'
    assert budget.status(identifier)['reserved_usd'] == 0
    assert budget.status(identifier)['spent_usd'] == .01035815


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    from backend.config import app_config
    from backend.agent import model_catalog, model_router
    monkeypatch.setenv('GNOSI_DATA_DIR', str(tmp_path))
    monkeypatch.setattr(app_config, 'load_params', lambda **kwargs: SimpleNamespace(paths={}, get=lambda *args: None))
    monkeypatch.setattr(ledger, 'context_metadata', lambda: dict(agent_id='test', agent_name='', operation='', origin='', run_id='', workspace_id='', user_id='', profile=''))
    monkeypatch.setattr(model_catalog, 'catalog_model_cost', lambda *args: {'cost_in': 1, 'cost_out': 1})
    monkeypatch.setattr(model_router, 'load_registry', lambda **kwargs: [])


def test_concurrent_reservation_and_resume_cannot_reset_limit():
    identifier = budget.configure(.03)
    def call(number):
        with budget.session(identifier):
            try:
                budget.reserve(str(number), 'passage', {'max_tokens': 16384}, {'cost_in': 1, 'cost_out': 1}, 'openrouter')
                return True
            except budget.ReadingBudgetError:
                return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(call, range(8)))
    assert sum(results) == 1
    before = budget.status(identifier)
    assert budget.configure(.03, identifier) == identifier
    assert budget.status(identifier) == before
    assert not call(9)
    with pytest.raises(budget.ReadingBudgetError):
        budget.configure(.001, identifier)


def test_estimates_keep_reservation_until_real_cost_arrives():
    identifier = budget.configure(.03)
    with budget.session(identifier):
        budget.reserve('call', 'passage', {'max_tokens': 16384}, {'cost_in': 1, 'cost_out': 1}, 'openrouter')
    ledger.write_call(call_id='call', provider='openrouter', model_id='m', input_tokens=10, output_tokens=2,
                      cost_usd='.000012', cost_source='estimated', generation_id='gen-test')
    assert budget.status(identifier)['reserved_usd'] > 0
    assert not ledger.reconcile_cost('call', 'gen-wrong', '.001')
    assert ledger.reconcile_cost('call', 'gen-test', '.001')
    assert budget.status(identifier)['spent_usd'] == .001
    assert budget.status(identifier)['reserved_usd'] == 0


def test_blocked_sdk_request_never_reaches_transport():
    calls = []
    model = instrument(ChatOpenAI(model='test', api_key='fake', base_url='https://test.invalid', max_tokens=16384,
                      http_client=httpx.Client(transport=httpx.MockTransport(lambda request: calls.append(request)))), 'openrouter', 'test')
    with budget.session(budget.configure(.001)), pytest.raises(budget.ReadingBudgetError):
        model.invoke('original source')
    assert not calls


def test_sdk_hidden_retries_disabled_and_failed_request_retains_reservation():
    calls = []
    def response(request):
        calls.append(request)
        return httpx.Response(503, json={'error': {'message': 'unavailable'}})
    # Construct outside the session too: a pre-existing client cannot bypass it.
    model = instrument(ChatOpenAI(model='test', api_key='fake', base_url='https://test.invalid', max_tokens=16384,
                      http_client=httpx.Client(transport=httpx.MockTransport(response))), 'openrouter', 'test')
    identifier = budget.configure(.03)
    with budget.session(identifier), pytest.raises(Exception):
        model.invoke('original source')
    assert len(calls) == 1
    assert budget.status(identifier)['reserved_usd'] > 0
    with budget.session(identifier), pytest.raises(budget.ReadingBudgetError):
        model.invoke('retry')
    assert len(calls) == 1


@pytest.mark.parametrize('limit', [.03, .10])
@pytest.mark.parametrize('failure', [httpx.ConnectError, httpx.ReadError, httpx.ReadTimeout, 408, 429, 500, 503])
@pytest.mark.parametrize('asynchronous', [False, True])
def test_transport_recovery_retries_only_proven_connection_failures(monkeypatch, limit, failure, asynchronous):
    import asyncio
    from openai import APIConnectionError, APIStatusError
    from backend.domains.llm_wiki import recovery

    ambiguous = failure is not httpx.ConnectError
    recovers = not ambiguous
    waits, calls = [], []
    monkeypatch.setattr(recovery, 'time', SimpleNamespace(monotonic=lambda: 0, sleep=waits.append))
    monkeypatch.setattr(recovery, 'random', SimpleNamespace(uniform=lambda *_args: 0))
    def response(request):
        calls.append(request)
        if len(calls) == 1:
            if isinstance(failure, int):
                return httpx.Response(failure, json={'error': {'message': 'request outcome unknown'}})
            raise failure('simulated transport failure', request=request)
        return httpx.Response(200, json={'id': 'gen-offline-retry', 'object': 'chat.completion', 'created': 1, 'model': 'test', 'is_byok': False,
            'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'saved notes'}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 3, 'total_tokens': 13, 'cost': .001}})
    identifier = budget.configure(limit)
    async def invoke_async():
        async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
            model = instrument(ChatOpenAI(model='test', api_key='fake', base_url='https://test.invalid',
                max_tokens=16384, http_async_client=client), 'openrouter', 'test')
            return await model.ainvoke('source')
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        model = instrument(ChatOpenAI(model='test', api_key='fake', base_url='https://test.invalid',
            max_tokens=16384, http_client=client), 'openrouter', 'test')
        def run():
            return recovery.call_with_retry(lambda _timeout: asyncio.run(invoke_async()) if asynchronous else model.invoke('source'),
                on_wait=lambda: None, on_attempt=lambda: None)
        with budget.session(identifier):
            if recovers:
                assert run().content == 'saved notes'
            else:
                with pytest.raises(APIStatusError if isinstance(failure, int) else APIConnectionError):
                    run()
    assert waits == ([] if ambiguous else [5])
    assert len(calls) == (2 if recovers else 1)
    status = budget.status(identifier)
    assert status['limit_usd'] == limit
    assert (status['reserved_usd'] > 0) == ambiguous
    assert status['spent_usd'] == (.001 if recovers else 0)


def test_nested_retry_context_keeps_unknown_request_visible_across_copied_workers(monkeypatch):
    from contextvars import copy_context
    from backend.domains.llm_wiki import recovery
    waits, calls = [], []
    monkeypatch.setattr(recovery, 'time', SimpleNamespace(monotonic=lambda: 0, sleep=waits.append))
    monkeypatch.setattr(recovery, 'random', SimpleNamespace(uniform=lambda *_args: 0))

    def request(_timeout):
        call_id = str(uuid.uuid4())
        budget.reserve(call_id, 'source', {'max_tokens': 1}, {'cost_in': 1, 'cost_out': 1}, 'openrouter')
        calls.append(call_id)
        raise TimeoutError('response lost after transmission')

    def worker(_timeout):
        context = copy_context()
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(context.run, lambda: recovery.call_with_retry(
                request, on_wait=lambda: None, on_attempt=lambda: None)).result()

    identifier = budget.configure(.50)
    with budget.session(identifier), pytest.raises(TimeoutError):
        recovery.call_with_retry(worker, on_wait=lambda: None, on_attempt=lambda: None)
    assert len(calls) == 1 and waits == []
    assert budget.status(identifier)['reserved_usd'] > 0


def test_unknown_attempt_does_not_block_an_independent_pre_request_retry(monkeypatch):
    from backend.domains.llm_wiki import recovery
    monkeypatch.setattr(recovery, 'time', SimpleNamespace(monotonic=lambda: 0, sleep=lambda _seconds: None))
    attempts, failed_calls = [], []

    def failed(_timeout):
        failed_calls.append('unknown')
        budget.reserve('unknown', 'source', {'max_tokens': 1}, {'cost_in': 1, 'cost_out': 1}, 'openrouter')
        raise TimeoutError('response lost')

    def independent(_timeout):
        attempts.append('pre-request')
        if len(attempts) == 1:
            raise TimeoutError('not yet submitted to the model')
        return 'saved sibling'

    with budget.session(budget.configure(.50)):
        with pytest.raises(TimeoutError):
            recovery.call_with_retry(failed, on_wait=lambda: None, on_attempt=lambda: None)
        assert recovery.call_with_retry(independent, on_wait=lambda: None, on_attempt=lambda: None) == 'saved sibling'
    assert len(attempts) == 2 and len(failed_calls) == 1


def test_contextual_reader_does_not_checkpoint_or_replay_an_unknown_paid_request(monkeypatch):
    from copy import deepcopy
    from openai import APIConnectionError
    from backend.domains.llm_wiki import recovery
    from backend.domains.llm_wiki.contextual_reading import ContextualReader

    calls, waits = [], []
    checkpoints = {'saved-sibling': {'answer': {'notes': ['existing verified result']}}}
    before = deepcopy(checkpoints)
    monkeypatch.setattr(recovery, 'time', SimpleNamespace(monotonic=lambda: 0, sleep=waits.append))

    def response(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ReadTimeout('response lost after transmission', request=request)
        return httpx.Response(200, json={'id': 'gen-should-not-run', 'object': 'chat.completion', 'created': 1,
            'model': 'test', 'is_byok': False, 'choices': [{'index': 0, 'message': {'role': 'assistant',
            'content': '{"notes": []}'}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 3, 'total_tokens': 13, 'cost': .001}})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        model = instrument(ChatOpenAI(model='test', api_key='fake', base_url='https://test.invalid',
            max_tokens=16384, http_client=client), 'openrouter', 'test')
        dependencies = SimpleNamespace(input_budget=100000, execution_revision='fixture',
            count_tokens=lambda _text: 1, load_checkpoint=lambda _job, key: checkpoints.get(key),
            save_checkpoint=lambda _job, key, value: checkpoints.__setitem__(key, value),
            update_job=lambda *_args, **_kwargs: None,
            generate_text=lambda prompt, **_kwargs: (model.invoke(prompt).content, 'test'))
        reader = ContextualReader(dependencies, [], [{'content_hash': 'fixture', 'segments': [{'text': 'source'}]}],
            'Fixture book', 'en', [], [], job_id='job')
        identifier = budget.configure(.50)
        with budget.session(identifier), pytest.raises(APIConnectionError):
            reader.ask('pending', 'extract', {}, lambda _answer: None)
    assert len(calls) == 1 and waits == []
    assert checkpoints == before and reader.models == []
    assert budget.status(identifier)['reserved_usd'] > 0
    with ledger.connect() as db:
        assert [row['status'] for row in db.execute('SELECT status FROM usage_calls')] == ['failed']


def test_unknown_tariff_or_unbounded_output_fails_closed():
    with budget.session(budget.configure(.50)):
        for parameters, rates in [({}, {'cost_in': 1, 'cost_out': 1}), ({'max_tokens': 1}, None),
                                  ({'max_tokens': 1}, {'cost_in': 'NaN', 'cost_out': 0})]:
            with pytest.raises(budget.ReadingBudgetError):
                budget.reserve(uuid.uuid4().hex, 'source', parameters, rates, 'openrouter')


def test_inline_reported_cost_releases_only_its_reservation():
    identifier = budget.configure(.10)
    with budget.session(identifier):
        budget.reserve('one', 'source', {'max_tokens': 16384}, {'cost_in': 1, 'cost_out': 1}, 'openrouter')
        budget.reserve('two', 'source', {'max_tokens': 16384}, {'cost_in': 1, 'cost_out': 1}, 'openrouter')
    ledger.write_call(call_id='one', provider='openrouter', model_id='m', input_tokens=10, output_tokens=2,
                      cost_usd='.001', cost_source='reported')
    result = budget.status(identifier)
    assert Decimal(str(result['spent_usd'])) == Decimal('.001')
    assert result['reserved_usd'] > 0


def test_successful_sdk_request_stores_real_cost_and_releases_hold():
    def response(request):
        return httpx.Response(200, json={'id':'gen-offline', 'object':'chat.completion', 'created':1, 'model':'test', 'is_byok':False,
            'choices':[{'index':0, 'message':{'role':'assistant','content':'validated notes'}, 'finish_reason':'stop'}],
            'usage':{'prompt_tokens':10, 'completion_tokens':3, 'total_tokens':13, 'cost':.001}})
    identifier = budget.configure(.50)
    with budget.session(identifier):
        model = instrument(ChatOpenAI(model='test', api_key='fake', base_url='https://test.invalid', max_tokens=16384,
                          http_client=httpx.Client(transport=httpx.MockTransport(response))), 'openrouter', 'test')
        model.invoke('original source')
    result = budget.status(identifier)
    assert result['spent_usd'] == .001 and result['reserved_usd'] == 0
    with ledger.connect() as db:
        row = db.execute('SELECT cost_source,cost_usd FROM usage_calls').fetchone()
        assert row['cost_source'] == 'reported' and Decimal(row['cost_usd']) == Decimal('.001')


def test_every_agent_and_restart_share_the_total_for_one_book_but_other_books_are_independent():
    old = budget.configure(25)
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_reservations VALUES (?,?,?,?)", ("reader", old, "2.00", "1.70"))
    book = budget.BookAccount("vault/table/book", (old,))
    first = budget.configure(5, book=book)
    again = budget.configure(5, book=book)
    assert first != again
    def reserve(item):
        identifier, call_id = item
        with budget.session(identifier):
            try:
                budget.reserve(call_id, "evidence", {"max_tokens": 2_000_000},
                               {"cost_in": 0, "cost_out": 1}, "example")
            except budget.ReadingBudgetError:
                return False
            return True
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(reserve, [(first, "review"), (again, "retry")])) == 1
    for identifier, expected_remaining in ((first, 1.10), (again, 1.10), (old, 21.10)):
        current = budget.status(identifier)
        assert current["spent_usd"] == 1.70 and current["reserved_usd"] == 2.20
        assert current["remaining_usd"] == expected_remaining
    assert not reserve((again, "synthesis"))
    separate = budget.configure(5, book=budget.BookAccount("vault/table/other-book", ()))
    assert reserve((separate, "other-synthesis"))
    raised = budget.configure(12.5, book=book)
    assert budget.status(raised)["limit_usd"] == 12.5


def test_legacy_book_preserves_stored_limit_and_rejects_limit_below_committed_cost():
    first, second = budget.configure(10), budget.configure(25)
    with ledger.connect() as db:
        db.executemany("INSERT INTO reading_reservations VALUES (?,?,?,?)", [
            ("old-charge", first, "3.00", "2.50"), ("old-hold", second, "3.50", None)])
    book = budget.BookAccount("a/resource", (first, second))
    quote = budget.status(second, book)
    assert (quote["limit_usd"], quote["spent_usd"], quote["reserved_usd"], quote["remaining_usd"]) == (25, 2.5, 3.5, 19.0)
    for resume in (second, ""):
        with pytest.raises(budget.ReadingBudgetError, match="below_committed"):
            budget.configure(5, resume, book=book)
    assert budget.status(first)["limit_usd"] == 10 and budget.status(second)["limit_usd"] == 25
    with ledger.connect() as db:
        assert db.execute("SELECT count(*) FROM reading_budgets").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM reading_budget_books").fetchone()[0] == 0


def test_book_status_recovers_history_when_latest_job_lost_its_budget_link(monkeypatch, tmp_path):
    from backend.services import llm_wiki_storage as jobs
    old = budget.configure(25)
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_reservations VALUES (?,?,?,?)", ("historic", old, "5.50", None))
    monkeypatch.setattr(jobs, "resource_budget_ids", lambda table, book: (old,) if book == "old-book" else ())
    status = budget.book_status("", tmp_path, "table", "old-book")
    assert status == {"id": old, "limit_usd": 25.0, "spent_usd": 0.0, "reserved_usd": 5.5, "remaining_usd": 19.5}
    assert budget.book_status("", tmp_path, "table", "new-book") is None


def test_operator_grant_limits_old_and_new_book_budgets_across_retries_and_settlement():
    from backend.services.reading_budget_grant import authorize

    historic, latest = budget.configure(25), budget.configure(25)
    book = budget.BookAccount("vault/table/book", (historic, latest))
    with ledger.connect() as db:
        db.executemany("INSERT INTO reading_reservations VALUES (?,?,?,?)", [
            ("old-response", historic, "7", "6"), ("old-hold", latest, "10.8", None)])
    grant = {"total_usd": Decimal("21.50"), "additional_usd": Decimal("5")}
    authorize(book, latest, **grant)
    assert budget.status(latest)["remaining_usd"] == 4.7
    with pytest.raises(budget.ReadingBudgetError, match="exceeds_book_limit"):
        budget.configure(21.51, latest, book=book)
    other_book = budget.BookAccount("vault/table/other", ())
    other_budget = budget.configure(21.5, book=other_book)
    assert budget.status(other_budget)["limit_usd"] == 21.5
    with pytest.raises(budget.ReadingBudgetError, match="mismatch"):
        authorize(other_book, latest, **grant)
    restarted = budget.configure(21.5, book=book)

    def reserve(identifier, name, million_tokens):
        with budget.session(identifier):
            budget.reserve(name, [], {"max_tokens": million_tokens * 1_000_000},
                           {"cost_in": 0, "cost_out": 1}, "test")

    with pytest.raises(budget.ReadingBudgetError, match="pending_cost"):
        reserve(latest, "over-lifetime", 5)
    reserve(latest, "review", 2)
    with ledger.connect() as db:
        budget.settle(db, "old-hold", 0)
        budget.settle(db, "review", 2)
    authorize(book, latest, **grant)
    with pytest.raises(budget.ReadingBudgetError, match="already_exists"):
        authorize(book, latest, total_usd=Decimal(30), additional_usd=Decimal(15))
    assert budget.status(restarted)["remaining_usd"] == 3

    def compete(args):
        try:
            reserve(*args, 2)
            return True
        except budget.ReadingBudgetError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(compete, [(historic, "repair"), (restarted, "synthesis")])) == 1
    assert budget.status(latest)["remaining_usd"] == .8
    with ledger.connect() as db:
        assert db.execute("SELECT count(*) FROM reading_book_grant_baseline").fetchone()[0] == 2
    with pytest.raises(budget.ReadingBudgetError):
        reserve(restarted, "cannot-refill-from-old-settlement", 1)


def test_direct_providers_refine_estimated_reservation_on_completion():
    identifier = budget.configure(1.0)
    with budget.session(identifier):
        budget.reserve("anthropic-ok", "passage", {"max_tokens": 16384}, {"cost_in": 3, "cost_out": 15}, "anthropic", "claude")
        budget.reserve("google-fail", "passage", {"max_tokens": 16384}, {"cost_in": 1, "cost_out": 5}, "google", "gemini")
    before = budget.status(identifier)["reserved_usd"]
    ledger.write_call(call_id="anthropic-ok", provider="anthropic", model_id="claude",
                      input_tokens=1000, output_tokens=200, cost_usd="0.006", cost_source="estimated",
                      status="completed", refine_budget=True)
    ledger.write_call(call_id="google-fail", provider="google", model_id="gemini",
                      input_tokens=1000, output_tokens=0, cost_usd="0.001", cost_source="estimated",
                      status="failed", refine_budget=True)
    after = budget.status(identifier)
    assert after["spent_usd"] == 0
    assert after["reserved_usd"] < before
    # anthropic-ok refined to 0.006 * 1.10 = 0.0066; google-fail kept its initial reservation.
    with ledger.connect() as db:
        rows = dict(db.execute("SELECT call_id, reserved_usd FROM reading_reservations WHERE budget_id=?", (identifier,)).fetchall())
    assert Decimal(rows["anthropic-ok"]) == Decimal("0.00660")
    assert Decimal(rows["google-fail"]) > Decimal("0.01")


def test_extend_book_budget_grant_adds_allowance_and_updates_ceiling():
    from backend.services.reading_budget_grant import authorize, extend

    first = budget.configure(5.0)
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_reservations VALUES (?,?,?,?)", ("spent-1", first, "5", "4.8"))
    book = budget.BookAccount("book-extend", (first,))
    authorize(book, first, total_usd=Decimal("10"), additional_usd=Decimal("5"))
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_reservations VALUES (?,?,?,?)", ("spent-2", first, "5", "5.0"))
    assert budget.status(first)["remaining_usd"] == 0

    extended = extend(book, first, additional_usd=Decimal("15"), operation_id="first-operation")
    assert extended["limit_usd"] == 25.0
    assert extended["authorized_limit_usd"] == 25.0
    assert extended["additional_remaining_usd"] == 15.0
    assert extended["remaining_usd"] == 15.0

    replay = extend(book, first, additional_usd=Decimal("15"), operation_id="first-operation")
    assert replay["limit_usd"] == 25.0
    with pytest.raises(budget.ReadingBudgetError, match="extension_conflict"):
        extend(book, first, additional_usd=Decimal("16"), operation_id="first-operation")

    again = extend(book, first, additional_usd=Decimal("2"), operation_id="added-operation")
    assert again["limit_usd"] == 27.0
    assert again["additional_remaining_usd"] == 17.0
    assert again["remaining_usd"] == 17.0

    # Extending a book with no prior grant creates one above its current ceiling.
    second = budget.configure(5.0)
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_reservations VALUES (?,?,?,?)", ("spent-3", second, "5", "4.9"))
    fresh_book = budget.BookAccount("book-extend-fresh", (second,))
    created = extend(fresh_book, second, additional_usd=Decimal("10"), operation_id="second-operation")
    assert created["limit_usd"] == 15.0
    assert created["authorized_limit_usd"] == 15.0
    assert created["remaining_usd"] == 10.1


def test_verified_dialog_extensions_recover_unused_budget_after_migration():
    from backend.services.reading_budget_grant import extend

    identifier = budget.configure(10)
    book = budget.BookAccount("existing", (identifier,))
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_budget_books VALUES (?,?)", (identifier, book.key))
        db.execute("INSERT INTO reading_book_grants (book_key,total_usd,additional_usd) VALUES ('existing','10','5')")
        db.execute("INSERT INTO reading_book_grant_extensions VALUES ('existing','first','5')")
        db.executemany("INSERT INTO reading_reservations VALUES (?,?,?,?)", [
            ("initial", identifier, "1", "0.74"), ("later", identifier, "5", "4.83")])
        db.execute("INSERT INTO reading_book_grant_baseline VALUES ('existing','initial')")
    assert budget.status(identifier)["remaining_usd"] == 0.17
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_cumulative_books VALUES ('existing')")
    assert budget.status(identifier)["remaining_usd"] == 4.43
    with budget.session(identifier):
        budget.reserve("review", [], {"max_tokens": 1_000_000}, {"cost_in": 0, "cost_out": 1}, "test")
    for _ in range(2):
        result = extend(book, identifier, additional_usd=Decimal("8"), operation_id="second")
        assert result["limit_usd"] == 18
        assert result["remaining_usd"] == 11.33
    with ledger.connect() as db:
        budget.settle(db, "review", 0)
    assert budget.status(identifier)["remaining_usd"] == 12.43


def test_operator_increase_preserves_holds_and_the_original_baseline():
    from backend.services.reading_budget_grant import authorize, increase_ceiling

    identifier = budget.configure(25)
    book = budget.BookAccount("vault/table/book", (identifier,))
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_reservations VALUES (?,?,?,?)", ("old", identifier, "16.5", None))
    authorize(book, identifier, total_usd=Decimal("21.50"), additional_usd=Decimal(5))
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_reservations VALUES (?,?,?,?)", ("new", identifier, "4.9", None))
    for _ in range(2):
        increase_ceiling(book, identifier, previous=Decimal("21.50"), total=Decimal(40))
        result = budget.status(identifier)
        assert result["reserved_usd"] == 21.4 and result["remaining_usd"] == 18.6
        assert result["authorized_limit_usd"] == 40 and result["additional_remaining_usd"] == 18.6
    with pytest.raises(budget.ReadingBudgetError, match="grant_mismatch"):
        increase_ceiling(book, identifier, previous=Decimal(30), total=Decimal(50))
    with ledger.connect() as db:
        assert [row[0] for row in db.execute("SELECT call_id FROM reading_book_grant_baseline")] == ["old"]


def test_budget_pause_preserves_refused_balance_for_reopened_dialog(monkeypatch):
    from backend.services import llm_wiki, llm_wiki_actions

    job = {"job_id": "job", "phase": "partial", "error": "reading_budget_exhausted",
           "budget": {"id": "book", "remaining_usd": 0.17}}
    monkeypatch.setattr(llm_wiki, "get_job_status", lambda *_: dict(job))
    assert llm_wiki_actions.process_status("book")["budget"] == job["budget"]


def test_preexisting_mixed_operator_grant_and_dialog_extension_remain_restricted():
    from backend.services.reading_budget_grant import extend

    identifier = budget.configure(53)
    book = budget.BookAccount("mixed", (identifier,))
    with ledger.connect() as db:
        db.execute("INSERT INTO reading_budget_books VALUES (?,?)", (identifier, book.key))
        db.execute("INSERT INTO reading_book_grants (book_key,total_usd,additional_usd) VALUES ('mixed','53','5')")
        db.execute("INSERT INTO reading_book_grant_extensions VALUES ('mixed','first','3')")
        db.execute("INSERT INTO reading_reservations VALUES (?,?,?,?)", ("old", identifier, "1", "1"))
        db.execute("INSERT INTO reading_book_grant_baseline VALUES ('mixed','old')")
    assert budget.status(identifier)["remaining_usd"] == 5
    result = extend(book, identifier, additional_usd=Decimal("3"), operation_id="second")
    assert result["remaining_usd"] == 8


@pytest.mark.parametrize("increase", ["8.656041375877777", "8.656041375877779"])
def test_resume_compares_cents_and_preserves_exact_ceiling(increase):
    import json
    from backend.services.reading_budget_grant import extend

    identifier = budget.configure(5.410025859923611)
    book = budget.BookAccount("wire", (identifier,))
    extend(book, identifier, additional_usd=Decimal("5.410025859923611"), operation_id="first")
    extend(book, identifier, additional_usd=Decimal(increase), operation_id="second")
    exact = Decimal("10.820051719847222") + Decimal(increase)
    wire = json.loads(json.dumps(budget.status(identifier)))["limit_usd"]
    assert Decimal(str(wire)) != exact
    assert budget.configure(wire, identifier, book=book) == identifier
    for value in (19.48, 19.484999):
        assert budget.configure(value, identifier, book=book) == identifier
    for value in (19.485, 19.49):
        with pytest.raises(budget.ReadingBudgetError, match="exceeds_book_limit"):
            budget.configure(value, identifier, book=book)
    with ledger.connect() as db:
        assert Decimal(db.execute("SELECT limit_usd FROM reading_budgets WHERE id=?", (identifier,)).fetchone()[0]) == exact

    budget.configure(19.475, identifier, book=book)
    assert budget.status(identifier)["limit_usd"] == 19.475


def test_unchanged_json_limit_at_half_cent_boundary():
    from backend.services.reading_budget_grant import extend

    identifier = budget.configure(10)
    book = budget.BookAccount("half-cent", (identifier,))
    extend(book, identifier, additional_usd=Decimal("9.484999999999999"), operation_id="first")
    wire = budget.status(identifier)["limit_usd"]
    assert wire == 19.485
    budget.configure(wire, identifier, book=book)
    with ledger.connect() as db:
        assert db.execute("SELECT limit_usd FROM reading_budgets WHERE id=?", (identifier,)).fetchone()[0] == "19.484999999999999"


@pytest.mark.parametrize("limit,blocked", [(2, False), (1.2, False), (1.1999, True)])
def test_forecast_guard_distinguishes_quote_from_limit(monkeypatch, limit, blocked):
    from backend.services import llm_wiki_storage, reading_progress
    identifier = budget.configure(limit)
    plan = reading_progress.baseline({"cost_usd": 1})
    job = {"progress": 50, "reading_plan": plan}
    monkeypatch.setattr(llm_wiki_storage, "get_job_status", lambda _: job)
    with budget.session(identifier, forecast=budget.ForecastGuard("job")):
        def reserve(key):
            budget.reserve(key, "text", {"max_tokens": 10}, {"cost_in": 1, "cost_out": 1}, "openrouter")

        reserve("first")
        with ledger.connect() as db:
            budget.settle(db, "first", .6)
        assert reading_progress.forecast(job, budget.status(identifier), plan)["forecast_warning"]
        if blocked:
            with pytest.raises(budget.ReadingBudgetError, match="forecast_exceeded"):
                reserve("second")
            job["progress"] = 99
            with pytest.raises(budget.ReadingBudgetError, match="forecast_exceeded"):
                reserve("third")
            assert budget.status(identifier)["reserved_usd"] == 0
        else:
            reserve("second")
            assert budget.status(identifier)["reserved_usd"] > 0


def test_trial_limit_cannot_enlarge_or_reset_an_account():
    identifier = budget.configure(1)
    rates = {"cost_in": 1, "cost_out": 1}
    with budget.session(identifier), budget.trial_limit(identifier, Decimal("0.03")):
        budget.reserve("a", "text", {"max_tokens": 16384}, rates, "openrouter")
        with budget.trial_limit(identifier, Decimal("100")):
            assert not budget.fits_remaining(Decimal("0.02"))
            with pytest.raises(budget.ReadingReservationDeclined):
                budget.reserve("b", "text", {"max_tokens": 16384}, rates, "openrouter")
        with pytest.raises(budget.ReadingBudgetError), budget.session("other"):
            pytest.fail("Switched budget")
    assert budget.status(identifier)["limit_usd"] == 1
    with budget.session(identifier), budget.trial_limit(identifier, Decimal("0.03")):
        assert not budget.fits_remaining(Decimal("0.02"))


def test_qualification_observes_free_attempts_without_changing_retry_accounting():
    from decimal import Decimal
    from backend.services import reading_budget

    with reading_budget.attempted_requests() as paid:
        with reading_budget.attempted_requests(include_free=True) as calls:
            reading_budget._record_attempt("free", Decimal(0))
            reading_budget._record_attempt("retry", Decimal(0))
            reading_budget._record_attempt("metered", Decimal("0.001"))
        reading_budget._record_attempt("other", Decimal(0))
    assert calls == ["free", "retry", "metered"]
    assert paid == ["metered"]
