"""Decoding frames from a stored original, read-only.

Frame index i is the i-th frame the decoder produces for the first video
stream, the same numbering the pose file uses.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import av
import numpy as np


@dataclass(frozen=True)
class DecodedFrame:
    index: int
    pts: int | None
    pts_seconds: float | None
    rgb: np.ndarray  # height x width x 3, uint8


def iter_frames(path: Path) -> Iterator[DecodedFrame]:
    with av.open(str(path), mode="r") as container:
        stream = container.streams.video[0]
        tb = stream.time_base
        for i, frame in enumerate(container.decode(stream)):
            pts = frame.pts
            yield DecodedFrame(
                index=i,
                pts=pts,
                pts_seconds=float(pts * tb) if pts is not None and tb is not None else None,
                rgb=frame.to_ndarray(format="rgb24"),
            )


def count_frames(path: Path) -> int:
    """Count decodable frames by decoding the whole stream (container counts can be absent or wrong)."""
    n = 0
    with av.open(str(path), mode="r") as container:
        stream = container.streams.video[0]
        for _ in container.decode(stream):
            n += 1
    return n


def sample_indices(total: int, wanted: int) -> list[int]:
    """Up to ``wanted`` frame indices spread evenly across ``total`` frames, first and last included."""
    if total <= 0 or wanted <= 0:
        return []
    if total <= wanted:
        return list(range(total))
    if wanted == 1:
        return [0]
    step = (total - 1) / (wanted - 1)
    return sorted({round(k * step) for k in range(wanted)})


def read_frame(path: Path, index: int) -> DecodedFrame | None:
    for frame in iter_frames(path):
        if frame.index == index:
            return frame
        if frame.index > index:
            break
    return None


def read_frames(path: Path, indices: list[int]) -> Iterator[DecodedFrame]:
    wanted = set(indices)
    last = max(wanted) if wanted else -1
    for frame in iter_frames(path):
        if frame.index in wanted:
            yield frame
        if frame.index >= last:
            break
