import subprocess
import sys
from pathlib import Path

from config.config import load_settings


def main() -> None:
    # Populate POSTGRES_* env vars from DATABASE_URL (if set) before running dbt
    load_settings()
    dbt_dir = Path(__file__).resolve().parent.parent / "dbt"
    dbt_bin = str(Path(sys.executable).parent / "dbt")
    args = sys.argv[1:] or ["run"]
    subprocess.run(
        [dbt_bin, *args, "--profiles-dir", "."],
        cwd=dbt_dir,
        check=True,
    )


if __name__ == "__main__":
    main()
