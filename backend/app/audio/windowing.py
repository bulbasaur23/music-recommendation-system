"""Choose which 30 s windows of a track to analyse.

Catalog tracks are 30 s previews. To compare a full-length upload fairly, we
analyse up to ``max_windows`` evenly spaced 30 s windows from its middle 80%
(intros/outros/fade-outs are not representative) and average the features.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Window:
    offset: float  # seconds from the start
    duration: float


def plan_windows(
    total_seconds: float,
    window_seconds: float = 30.0,
    max_windows: int = 4,
    edge_fraction: float = 0.10,
) -> list[Window]:
    if total_seconds <= 0:
        return []
    if total_seconds <= window_seconds:
        return [Window(0.0, total_seconds)]  # previews and short clips: everything

    start = total_seconds * edge_fraction
    end = total_seconds * (1 - edge_fraction)
    if end - start < window_seconds:  # short-ish track: centre one window
        mid = total_seconds / 2
        return [Window(max(0.0, mid - window_seconds / 2), window_seconds)]

    usable = end - start - window_seconds  # range of valid window starts
    count = min(max_windows, int(usable // window_seconds) + 1)
    if count == 1:
        return [Window(start + usable / 2, window_seconds)]
    step = usable / (count - 1)
    return [Window(round(start + i * step, 3), window_seconds) for i in range(count)]
