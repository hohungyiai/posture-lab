"""Read container and stream metadata without changing the original (check 4.3).

Every value that cannot be read is the string "unknown", never 0, None or a
default. A file is only accepted if at least one video frame decodes.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import av

UNKNOWN = "unknown"

# Container tags that some cameras and phones write. Read as-is; never guessed.
_CREATION_TAGS = ("creation_time", "com.apple.quicktime.creationdate", "date")
_MAKE_TAGS = ("com.apple.quicktime.make", "make", "manufacturer")
_MODEL_TAGS = ("com.apple.quicktime.model", "model")
_LENS_TAGS = ("com.apple.quicktime.camera.lens_model", "lens", "lens_model")


class UnreadableVideo(Exception):
    """The file could not be read as video. ``message`` is plain language for the coach."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class VideoMetadata:
    container: str
    codec: str
    width_px: int | str
    height_px: int | str
    nominal_frame_rate: float | str
    duration_seconds: float | str
    frame_count_reported: int | str
    time_base: str
    timestamp_source: str
    creation_time: str
    device_make: str
    device_model: str
    lens: str

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _tag(tags: dict[str, str], keys: tuple[str, ...]) -> str:
    lowered = {k.lower(): v for k, v in tags.items()}
    for key in keys:
        value = lowered.get(key)
        if value and str(value).strip():
            return str(value).strip()
    return UNKNOWN


def _positive_int(value: Any) -> int | str:
    return int(value) if isinstance(value, int) and value > 0 else UNKNOWN


def _positive_float(value: Any) -> float | str:
    try:
        f = float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return UNKNOWN
    return round(f, 6) if f > 0 else UNKNOWN


def probe(path: Path) -> VideoMetadata:
    try:
        container = av.open(str(path), mode="r")
    except (av.FFmpegError, OSError) as exc:
        raise UnreadableVideo(
            "unreadable_file", "The file could not be read as video. Check the file and try again."
        ) from exc

    with container:
        video_streams = list(container.streams.video)
        if not video_streams:
            raise UnreadableVideo("no_video_stream", "The file has no video in it.")
        stream = video_streams[0]
        codec_name = stream.codec_context.name if stream.codec_context else None
        if not codec_name:
            raise UnreadableVideo(
                "unsupported_codec", "The video format is not supported. Try exporting it as MP4 (H.264)."
            )

        first_pts: int | None = None
        try:
            for frame in container.decode(stream):
                first_pts = frame.pts
                break
            else:
                raise UnreadableVideo("no_frames", "No video frame in the file could be decoded.")
        except av.FFmpegError as exc:
            raise UnreadableVideo(
                "unsupported_codec",
                "The video could not be decoded. Try exporting it as MP4 (H.264) and upload again.",
            ) from exc

        tags = {**dict(container.metadata or {}), **dict(stream.metadata or {})}
        duration: float | str = UNKNOWN
        if stream.duration is not None and stream.time_base is not None:
            duration = _positive_float(stream.duration * stream.time_base)
        elif container.duration is not None:
            duration = _positive_float(Fraction(container.duration, av.time_base))

        rate = stream.average_rate or stream.base_rate
        return VideoMetadata(
            container=container.format.name or UNKNOWN,
            codec=codec_name,
            width_px=_positive_int(stream.codec_context.width),
            height_px=_positive_int(stream.codec_context.height),
            nominal_frame_rate=_positive_float(rate) if rate is not None else UNKNOWN,
            duration_seconds=duration,
            frame_count_reported=_positive_int(stream.frames),
            time_base=(
                f"{stream.time_base.numerator}/{stream.time_base.denominator}"
                if stream.time_base
                else UNKNOWN
            ),
            timestamp_source="container_pts" if first_pts is not None else UNKNOWN,
            creation_time=_tag(tags, _CREATION_TAGS),
            device_make=_tag(tags, _MAKE_TAGS),
            device_model=_tag(tags, _MODEL_TAGS),
            lens=_tag(tags, _LENS_TAGS),
        )
