
import json
import os
from pathlib import Path


def load_checkpoint(path):
    """Load checkpoint data, returning an empty dictionary if absent."""
    checkpoint_path = Path(path)

    if not checkpoint_path.exists():
        return {}

    with checkpoint_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError(f"Invalid checkpoint format: {checkpoint_path}")

    return data


def save_checkpoint(path, data):
    """Atomically save checkpoint data using a temporary file."""
    checkpoint_path = Path(path)
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

    temp_path = checkpoint_path.with_name(checkpoint_path.name + ".tmp")

    try:
        with temp_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_path, checkpoint_path)

    finally:
        if temp_path.exists():
            temp_path.unlink()


def _checkpoint_key(station_id, source, start_date, end_date):
    return f"{station_id}:{source}:{start_date}:{end_date}"


def is_completed(checkpoint, key):
    """Check whether a backfill task has completed."""
    return key in checkpoint and checkpoint[key].get("status") == "completed"


def mark_completed(checkpoint, key, metadata):
    """Mark a backfill task as completed with metadata."""
    checkpoint[key] = {
        "status": "completed",
        **metadata,
    }

