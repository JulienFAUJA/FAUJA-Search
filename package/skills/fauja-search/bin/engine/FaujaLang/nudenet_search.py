# SPDX-License-Identifier: MPL-2.0
"""Local NudeNet search. Catalogue and preview never import the inference stack."""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import math
from pathlib import Path
import re
import tempfile

from .command_words import boolean_value
from .nudenet_classes import CLASSES, ClassFilter, class_filter, class_suggestions


def class_options(prefix, _context, language="FR"):
    from .nudenet_classes import localized_class
    head, separator, last = prefix.rpartition(",")
    if not separator:
        fragment, options, _ = class_suggestions(prefix, language)
        before = prefix[:len(prefix) - len(fragment)]
        return tuple(before + option for option in options)
    used = {localized_class(value.strip(), "EN") for value in head.split(",")}
    before = head + separator + last[:len(last) - len(last.lstrip())]
    fragment = last.lstrip().upper()
    names = [localized_class(key, language) for key in CLASSES if key not in used]
    if (fragment and language in {"FR", "EN"}
            and not any(name.startswith(fragment) for name in names)):
        # Preserve a deliberately typed raw class ID in older commands.
        other = "EN" if language == "FR" else "FR"
        names = [localized_class(key, other) for key in CLASSES if key not in used]
    return tuple(before + name for name in names if name.startswith(fragment))


def interval_options(_prefix, context):
    from .choice_locales import interval_word
    return ("2", interval_word(context.get("language", "FR")), "1", "5", "10")


def interval_seconds(value) -> float | None:
    """None means the original frame rate, including variable frame rates."""
    invalid = ".INTERVALLE attend NORMAL ou un nombre positif de secondes, par exemple 2 ou 0.5"
    if isinstance(value, str):
        value = value.strip().upper()
        from .choice_locales import normal_interval
        if normal_interval(value):
            return None
        if not re.fullmatch(r"\+?(?:\d+(?:\.\d*)?|\.\d+)(?:E[+-]?\d+)?S?", value, re.ASCII):
            raise ValueError(invalid)
        value = value.removesuffix("S")
    elif type(value) not in (int, float):
        raise ValueError(invalid)
    try:
        seconds = float(value)
    except (ValueError, OverflowError) as error:
        raise ValueError(invalid) from error
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(invalid)
    return seconds


@dataclass(frozen=True)
class Options:
    folder: str
    classes: ClassFilter | None
    blur: bool
    video: bool = False
    interval: float | None = 2.0

    def accepts(self, labels: frozenset[str]) -> bool:
        return bool(labels) if self.classes is None else self.classes.matches(labels)

    @cached_property
    def blur_labels(self):
        return frozenset(self.classes.included()) if self.classes else frozenset()

    def selected_regions(self, regions):
        # A purely negative query keeps the default mask on all remaining detections.
        if not self.blur_labels:
            return regions
        return tuple(region for region in regions if region.label in self.blur_labels)


def options(attributes, catalog, verb, *, allow_references=False):
    nodes = {catalog.resolve_attribute(verb, (), attr.name).canonical: attr for attr in attributes}
    block = nodes["NUDENET"]
    if block.value is not None or "CODE" in nodes:
        raise ValueError(".NUDENET attend un bloc, incompatible avec .CODE")
    presets = dict(verb.presets)
    folder = nodes["DESTINATION"].value if "DESTINATION" in nodes else presets.get(("DESTINATION",))
    # Older Modux suggestions led users to FILE.FILEPATH for the search folder.
    # An explicit DESTINATION always keeps FILEPATH as the exact file filter.
    if "DESTINATION" not in nodes and folder is None and "FILE" in nodes:
        folder = next((child.value for child in nodes["FILE"].children
                       if catalog.resolve_attribute(verb, ("FILE",), child.name).canonical == "FILEPATH"), None)
    video = (verb.based_on or verb.canonical) == "VIDEO"
    if not isinstance(folder, str) or not folder.strip():
        example = "D:/Videos" if video else "D:/Photos"
        raise ValueError(f'Indiquez le dossier dans DESTINATION, par exemple DESTINATION="{example}"')
    fields = {path[1]: value for path, value in verb.presets if len(path) == 2 and path[0] == "NUDENET"}
    for attr in block.children:
        if allow_references and not attr.quoted and isinstance(attr.value, str) and attr.value.startswith("%"):
            continue
        key = catalog.resolve_attribute(verb, ("NUDENET",), attr.name).canonical
        fields[key] = attr.value
    classes = class_filter(fields["CLASS"]) if "CLASS" in fields else None
    flag = fields.get("BLUR_MATCHES", False)
    if isinstance(flag, str):
        flag = boolean_value(flag.strip())
    if not isinstance(flag, bool):
        raise ValueError(".BROUILLER attend VRAI ou FAUX (OUI ou NON)")
    if video and flag:
        raise ValueError(".BROUILLER est réservé aux images.")
    return Options(folder, classes, flag, video, interval_seconds(fields.get("INTERVAL", 2)))


