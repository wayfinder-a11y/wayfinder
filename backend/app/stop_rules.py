"""Decides when a simulated user cannot continue.

The same rules and the same number of steps apply before and after the repair, so the two passes are comparable.
An opinion of a model about the page is not a reason to stop. Only an event on the page is.
"""

from __future__ import annotations

TRAP_STOPS = 6
MAX_FAILED_TRIES = 3


class StopRules:
    def __init__(self) -> None:
        self._tab_stops: list[str] = []
        self._failed_tries = 0

    def tab_stop(self, selector: str | None, many_stops: bool = False) -> None:
        """Record where the focus is after one press of the Tab key. Typing in a field is not a Tab stop."""
        if many_stops and self._tab_stops[-1:] == [selector]:
            return  # the next part of the same video or date field
        self._tab_stops.append(selector or "body")

    def try_result(self, worked: bool) -> None:
        self._failed_tries = 0 if worked else self._failed_tries + 1

    def reason(self) -> str | None:
        last = self._tab_stops[-TRAP_STOPS:]
        if len(last) == TRAP_STOPS and len(set(last)) <= 2:
            return f"The Tab key stayed on the same {len(set(last))} item{'s' if len(set(last)) > 1 else ''}."
        if self._failed_tries >= MAX_FAILED_TRIES:
            return f"{MAX_FAILED_TRIES} tries in a row did not work."
        return None


def out_of_steps(max_steps: int) -> str:
    return f"The task was not finished after {max_steps} steps."
