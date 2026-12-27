"""`allnighter new`: start with a login, a database and deployment already working.

It uses Vercel's own template (Next.js and Supabase), so there is no template of ours to keep up to date.
"""
import re
import shutil
import subprocess
from pathlib import Path


def create(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise ValueError("Use small letters, numbers and dashes, for example: allnighter new clinic-triage")
    folder = Path.cwd() / name
    if folder.exists():
        raise ValueError(f"{folder} already exists.")
    npx = shutil.which("npx")
    if npx is None:
        raise ValueError("This needs Node.js. Install it from https://nodejs.org")
    result = subprocess.run([npx, "--yes", "create-next-app@latest", name, "--example", "with-supabase", "--yes"])
    if result.returncode != 0 or not (folder / "package.json").exists():
        raise ValueError("The template couldn't be created. See the messages above.")
    return folder
