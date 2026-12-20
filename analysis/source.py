"""Verify immutable xRouteBench inputs without reading holdout outcomes."""

from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, time
from urllib.request import urlopen
import pyarrow.parquet as pq

REV = "ea4b6e1b29d9a734f55f0a637baf326bad6aa681"
ROOT = "https://huggingface.co/"
API = ROOT + "api/datasets/ulab-ai/xRouteBench/revision/" + REV
BASE = ROOT + "datasets/ulab-ai/xRouteBench/resolve/" + REV + "/"
CACHE = Path(".cache")
SOURCES = {
    "train": (
        "llmrouter_generic/train.parquet",
        80802,
        "6ae53d6b619396271e345a242bd32c253fc9796a45a75d3c122ad74843f8a7ef",
    ),
    "test": (
        "llmrouter_generic/test.parquet",
        67122,
        "cc7f33f03298c734c1f4b3c380d8d9b84dc8723eb0d08f850de033d2645778f4",
    ),
    "prices": (
        "llm_candidates/train.parquet",
        18,
        "ba72146533ae68641e382759c90ff5bc53eb903956d4e748b7f3c0111907541f",
    ),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(url, path, check):
    if path.exists() and check(path):
        return
    part = path.with_suffix(".part")
    for i in range(3):
        try:
            with urlopen(url, timeout=90) as response:
                part.write_bytes(response.read())
            if not check(part):
                raise ValueError("Input integrity failure")
            part.replace(path)
            return
        except Exception:
            if i == 2:
                raise
            time.sleep(2**i)


def preflight():
    CACHE.mkdir(exist_ok=True)
    fetch(
        API, CACHE / "revision.json", lambda p: json.loads(p.read_text())["sha"] == REV
    )
    paths = {}
    files = {}
    for key, (name, n, sha) in SOURCES.items():
        path = CACHE / name.replace("/", "_")
        fetch(BASE + name, path, lambda p: digest(p) == sha)
        footer = pq.ParquetFile(path)
        if footer.metadata.num_rows != n:
            raise ValueError(key)
        paths[key] = path
        files[key] = dict(
            url=BASE + name,
            sha256=sha,
            rows=n,
            bytes=path.stat().st_size,
            retrieval_utc=datetime.fromtimestamp(
                path.stat().st_mtime, timezone.utc
            ).isoformat(),
            schema={f.name: str(f.type) for f in footer.schema_arrow},
        )
    manifest = Path("results/source.json")
    record = dict(revision=REV, api=API, files=files)
    (CACHE / "receipt.json").write_text(json.dumps(record, indent=2))
    if not manifest.exists():
        manifest.write_text(json.dumps(record, indent=2) + "\n")
    else:
        saved = json.loads(manifest.read_text())
        for k in files:
            files[k]["retrieval_utc"] = saved["files"][k]["retrieval_utc"]
        if saved != record:
            raise ValueError("Source changed")
    return paths


if __name__ == "__main__":
    preflight()
