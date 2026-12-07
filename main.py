"""Convert a single E57 cube rig or a directory of E57 files."""

import argparse
from pathlib import Path
import sys

from tqdm import tqdm

from e57_tools.e57_convert import export_panorama
from e57_tools.panorama import load_views, project_views


def convert_file(path, output_dir):
    views, parameters = load_views(path)
    panorama, _ = project_views(views, parameters)
    return export_panorama(path, panorama, output_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-i", "--input", required=True, type=Path, help="Input E57 file or directory")
    parser.add_argument("-o", "--output", type=Path, help="Output directory (default: beside the input)")
    args = parser.parse_args()
    if args.input.is_dir():
        paths = sorted(path for path in args.input.iterdir()
                       if path.is_file() and path.suffix.lower() == ".e57"
                       and not path.stem.lower().endswith("_equi"))
    elif args.input.is_file() and args.input.suffix.lower() == ".e57":
        paths = [args.input]
    else:
        parser.error("Input must be an existing E57 file or directory.")
    if not paths:
        print("No input E57 scans found.", file=sys.stderr)
        return 1
    if args.output and args.output.exists() and not args.output.is_dir():
        parser.error("Output must be a directory.")

    skipped = 0
    with tqdm(total=len(paths), unit="scan", dynamic_ncols=True, colour="cyan") as progress:
        for path in paths:
            progress.set_description_str(path.name)
            try:
                output = convert_file(path, args.output)
            except Exception as error:
                # A malformed E57 or image must not interrupt the remaining scans.
                skipped += 1
                tqdm.write(f"Warning: skipping {path.name}: {error}", file=sys.stderr)
            else:
                tqdm.write(f"Written: {output}", file=sys.stderr)
            progress.update()
    print(f"Processed {len(paths)} scans: {len(paths) - skipped} converted, {skipped} skipped.")
    return int(skipped > 0)


if __name__ == "__main__":
    sys.exit(main())
