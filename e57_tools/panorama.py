"""Read and project an E57 cube rig in the bottom camera's coordinate frame."""

from io import BytesIO

import numpy as np
from PIL import Image
from pye57 import E57
from scipy.ndimage import map_coordinates
from scipy.spatial.transform import Rotation


FACE_NAMES = {"front", "right", "back", "left", "top", "bottom"}
CENTER_TOLERANCE_M = 1e-6


def validated_faces(source):
    images = list(source.root["images2D"]) if source.root.isDefined("images2D") else []
    names = [image["name"].value() if image.isDefined("name") else "" for image in images]
    if len(names) != 6 or set(names) != FACE_NAMES:
        raise ValueError(f"Expected six named cube faces; found {names}.")
    centers = []
    scan_ids = set()
    for name, image in zip(names, images):
        if not image.isDefined("pinholeRepresentation"):
            raise ValueError(f"{name}: missing pinhole representation.")
        if not image.isDefined("pose/translation") or not image.isDefined("pose/rotation"):
            raise ValueError(f"{name}: missing camera pose.")
        if not image.isDefined("associatedData3DGuid"):
            raise ValueError(f"{name}: missing scan association.")
        scan_ids.add(image["associatedData3DGuid"].value())
        centers.append([image["pose"]["translation"][axis].value() for axis in "xyz"])
    if len(scan_ids) != 1:
        raise ValueError("The six cameras belong to different scans.")
    centers = np.array(centers)
    distances = np.linalg.norm(centers[:, None] - centers, axis=2)
    if not np.all(distances <= CENTER_TOLERANCE_M):
        raise ValueError(f"No common projection center: maximum separation {distances.max():.9g} m.")
    return images


def load_views(path):
    views = []
    camera_parameters = {}
    with E57(str(path)) as source:
        for camera in validated_faces(source):
            name = camera["name"].value()
            model = camera["pinholeRepresentation"]
            pose = camera["pose"]
            quaternion = [pose["rotation"][axis].value() for axis in "xyzw"]
            center = np.array([pose["translation"][axis].value() for axis in "xyz"])
            fields = ("imageWidth", "imageHeight", "pixelWidth", "pixelHeight",
                      "focalLength", "principalPointX", "principalPointY")
            intrinsics = {field: model[field].value() for field in fields}
            camera_parameters[name] = (center, Rotation.from_quat(quaternion), intrinsics)
            blob_name = "pngImage" if model.isDefined("pngImage") else "jpegImage"
            if not model.isDefined(blob_name):
                raise ValueError(f"{name}: missing PNG or JPEG image.")
            with Image.open(BytesIO(model[blob_name].read_buffer())) as image:
                views.append((name, image.convert("RGB")))
    return views, camera_parameters


def project_views(views, camera_parameters):
    panorama_rotation = camera_parameters["bottom"][1].as_matrix()
    mean_face_width = np.mean([image.width for _, image in views])
    height = 2 * round(mean_face_width)
    width = 2 * height

    # Sample at pixel centers. Work in strips to limit memory use.
    longitude = ((np.arange(width) + 0.5) / width - 0.5) * (2 * np.pi)
    latitude = (0.5 - (np.arange(height) + 0.5) / height) * np.pi
    pixels = np.empty((height, width, 3), dtype=np.uint8)
    camera_ids = np.empty((height, width), dtype=np.uint8)
    sources = [np.asarray(image) for _, image in views]
    forward = np.array([camera_parameters[name][1].apply([0, 0, -1]) for name, _ in views])

    for start in range(0, height, 64):
        rows = slice(start, min(start + 64, height))
        lat = latitude[rows, None]
        directions = np.stack(np.broadcast_arrays(
            np.cos(lat) * np.sin(longitude), np.cos(lat) * np.cos(longitude), np.sin(lat)
        ), axis=-1)
        # Express panorama rays in E57 coordinates before projecting into each camera.
        directions = directions @ panorama_rotation.T
        # A 90-degree cube face owns the rays closest to its optical axis.
        owners = np.argmax(directions @ forward.T, axis=-1)
        camera_ids[rows] = owners
        for index, (name, _) in enumerate(views):
            mask = owners == index
            if not mask.any():
                continue
            _, rotation, k = camera_parameters[name]
            x, y, z = rotation.inv().apply(directions[mask]).T
            u = k["principalPointX"] - x / z * k["focalLength"] / k["pixelWidth"]
            v = k["principalPointY"] + y / z * k["focalLength"] / k["pixelHeight"]
            # E57 measures from the pixel edge; array indices refer to pixel centers.
            source_height, source_width = sources[index].shape[:2]
            coordinates = [v * source_height / k["imageHeight"] - 0.5,
                           u * source_width / k["imageWidth"] - 0.5]
            pixels[rows][mask] = np.column_stack([
                map_coordinates(sources[index][:, :, channel], coordinates, order=1, mode="nearest")
                for channel in range(3)
            ])

    return Image.fromarray(pixels), camera_ids
