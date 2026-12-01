"""Bounded process-local publish/subscribe hub used by the SSE Live Tail."""
from __future__ import annotations

import asyncio
from collections import OrderedDict, deque
from dataclasses import dataclass
import threading
from typing import Any


@dataclass
class Subscription:
    project_id: int
    queue: asyncio.Queue
    loop: asyncio.AbstractEventLoop


class LiveEventHub:
    def __init__(self, *, max_connections: int = 100, max_per_project: int = 20,
                 queue_size: int = 100, history_size: int = 500, max_projects: int = 128):
        self.max_connections = max_connections
        self.max_per_project = max_per_project
        self.queue_size = queue_size
        self.history_size = history_size
        self.max_projects = max_projects
        self._lock = threading.RLock()
        self._subscriptions: dict[int, set[int]] = {}
        self._subscribers: dict[int, Subscription] = {}
        self._history: OrderedDict[int, deque[dict[str, Any]]] = OrderedDict()
        self._sequence = 0

    def subscribe(self, project_id: int, last_event_id: str | None = None) -> tuple[Subscription, bool]:
        loop = asyncio.get_running_loop()
        with self._lock:
            ids = self._subscriptions.setdefault(project_id, set())
            if len(self._subscribers) >= self.max_connections or len(ids) >= self.max_per_project:
                raise OverflowError("Live Tail connection limit reached")
            queue: asyncio.Queue = asyncio.Queue(maxsize=self.queue_size)
            subscription = Subscription(project_id, queue, loop)
            token = id(subscription)
            ids.add(token)
            self._subscribers[token] = subscription
            missed = False
            if last_event_id:
                try:
                    cursor = int(last_event_id)
                except ValueError:
                    cursor = self._sequence
                    missed = True
                history = list(self._history.get(project_id, ()))
                if cursor > self._sequence:
                    missed = True
                    cursor = self._sequence
                if history and cursor < int(history[0]["id"]) - 1:
                    missed = True
                for item in history:
                    if int(item["id"]) > cursor:
                        if queue.full():
                            missed = True
                            break
                        queue.put_nowait(item)
            return subscription, missed

    def unsubscribe(self, subscription: Subscription) -> None:
        token = id(subscription)
        with self._lock:
            self._subscribers.pop(token, None)
            project_subscribers = self._subscriptions.get(subscription.project_id)
            if project_subscribers is not None:
                project_subscribers.discard(token)
                if not project_subscribers:
                    self._subscriptions.pop(subscription.project_id, None)

    def publish(self, event: dict[str, Any]) -> None:
        project_id = event.get("project_id")
        if not isinstance(project_id, int) or project_id <= 0:
            return
        with self._lock:
            self._sequence += 1
            item = {"id": str(self._sequence), **event}
            history = self._history.get(project_id)
            if history is None:
                while len(self._history) >= self.max_projects:
                    evicted_project, _events = self._history.popitem(last=False)
                    if evicted_project in self._subscriptions:
                        self._history[evicted_project] = _events
                        break
                if len(self._history) < self.max_projects:
                    self._history[project_id] = deque(maxlen=self.history_size)
                    history = self._history[project_id]
            if history is not None:
                history.append(item)
                self._history.move_to_end(project_id)
            subscribers = [self._subscribers[token] for token in self._subscriptions.get(project_id, ())
                           if token in self._subscribers]
        for subscription in subscribers:
            def offer(target=subscription, payload=item):
                if target.queue.full():
                    try:
                        target.queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    target.queue.put_nowait(payload)
                except asyncio.QueueFull:
                    pass
            if not subscription.loop.is_closed():
                subscription.loop.call_soon_threadsafe(offer)


live_event_hub = LiveEventHub()
