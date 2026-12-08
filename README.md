# e57_image_conversion

Tthis converter replaces the six embedded 90° camera views of a cubemap with a
360° × 180° equirectangular panorama within an E57 file. The output E57 file contains the original
point cloud and stores the panorama as a `sphericalRepresentation`.

## Example

Six input camera views.

![Six cubemap camera views](img/cube_panorama.png)

The equirectangular panorama, with colored camera boundaries.

![Equirectangular panorama](img/equi_panorama.png)

Camera rig and panorama sphere in 3D.

![Camera rig and panorama sphere](img/comparison.png)

## Create the Conda environment

Run these commands from the project directory.

```sh
conda env create -f environment.yml
conda activate e57_image_conversion
```

## Update the Conda environment

After changing `environment.yml`, run this command from the project directory.

```sh
conda env update -n e57_image_conversion -f environment.yml --prune
```

`--prune` removes Conda packages that the environment specification no longer requires.

## Remove the Conda environment

If `e57_image_conversion` is active, run `conda deactivate` first. Then remove the environment.

```sh
conda env remove -n e57_image_conversion
```

## Convert E57 files

With the `e57_image_conversion` environment active, pass a single file or a directory.

```sh
python main.py -i "data/sample.e57"
python main.py -i data
python main.py -i data -o output
```

By default, the converter writes the output beside the input file. For example,
`sample.e57` becomes `sample_equi.e57`. In directory mode, the converter
processes E57 files directly in the specified directory and skips existing
`*_equi.e57` files. A successful rerun replaces the output file of the same name.

`-i` (`--input`) is required. Use `-o` (`--output`) to select an output directory
for either input mode. The converter creates the directory if needed.
Run `python main.py --help` to see all options.

Each scan must contain six pinhole views (`front`, `right`, `back`, `left`,
`top`, and `bottom`) associated with the same scan. Each pair of camera centers
must be within 1 µm of each other. If a file fails, the converter prints a
warning and continues with the next file. The progress bar counts all processed
files. The final summary reports how many scans were converted and how many
were skipped. Exit code 0 indicates a fully successful run. Exit code 1 means
that files were skipped or the input directory contained no eligible scans.

## Panorama resolution and pose

The panorama resolution depends on the mean width of the embedded images.
Six cube faces of 2048 × 2048 pixels each produce an 8192 × 4096 panorama.
The exporter embeds the panorama as a PNG without the colored outlines. It
preserves the bottom camera's pose and its associated scan GUID. To match the
E57 spherical projection, the exporter shifts the image horizontally by a
quarter turn so that its center faces the local +X axis.

## View a scan in the notebook

With the environment active, launch JupyterLab from the project directory.

```sh
jupyter lab sample.ipynb
```

In [sample.ipynb](sample.ipynb), set `file_path` to the input file and select
**Run All Cells**. The notebook shows the six images, their 4×4 pose matrices,
the textured camera frustums, and the panorama both as a flat image and on a
rotatable sphere. Change `camera_palette` near the top of the notebook to set
the outline colors. The final cell writes the output E57 file beside the input.
