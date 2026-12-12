import argparse
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "incremental" / "config"


def build_environment(config_dir):
    environment = os.environ.copy()
    loaded = {}

    for filename in (".env", ".env.automation"):
        path = config_dir / filename

        if not path.is_file():
            continue

        values = dotenv_values(
            path,
            interpolate=False
        )

        for key, value in values.items():
            if value is not None:
                loaded[key] = value

    # Existing environment variables take precedence.
    for key, value in loaded.items():
        environment.setdefault(key, value)

    return environment


def main():
    parser = argparse.ArgumentParser(
        description="E-Commerce Project Launcher"
    )

    parser.add_argument(
        "--check",
        action="store_true"
    )

    parser.add_argument(
        "--execute",
        action="store_true"
    )

    parser.add_argument(
        "script",
        nargs="?"
    )

    parser.add_argument(
        "script_args",
        nargs=argparse.REMAINDER
    )

    args = parser.parse_args()

    environment = build_environment(CONFIG_DIR)

    if args.check:
        print("===== CONFIGURATION CHECK =====")

        for filename in (
            ".env",
            ".env.automation"
        ):
            path = CONFIG_DIR / filename

            status = (
                "AVAILABLE"
                if path.is_file()
                else "NOT CONFIGURED"
            )

            print(f"{filename}: {status}")

        print("Configuration values displayed: NO")
        print("Pipeline executed: NO")
        return 0

    if not args.script or not args.execute:
        parser.error(
            "Execution requires --execute and a script path"
        )

    target = (ROOT / args.script).resolve()

    if not target.is_relative_to(ROOT):
        parser.error("Script must be inside the project")

    if not target.is_file():
        parser.error("Script not found")

    if target.suffix == ".py":
        command = [sys.executable, str(target)]

    elif target.suffix == ".sh":
        command = ["bash", str(target)]

    else:
        parser.error("Unsupported script type")

    if not (CONFIG_DIR / ".env").is_file():
        parser.error("Project .env is not configured")

    return subprocess.run(
        command + args.script_args,
        cwd=target.parent,
        env=environment
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
