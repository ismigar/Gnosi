"""Bound independent reading work while retaining one state coordinator."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import ContextVar, copy_context
from dataclasses import dataclass, replace
from queue import Queue
from threading import Event
from typing import TYPE_CHECKING, Generic, TypeVar

from backend.services.agent_cancellation import AgentTurnCancelled

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader

_stop: ContextVar[Event | None] = ContextVar("reading_parallel_stop", default=None)
Item = TypeVar("Item")
Value = TypeVar("Value")


def check_reading_stop() -> None:
    stop = _stop.get()
    if stop is not None and stop.is_set():
        raise AgentTurnCancelled("reading_parallel_stopped")


def reading_worker(reader: ContextualReader, *, owners: tuple[str, ...] | None = None,
                   on_findings: Callable[[list[str]], None] | None = None) -> ContextualReader:
    worker = replace(reader, models=[], warnings=[], report_progress=False,
                     checkpoint_owners=reader.checkpoint_owners if owners is None else owners, on_audit_findings=on_findings)
    for name in ("pdf_edges", "pdf_running_margins", "pdf_body_slices", "legacy_pdf_edges", "ambiguous_pdf_segments"):
        if name in reader.__dict__:
            worker.__dict__[name] = reader.__dict__[name]
    return worker


@dataclass
class ReadingOutcome(Generic[Item, Value]):
    item: Item
    future: Future[Value]

    @property
    def error(self) -> Exception | None:
        failure = self.future.exception()
        if failure is not None and not isinstance(failure, Exception):
            raise failure
        return failure


def reading_queue(
    items: Iterable[Item],
    work: Callable[[Item, Callable[[list[str]], None]], Value],
    *,
    workers: int,
    pause_on_error: Callable[[Exception], bool],
    stop_on_error: Callable[[Item, Exception], bool],
    on_findings: Callable[[Item, list[str]], None] | None = None,
) -> Iterator[ReadingOutcome[Item, Value]]:
    """Refill a free slot as soon as it finishes, then drain on a failure."""
    stop = Event()
    pause = Event()
    started = Event()
    events: Queue[tuple[Item, Future[Value] | list[str]]] = Queue()
    source = iter(items)

    def run(item: Item) -> Value:
        started.wait()
        token = _stop.set(stop)
        try:
            check_reading_stop()
            return work(item, lambda findings: events.put((item, findings)))
        except Exception as error:
            if pause_on_error(error):
                pause.set()
            if stop_on_error(item, error):
                stop.set()
            raise
        finally:
            _stop.reset(token)

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="reading") as pool:
        active = 0

        def submit() -> bool:
            if pause.is_set() or stop.is_set():
                return False
            try:
                item = next(source)
            except StopIteration:
                return False
            future = pool.submit(copy_context().run, run, item)
            future.add_done_callback(lambda result: events.put((item, result)))
            return True

        try:
            while active < workers and submit():
                active += 1
            started.set()
            while active:
                item, result = events.get()
                if isinstance(result, list):
                    if on_findings:
                        on_findings(item, result)
                    continue
                active -= 1
                yield ReadingOutcome(item, result)
                if submit():
                    active += 1
        finally:
            stop.set()
            started.set()


def is_sibling_stop(error: Exception) -> bool:
    return isinstance(error, AgentTurnCancelled) and str(error) == "reading_parallel_stopped"
