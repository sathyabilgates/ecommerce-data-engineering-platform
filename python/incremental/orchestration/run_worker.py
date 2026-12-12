import sys
import runpy
import getpass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]

ALLOWED_SCRIPTS = {
    "extract_cdc_batch.py",
    "upload_cdc_batch.py"
}


def main():

    if len(sys.argv) != 2:
        raise RuntimeError("Worker script name required")

    script_name = sys.argv[1]

    if script_name not in ALLOWED_SCRIPTS:
        raise RuntimeError("Invalid worker script")

    script_path = BASE_DIR / script_name

    if not script_path.is_file():
        raise FileNotFoundError(script_path)

    password = sys.stdin.readline().rstrip("\r\n")

    if not password:
        raise RuntimeError("MySQL password missing")

    original_getpass = getpass.getpass

    try:
        getpass.getpass = lambda *args, **kwargs: password

        sys.path.insert(0, str(BASE_DIR))
        sys.argv = [str(script_path)]

        runpy.run_path(
            str(script_path),
            run_name="__main__"
        )

    finally:
        getpass.getpass = original_getpass


if __name__ == "__main__":
    main()
