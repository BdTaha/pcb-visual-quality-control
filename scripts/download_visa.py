"""Download the official archive in resumable, bounded parallel ranges."""
import concurrent.futures
import shutil
import subprocess
from pathlib import Path

URL = "https://amazon-visual-anomaly.s3.us-west-2.amazonaws.com/VisA_20220922.tar"
SIZE = 1929840640
CHUNK = 64 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1] / "data/archives"


def fetch(index):
    start = index * CHUNK
    end = min(SIZE, start + CHUNK) - 1
    part = ROOT / "visa_parts" / f"{index:03d}.part"
    if not part.exists() or part.stat().st_size != end - start + 1:
        subprocess.run([
            "curl.exe", "--fail", "--location", "--silent", "--show-error",
            "--retry", "4", "--retry-all-errors", "--max-time", "180", "--speed-limit", "1024",
            "--speed-time", "30", "--range", f"{start}-{end}",
            "--output", str(part), URL,
        ], check=True)
    if part.stat().st_size != end - start + 1:
        raise ValueError(f"Unexpected range size: {part}")
    print(f"Downloaded range {index + 1}/{(SIZE + CHUNK - 1) // CHUNK}", flush=True)
    return part


if __name__ == "__main__":
    (ROOT / "visa_parts").mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        parts = list(pool.map(fetch, range((SIZE + CHUNK - 1) // CHUNK)))
    target = ROOT / "VisA_20220922.tar"
    with target.open("wb") as output:
        for part in parts:
            with part.open("rb") as source:
                shutil.copyfileobj(source, output)
    assert target.stat().st_size == SIZE
    for part in parts:
        part.unlink()
    (ROOT / "visa_parts").rmdir()
    print(f"Archive ready: {target}", flush=True)
