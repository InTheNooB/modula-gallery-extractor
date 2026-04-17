from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def zip_folder(*, folder_path: Path, zip_path: Path) -> Path:
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as zf:
        for file_path in folder_path.rglob("*"):
            if not file_path.is_file():
                continue
            arcname = file_path.relative_to(folder_path)
            zf.write(file_path, arcname.as_posix())

    return zip_path

