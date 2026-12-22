"""Pillow is a matplotlib dependency and is not imported by the API."""

import subprocess
import sys


def test_fastapi_app_import_does_not_load_pillow_or_matplotlib() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; import app.main; "
                "assert 'PIL' not in sys.modules; "
                "assert 'matplotlib' not in sys.modules"
            ),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
