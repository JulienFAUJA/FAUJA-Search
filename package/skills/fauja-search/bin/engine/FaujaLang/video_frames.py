# SPDX-License-Identifier: MPL-2.0
"""Local video decoding for FAUJA. OpenCV is optional until a frame is needed."""
from __future__ import annotations

from contextlib import contextmanager
import math


class UnreadableVideo(ValueError):
    """No usable sample, as distinct from a frame with no detections."""


@contextmanager
def _reader(path):
    try:
        import cv2
    except ImportError as error:
        raise ValueError("Lecture vidéo indisponible. Installer OpenCV dans le Python de FAUJA.") from error

    capture = cv2.VideoCapture()
    try:
        if not capture.open(str(path), cv2.CAP_FFMPEG):
            raise UnreadableVideo(path.name)
        yield cv2, capture
    except cv2.error as error:
        raise UnreadableVideo(path.name) from error
    finally:
        capture.release()


def poster(path):
    """Read the poster and its stream properties in one pass. SVLC owns playback."""
    with _reader(path) as (cv2, capture):
        ok, frame = capture.read()
        if not ok or frame is None:
            raise UnreadableVideo(path.name)
        height, width = frame.shape[:2]
        properties = dict(width=width, height=height)
        fps = capture.get(cv2.CAP_PROP_FPS)
        if math.isfinite(fps) and fps > 0:
            properties["fps"] = fps
            duration = capture.get(cv2.CAP_PROP_FRAME_COUNT) / fps
            if math.isfinite(duration) and duration > 0:
                properties["duration"] = duration
        code = capture.get(cv2.CAP_PROP_FOURCC)
        if 0 < code <= 0xFFFFFFFF:
            codec = int(code).to_bytes(4, "little")
            if all(32 <= c < 127 for c in codec) and codec.strip():
                properties["codec"] = codec.decode("ascii").strip().upper()
        return frame, properties


def samples(path, interval, check_cancelled, report=None):
    """Decode sequentially. Only materialize the first frame at/after each time mark.

    Presentation timestamps handle variable frame rate. Some containers provide
    no timestamps at all, so fall back to the nominal frame rate in that case.
    """
    with _reader(path) as (cv2, capture):
        fps = capture.get(cv2.CAP_PROP_FPS)
        timed = math.isfinite(fps) and fps > 0
        count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        total = int(count) if math.isfinite(count) and count > 0 else None
        index = 0
        origin = None
        due = 0.0
        while True:
            if check_cancelled:
                check_cancelled()
            if not capture.grab():
                break
            if interval is not None:
                timestamp = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
                if origin is None:
                    origin = timestamp if math.isfinite(timestamp) else 0
                elapsed = timestamp - origin
                if not math.isfinite(elapsed) or (index and elapsed <= 0):
                    if not timed:
                        raise UnreadableVideo(path.name)
                    elapsed = index / fps
                if elapsed + 1e-6 < due:
                    index += 1
                    continue
                # Avoid drift or duplicate inferences after a gap in a variable-rate file.
                mark = elapsed + 1e-6
                due = mark - math.fmod(mark, interval) + interval
            ok, frame = capture.retrieve()
            if not ok or frame is None:
                raise UnreadableVideo(path.name)
            index += 1
            if report:
                report(index, total)
            yield frame
        if not index:
            raise UnreadableVideo(path.name)
