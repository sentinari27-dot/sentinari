"""
Publish the Sentinari showcase to the Bitbucket static site.

Bitbucket Cloud serves a static website only from a repository named
<sentinari.bitbucket.io> in the workspace. This script snapshots the tracked
files in docs/ and pushes that snapshot to the site repository main branch.

Set BITBUCKET_SHOWCASE_URL to the site repository clone URL (with your access
token if needed). Default: https://bitbucket.org/sentinari/sentinari.bitbucket.io.git
"""

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_URL = "https://bitbucket.org/sentinari/sentinari.bitbucket.io.git"


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def main():
    url = os.environ.get("BITBUCKET_SHOWCASE_URL", DEFAULT_URL).strip() or DEFAULT_URL

    tree = git("rev-parse", "HEAD:docs")
    if tree.returncode != 0:
        print(f"[ERROR] Cannot read docs/ from HEAD: {tree.stderr.strip()}")
        return 1

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    commit = git("commit-tree", tree.stdout.strip(), "-m", f"showcase: publish docs ({stamp})")
    if commit.returncode != 0:
        print(f"[ERROR] Cannot create showcase snapshot: {commit.stderr.strip()}")
        return 1
    sha = commit.stdout.strip()
    print(f"Showcase snapshot: {sha}")

    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    push = subprocess.run(
        ["git", "-C", str(ROOT), "push", "--force", url, f"{sha}:refs/heads/main"],
        capture_output=True,
        text=True,
        env=env,
    )
    if push.stdout.strip():
        print(push.stdout.strip())
    if push.stderr.strip():
        print(push.stderr.strip())
    if push.returncode != 0:
        print("[ERROR] Showcase push failed.")
        print("Check that the repo sentinari/sentinari.bitbucket.io exists in Bitbucket,")
        print("and that BITBUCKET_SHOWCASE_URL has a token with write access to it.")
        return 1

    print("[SUCCESS] Showcase published to https://sentinari.bitbucket.io")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
