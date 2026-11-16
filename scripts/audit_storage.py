"""Read-only disk accounting. Run with the intended deployment interpreter."""
import importlib.metadata
import json
import os
from pathlib import Path
import sys


def size(path):
    path = Path(path)
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink()) if path.exists() else 0


def main():
    root = Path(__file__).resolve().parents[1]
    packages = []
    for dist in importlib.metadata.distributions():
        files = [Path(dist.locate_file(p)) for p in dist.files or []]
        total = sum(p.stat().st_size for p in files if p.is_file())
        packages.append((total, dist.metadata["Name"], dist.version))
    print("Interpreter:", sys.executable)
    print("Largest distributions (MiB, package, version):")
    for total, name, version in sorted(packages, reverse=True)[:20]:
        print(f"{total / 2**20:8.2f} {name} {version}")
    paths = [Path(sys.prefix), root / "db.sqlite3", root / "vectors.sqlite3",
             root / "chroma_db", root / "media", root / "staticfiles", Path.home() / ".cache"]
    custom = os.environ.get("SQLITE_VECTOR_PATH")
    if custom:
        paths.append(Path(custom))
    print("Path sizes (MiB; overlapping paths must not be added together):")
    for path in dict.fromkeys(paths):
        print(f"{size(path) / 2**20:8.2f} {path}")
    print("Distribution total bytes:", sum(row[0] for row in packages))


if __name__ == "__main__":
    main()
