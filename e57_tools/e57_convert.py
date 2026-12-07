"""Export the six-face rig as one spherical image while retaining its scan."""

from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np
from PIL import ImageChops
from pye57 import E57, libe57 as e57
from pye57.utils import copy_node

from .panorama import validated_faces


def _copy_records(source, target):
    capacity = 65536
    arrays = []
    inputs = e57.VectorSourceDestBuffer()
    outputs = e57.VectorSourceDestBuffer()
    for field in e57.StructureNode(source.prototype()):
        dtype = np.float64 if isinstance(field, e57.FloatNode) else np.int64
        array = np.empty(capacity, dtype=dtype)
        arrays.append(array)  # The native buffers borrow the array storage.
        for node, buffers in ((source, inputs), (target, outputs)):
            buffers.append(e57.SourceDestBuffer(
                node.destImageFile(), field.elementName(), array, capacity, True, False
            ))
    with closing(source.reader(inputs)) as reader, closing(target.writer(outputs)) as writer:
        while count := reader.read():
            writer.write(count)


def export_panorama(source_path, panorama, output_dir=None):
    source_path = Path(source_path)
    directory = source_path.parent if output_dir is None else Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    output_path = directory / f"{source_path.stem}_equi.e57"
    width, height = panorama.size
    if width != 2 * height or width % 4:
        raise ValueError("Expected a full 2:1 panorama with a whole-pixel quarter turn.")

    # The notebook centers +Y. E57 centers +X, one quarter turn to the right.
    encoded = BytesIO()
    ImageChops.offset(panorama, -width // 4, 0).save(encoded, format="PNG")
    payload = encoded.getvalue()

    with E57(str(source_path)) as source, TemporaryDirectory(dir=output_path.parent) as tmp:
        faces = validated_faces(source)
        bottom = next(face for face in faces if face["name"].value() == "bottom")

        temporary_path = Path(tmp) / output_path.name
        with closing(e57.ImageFile(str(temporary_path), "w")) as target:
            for index in range(source.image_file.extensionsCount()):
                target.extensionsAdd(source.image_file.extensionsPrefix(index),
                                     source.image_file.extensionsUri(index))
            root = target.root()
            root.set("guid", e57.StringNode(target, str(uuid4())))
            for child in source.root:
                if child.elementName() in {"images2D", "guid"}:
                    continue
                copied, records, blobs = copy_node(child, target)
                root.set(child.elementName(), copied)
                for pair in records:
                    _copy_records(pair["in"], pair["out"])
                for pair in blobs:
                    pair["out"].write(pair["in"].read_buffer(), 0, pair["in"].byteCount())

            images = e57.VectorNode(target, True)
            root.set("images2D", images)
            image = e57.StructureNode(target)
            images.append(image)
            image.set("guid", e57.StringNode(target, str(uuid4())))
            image.set("name", e57.StringNode(target, output_path.stem))
            for field in ("pose", "associatedData3DGuid", "sensorModel"):
                if bottom.isDefined(field):
                    image.set(field, copy_node(bottom[field], target)[0])
            spherical = e57.StructureNode(target)
            image.set("sphericalRepresentation", spherical)
            spherical.set("imageWidth", e57.IntegerNode(target, width))
            spherical.set("imageHeight", e57.IntegerNode(target, height))
            spherical.set("pixelWidth", e57.FloatNode(target, 2 * np.pi / width))
            spherical.set("pixelHeight", e57.FloatNode(target, np.pi / height))
            blob = e57.BlobNode(target, len(payload))
            spherical.set("pngImage", blob)
            blob.write(np.frombuffer(payload, dtype=np.uint8).copy(), 0, len(payload))
        temporary_path.replace(output_path)
    return output_path
