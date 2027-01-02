"""Replies that keep generating after the client that asked for them has gone.

A reply is produced by a background thread and recorded frame by frame. An HTTP
response only tails that record, so a closed tab or a reloaded page stops
nothing: the reply runs to the end and is stored, and the page can attach to
the record again to catch up on what it missed.
"""

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext

from public.storage.jsonio import KeyedLocks
from .reply import reply_running


class Live:
    """The frames of one reply, and whether the reply has ended."""

    def __init__(self) -> None:
        """Start an empty record."""
        self.frames: list[str] = []
        self.finished = False
        self._ready = threading.Condition()

    def append(
        self,
        frame: str,
    ) -> None:
        """Add one frame to the end of the record.

        Args:
            frame (str): Server-sent event frame.
        """
        with self._ready:
            self.frames.append(frame)
            self._ready.notify_all()

    def finish(
        self,
    ) -> None:
        """Mark the record as complete and wake every reader."""
        with self._ready:
            self.finished = True
            self._ready.notify_all()

    def tail(
        self,
        after: int = 0,
    ) -> Iterator[str]:
        """Read the record from a position on, waiting for frames until the reply ends.

        Args:
            after (int): Number of frames to skip; 0 reads the whole record.

        Yields:
            str: Server-sent event frames in order.
        """
        index = after
        while True:
            with self._ready:
                while index >= len(self.frames) and not self.finished:
                    self._ready.wait(timeout=1.0)
                if index >= len(self.frames):
                    return
                frames = self.frames[index:]
                index = len(self.frames)
            yield from frames


class LiveReplies:
    """The replies being generated, one per chat."""

    def __init__(self) -> None:
        """Start without any reply."""
        self._lives: dict[str, Live] = {}
        self._guard = threading.Lock()

    def start(
        self,
        chat_id: str,
        produce: Callable[[], Iterator[str]],
        describe_error: Callable[[Exception], str],
    ) -> Live:
        """Generate a reply in the background and record it.

        Args:
            chat_id (str): Chat the reply belongs to.
            produce (Callable[[], Iterator[str]]): Function that yields the
                frames of the reply; it runs in its own thread.
            describe_error (Callable[[Exception], str]): Message for a frame
                that reports a failure outside the reply's own error handling.

        Returns:
            Live: The record of the reply, which can be tailed at once.
        """
        live = Live()
        with self._guard:
            self._lives[chat_id] = live

        def run() -> None:
            """Produce the frames of the reply and complete the record."""
            try:
                for frame in produce():
                    live.append(frame)
            except Exception as error:
                live.append(f"data: {json.dumps({'type': 'error', 'message': describe_error(error)})}\n\n")
            finally:
                live.finish()
                with self._guard:
                    if self._lives.get(chat_id) is live:
                        self._lives.pop(chat_id)

        threading.Thread(target=run, name=f"reply-{chat_id[:8]}", daemon=True).start()
        return live

    def get(
        self,
        chat_id: str,
    ) -> Live | None:
        """Find the record of the reply a chat is generating.

        Args:
            chat_id (str): Chat ID.

        Returns:
            Live | None: The record, or None when the chat is not generating.
        """
        with self._guard:
            return self._lives.get(chat_id)


live_replies = LiveReplies()
_project_locks = KeyedLocks()
_chat_locks = KeyedLocks()


class ReplyInProgress(Exception):
    """A destructive change or new reply would conflict with a running reply."""


def is_generating(
    chat_id: str,
) -> bool:
    """Include the final stream frames and branch restoration in the busy period."""
    live = live_replies.get(chat_id)
    return reply_running(chat_id) or (live is not None and not live.finished)


def project_guard(
    project_id: str | None,
):
    """Serialize project deletion with chat creation and reply registration."""
    return _project_locks.acquire(project_id) if project_id is not None else nullcontext()


@contextmanager
def idle_chat(
    chat_id: str,
    project_id: str | None = None,
) -> Iterator[None]:
    """Guard a chat mutation until the write and any reply registration finish.

    Args:
        chat_id (str): Conversation being changed.
        project_id (str | None): Owning project, if any.

    Yields:
        None: The chat is idle and protected against concurrent starts.
    """
    with project_guard(project_id), _chat_locks.acquire(chat_id):
        if is_generating(chat_id):
            raise ReplyInProgress("Stop the current reply before changing this chat.")
        yield
