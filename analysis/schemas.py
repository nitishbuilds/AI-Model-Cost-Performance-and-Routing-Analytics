"""Resolve Microsoft's versioned report schemas, caching references for replay."""

import json, re
from urllib.parse import urljoin
from urllib.request import urlopen
from pathlib import Path
from jsonschema import Draft7Validator
from referencing import Registry, Resource


def check():
    cache = Path(".cache/schema")
    cache.mkdir(exist_ok=True, parents=True)
    registry = Registry()
    seen = {}

    def collect(url):
        nonlocal registry
        if url in seen:
            return
        if not url.startswith("https://developer.microsoft.com/json-schemas/fabric/"):
            raise ValueError(url)
        path = cache / url.split("fabric/")[1].replace("/", "_")
        if not path.exists():
            with urlopen(url, timeout=45) as f:
                path.write_bytes(f.read())
        data = json.loads(path.read_bytes())
        seen[url] = data
        registry = registry.with_resource(url, Resource.from_contents(data))
        for link in re.findall(r'"\$ref":\s*"([^"#]+)', json.dumps(data)):
            collect(urljoin(url, link))

    for file in Path("powerbi").rglob("*"):
        if (
            file.suffix not in [".json", ".pbir", ".pbip", ".pbism"]
            or "StaticResources" in file.parts
        ):
            continue
        obj = json.loads(file.read_bytes())
        url = obj["$schema"]
        collect(url)
        Draft7Validator(seen[url], registry=registry).validate(obj)


if __name__ == "__main__":
    check()
