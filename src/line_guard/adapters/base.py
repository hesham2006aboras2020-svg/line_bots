"""Abstract boundary for documented and authorized event sources."""

from abc import ABC, abstractmethod
from collections.abc import Callable

from ..models import GroupEvent


EventHandler = Callable[[GroupEvent], None]


class EventSource(ABC):
    """An event source must use a documented, authorized integration."""

    @abstractmethod
    def start(self, handler: EventHandler) -> None:
        """Begin delivering normalized events to the handler."""

    @abstractmethod
    def stop(self) -> None:
        """Stop event delivery and release resources."""