@dataclass(frozen=True, slots=True)
class Region:
    label: str
    bounds: tuple[int, int, int, int]


def _regions(hits, image_width, image_height):
    for hit in hits:
        x, y, width, height = hit["box"]
        left, top = max(x, 0), max(y, 0)
        right, bottom = min(x + width, image_width), min(y + height, image_height)
        if right > left and bottom > top:
            yield Region(hit["class"], (left, top, right, bottom))


def blur_regions(image, regions):
    """Apply the same full-resolution mask to output copies and gallery previews."""
    from PIL import ImageFilter

    for region in regions:
        left, top, right, bottom = region.bounds
        radius = max(2, min(right - left, bottom - top) / 5)
        image.paste(image.crop(region.bounds).filter(ImageFilter.GaussianBlur(radius)), region.bounds)


class NudeSearch:
    """Own a single ONNX session for the complete traversal, independent of pages."""

    @staticmethod
    def cache_directory():
        return Path(tempfile.gettempdir()) / "fauja-nudenet"

    def __init__(self, request: Options):
        self.request = request
        # None means unreadable or skipped. An empty tuple is a successful negative result.
        self.regions: tuple[Region, ...] | None = None
        self.labels: frozenset[str] = frozenset()
        self.on_frame = None
        self.output: Path | None = None
        self.cache = self.cache_directory()
        try:
            from nudenet import NudeDetector

            self.detector = NudeDetector()
        except ImportError as error:
            raise ValueError("NudeNet indisponible. Installer nudenet==3.4.2 dans le Python de FAUJA") from error
        except Exception as error:
            raise ValueError(f"Chargement de NudeNet impossible : {error}") from error

    def _detect(self, frame, path, check_cancelled):
        if check_cancelled:
            check_cancelled()
        try:
            hits = self.detector.detect(frame)
        except Exception as error:
            raise ValueError(f"Échec de NudeNet sur {path.name} : {error}") from error
        if check_cancelled:
            check_cancelled()
        return _regions(hits, frame.shape[1], frame.shape[0])

    def _match_video(self, path, check_cancelled):
        from contextlib import closing
        from .video_frames import UnreadableVideo, samples

        labels = set()
        try:
            # A class seen near the end can invalidate SANS or XOR. Never stop at the first hit.
            with closing(samples(path, self.request.interval, check_cancelled, self.on_frame)) as frames:
                for frame in frames:
                    labels.update(region.label for region in self._detect(frame, path, check_cancelled))
        except UnreadableVideo:
            return None
        self.regions = ()
        self.labels = frozenset(labels)
        return path if self.request.accepts(self.labels) else None

    def match(self, path: Path, check_cancelled):
        self.regions = None
        self.labels = frozenset()
        if path.is_relative_to(self.cache):
            return None
        if self.request.video:
            return self._match_video(path, check_cancelled)
        import numpy as np
        from PIL import Image, ImageOps

        try:
            with Image.open(path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            return None
        # A local viewer may change classes later. Keep only the geometry, never the pixels.
        self.regions = tuple(self._detect(np.asarray(image)[:, :, ::-1], path, check_cancelled))
        self.labels = frozenset(region.label for region in self.regions)
        if not self.request.accepts(self.labels):
            return None
        if not self.request.blur:
            return path
        blur_regions(image, self.request.selected_regions(self.regions))
        return self._save_copy(path, image)

    def _save_copy(self, path, image):
        # The worker may exit before the console reads the next page.
        # Strip original EXIF thumbnails and never overwrite a namesake.
        image.info.clear()
        try:
            if self.output is None:
                self.cache.mkdir(exist_ok=True)
                self.output = Path(tempfile.mkdtemp(dir=self.cache))
            target = self.output / (path.stem + ".png")
            try:
                stream = target.open("xb")
            except FileExistsError:
                stream = tempfile.NamedTemporaryFile(dir=self.output, prefix=path.stem[:64] + "-",
                                                     suffix=".png", delete=False)
                target = Path(stream.name)
            try:
                with stream:
                    image.save(stream, format="PNG")
            except OSError:
                target.unlink(missing_ok=True)
                raise
            return target
        except OSError as error:
            raise ValueError(f"Copie brouillée impossible pour {path.name} : {error}") from error
