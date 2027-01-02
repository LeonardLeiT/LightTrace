"""Start the local LightTrace application."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess

import uvicorn

from public.config.paths import WEB_ROOT

DEFAULT_PORT = 2575


def frontend_ready(
    web_root: Path,
) -> bool:
    """Check that the built page and its referenced bundles are available.

    Args:
        web_root (Path): Frontend source directory.

    Returns:
        bool: Whether FastAPI can serve the built frontend.
    """
    dist = web_root / "dist"
    index = dist / "index.html"
    if not index.is_file():
        return False
    bundles = re.findall(r'["\'](/bundles/[^"\']+)["\']', index.read_text(encoding="utf-8"))
    return bool(bundles) and all((dist / path.lstrip("/")).is_file() for path in bundles)


def ensure_frontend(
    web_root: Path,
) -> None:
    """Install missing frontend dependencies and build when needed.

    Args:
        web_root (Path): Frontend source directory.

    Returns:
        None: The frontend is ready to serve.
    """
    if frontend_ready(web_root):
        return
    pnpm = shutil.which("pnpm")
    if not pnpm or not shutil.which("node"):
        raise SystemExit("Building LightTrace requires Node.js and pnpm on PATH.")
    modules = web_root / "node_modules"
    try:
        if not (modules / "vite" / "package.json").is_file() or not (modules / "vue-tsc" / "package.json").is_file():
            print("Installing frontend dependencies...", flush=True)
            subprocess.run([pnpm, "install", "--frozen-lockfile"], cwd=web_root, check=True)
        print("Building LightTrace frontend...", flush=True)
        subprocess.run([pnpm, "run", "build"], cwd=web_root, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Frontend build failed in {web_root}: {error}") from error
    if not frontend_ready(web_root):
        raise SystemExit("Frontend build did not produce a complete dist directory.")


def main(
    *,
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
) -> None:
    """Start the frontend and API server.

    Args:
        host (str): Local interface to bind.
        port (int): HTTP listening port.

    Returns:
        None: Runs until the server stops.
    """
    ensure_frontend(WEB_ROOT)
    uvicorn.run("public.api.app:app", host=host, port=port)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LightTrace local workspace")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    arguments = parser.parse_args()
    main(port=arguments.port)
