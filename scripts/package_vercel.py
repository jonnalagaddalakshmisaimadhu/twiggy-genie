"""Build a Vercel Drop archive from public Vite files and the production routes."""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def package(frontend: Path, output: Path):
    dist = frontend / "dist"
    config = json.loads((frontend / "vercel.json").read_text(encoding="utf8"))
    static = {key: config[key] for key in ("headers", "rewrites")}
    origin = config["rewrites"][0]["destination"].removesuffix("/mcp")
    if origin not in (dist / "index.html").read_text(encoding="utf8"):
        raise ValueError("Build with VITE_API_ORIGIN pointing at the configured backend.")
    files = {}
    for path in dist.rglob("*"):
        if path.is_dir():
            continue
        rel = path.relative_to(dist)
        if (
            not path.resolve().is_relative_to(dist.resolve())
            or path.is_symlink()
            or any(part.startswith(".") for part in rel.parts)
            or (
                rel.as_posix() != "index.html"
                and path.suffix not in {".js", ".css", ".woff", ".woff2", ".webp"}
            )
        ):
            raise ValueError(f"Unexpected file in dist: {rel}")
        files[rel.as_posix()] = path
    if not any(name.endswith(".js") for name in files):
        raise ValueError("Missing JavaScript bundle")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        for name, path in files.items():
            archive.write(path, name)
        archive.writestr("vercel.json", json.dumps(static))


if __name__ == "__main__":
    from datetime import UTC, datetime

    target = ROOT / "tmp" / f"twiggy-genie-{datetime.now(UTC):%Y%m%d-%H%M%S}.zip"
    package(ROOT / "frontend", target)
    print(target)
