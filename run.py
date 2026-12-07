import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(ROOT, "apps", "web")
OUT_DIR = os.path.join(WEB_DIR, "out")
DB_PATH = os.path.join(ROOT, "data", "processed", "us_property.db")


def _latest_mtime(path: str) -> float:
    latest = 0.0
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames if d not in ("node_modules", ".next", "out")]
        for f in filenames:
            fp = os.path.join(dirpath, f)
            latest = max(latest, os.path.getmtime(fp))
    return latest


def build_frontend_if_needed(force: bool = False):
    index_html = os.path.join(OUT_DIR, "index.html")
    needs_build = force or not os.path.isfile(index_html)
    if not needs_build:
        src_mtime = _latest_mtime(os.path.join(WEB_DIR, "src"))
        out_mtime = os.path.getmtime(index_html)
        if src_mtime > out_mtime:
            needs_build = True

    if needs_build:
        print("Building Next.js static frontend...")
        npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
        if not os.path.isdir(os.path.join(WEB_DIR, "node_modules")):
            subprocess.run([npm_cmd, "install"], cwd=WEB_DIR, check=True)
        subprocess.run([npm_cmd, "run", "build"], cwd=WEB_DIR, check=True)
        print("Frontend build complete.")


def bootstrap_if_needed():
    if not os.path.isfile(DB_PATH):
        print("Database not found. Running bootstrap (geography, HPI, ACS, Tier 1 seed, ML training)...")
        subprocess.run([sys.executable, os.path.join(ROOT, "pipelines", "bootstrap.py")], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description="US Property Intelligence — Single-Server Runner")
    parser.add_argument("--dev", action="store_true", help="Run uvicorn with hot reload")
    parser.add_argument("--rebuild", action="store_true", help="Force rebuild of frontend static export")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind (default: 8000)")
    args = parser.parse_args()

    build_frontend_if_needed(force=args.rebuild)
    bootstrap_if_needed()

    cmd = [sys.executable, "-m", "uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", str(args.port)]
    if args.dev:
        cmd.append("--reload")

    print(f"Starting US Property Intelligence on http://localhost:{args.port}")
    subprocess.run(cmd, cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
