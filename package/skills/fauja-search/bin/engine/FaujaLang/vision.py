# SPDX-License-Identifier: MPL-2.0
"""FAUJA image operations. No widget, broker, Modux session or adjacent checkout."""
from hashlib import sha256
from pathlib import Path
import os
import tempfile

from .core import ExecutionCancelled
from .media_steps import script_plan

MODEL = "pose_landmarker_full.task"
MODEL_SHA256 = "5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1"
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/" + MODEL


def profile():
    return Path(os.environ.get("FAUJA_COMMUNITY_HOME") or
                Path(os.environ.get("LOCALAPPDATA", Path.home())) / "FAUJA Community")


def installed(home, module):
    folder = Path(home) / "packages" / module
    if module == "MEDIAPIPE_POSE":
        path = folder / MODEL
        try:
            return (folder / "mediapipe/__init__.py").is_file() and path.stat().st_size == 9398198 and (
                sha256(path.read_bytes()).hexdigest() == MODEL_SHA256)
        except OSError:
            return False
    return (folder / "nudenet/320n.onnx").is_file() and (folder / "onnxruntime/__init__.py").is_file()


def picture(path):
    from PIL import Image, ImageOps
    try:
        with Image.open(path) as src:
            return ImageOps.exif_transpose(src).convert('RGB')
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError(f"Image inaccessible ou illisible · {path.name}") from error


def cutout(image, index, model):
    import mediapipe as mp
    import numpy as np
    from PIL import Image
    if not 1 <= index <= 8:
        raise ValueError("INDEX de personne attendu de 1 à 8.")
    small = image.copy()
    small.thumbnail((1536, 1536))
    vision = mp.tasks.vision
    options = vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=Path(model).read_bytes()),
        num_poses=8, output_segmentation_masks=True)
    with vision.PoseLandmarker.create_from_options(options) as detector:
        result = detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.asarray(small)))
        poses = sorted(zip(result.pose_landmarks, result.segmentation_masks or ()),
                       key=lambda pair: pair[0][23].x + pair[0][24].x)
        if index > len(poses):
            raise ValueError(f"{len(poses)} personne(s) détectée(s) · INDEX={index} indisponible.")
        mask = poses[index-1][1].numpy_view().squeeze()
        alpha = Image.fromarray((np.clip((mask-.25)*2, 0, 1)*255).astype('uint8'))
    foreground = image.convert('RGBA')
    foreground.putalpha(alpha.resize(image.size, Image.Resampling.BILINEAR))
    return foreground


def compose(foreground, path):
    from PIL import ImageOps
    canvas = ImageOps.fit(picture(path), foreground.size)
    canvas.paste(foreground, mask=foreground.getchannel('A'))
    return canvas


def extract_person(home, fields, base, stop=None):
    stages = script_plan("EXTRAIRE", fields)
    if stages[0].action != "person" or stages[0].value.upper() == "CENTRE":
        raise ValueError("Choisissez une photo locale comme SOURCE.")
    if stop and stop.is_set():
        raise ExecutionCancelled()
    model = Path(home) / "packages" / "MEDIAPIPE_POSE" / MODEL
    image = picture(base / Path(stages[0].value).expanduser())
    result = cutout(image, stages[0].index, model)
    if len(stages) > 1:
        background = Path(stages[1].value).expanduser()
        folder = base / Path(stages[0].folder).expanduser()
        if not background.is_absolute() and (folder / background).is_file():
            background = folder / background
        result = compose(result, base / background)
    if stop and stop.is_set():
        raise ExecutionCancelled()
    with tempfile.TemporaryDirectory(prefix="fauja-pose-") as work:
        candidate = Path(work) / "personne.png"
        result.save(candidate)
        target = Path(tempfile.mkdtemp(prefix="fauja-resultat-")) / "personne.png"
        candidate.replace(target)
        return str(target)
