#!/usr/bin/env python3
import subprocess, os

token = os.environ["GH_TOKEN"]
git_dir = "/Users/tongjin/tajiduo-sign"

# Set remote URL with token
remote_url = f"https://aotian16:***@github.com/aotian16/tajiduo-sign.git"
subprocess.run(["git", "-C", git_dir, "remote", "set-url", "origin", remote_url],
               capture_output=True, timeout=5)

# Push
r = subprocess.run(["git", "-C", git_dir, "push", "-u", "origin", "main"],
                   capture_output=True, text=True, timeout=30)
print(r.stdout)
if r.stderr:
    print(r.stderr[:500])
print(f"Exit: {r.returncode}")

# Clean remote URL (remove token)
subprocess.run(["git", "-C", git_dir, "remote", "set-url", "origin",
                "https://github.com/aotian16/tajiduo-sign.git"],
               capture_output=True, timeout=5)
