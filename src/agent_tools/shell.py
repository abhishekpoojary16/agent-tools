"""Run commands, Git and the GitHub API."""

import json
import re
import subprocess

from agent_tools import Stop

TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
MARKER = "<!-- agent-tools -->"
# Use gh's login for this command only, so a broken SSH key or other helper does not matter.
GH_LOGIN = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}|\bsk-[\w-]{20,}"
    r"|\bAKIA[A-Z0-9]{16}\b"
)


def run(argv, cwd=None, stdin=None, timeout=300, env=None):
    try:
        return subprocess.run(
            argv, cwd=cwd, input=stdin or "", capture_output=True, text=True, errors="replace",
            timeout=timeout, env=env,
        )  # fmt: skip
    except FileNotFoundError:
        raise Stop(f"{argv[0]} is not installed") from None
    except subprocess.TimeoutExpired:
        raise Stop(f"{argv[0]} took longer than {timeout // 60} minutes") from None


def git(cwd, *args):
    done = run(["git", *args], cwd)
    if done.returncode:
        raise Stop(f"git {' '.join(args[:2])} failed: {done.stderr.strip()[-400:]}")
    return done.stdout.strip()


def api(path, method="GET", **fields):
    argv = ["gh", "api", path, "--method", method]
    done = run([*argv, "--input", "-"] if fields else argv, stdin=json.dumps(fields))
    if done.returncode:
        raise Stop(f"GitHub request failed ({path}): {done.stderr.strip()[-300:]}")
    return json.loads(done.stdout)


def repo_name(cwd):
    url = git(cwd, "remote", "get-url", "origin")
    match = re.search(r"github\.com[:/]([\w-]+/[\w.-]+?)(?:\.git)?/?$", url)
    if not match:
        raise Stop("The origin remote is not a GitHub repository")
    return match[1]


def comments(repo, number):
    """All comments, oldest first."""
    found, page = [], 1
    while batch := api(f"repos/{repo}/issues/{number}/comments?per_page=100&page={page}"):
        found += batch
        page += 1
    return found


def discussion(repo, number):
    """What people with access to the repository wrote, without our own summaries."""
    return "\n\n".join(
        f"{c['user']['login']}: {c['body']}"
        for c in comments(repo, number)
        if c["author_association"] in TRUSTED and MARKER not in c["body"]
    )


def check_secrets(text):
    if SECRET.search(text):
        raise Stop("Nothing was posted: the text looks like it contains a key or token")


def post_summary(repo, number, text):
    """Keep one summary comment per issue or PR, and update it on later runs."""
    check_secrets(text)
    body = f"{MARKER}\n{text}"
    me = api("user")["login"]
    for comment in comments(repo, number):
        if comment["body"].startswith(MARKER) and comment["user"]["login"] == me:
            path = f"repos/{repo}/issues/comments/{comment['id']}"
            return api(path, "PATCH", body=body)["html_url"]
    return api(f"repos/{repo}/issues/{number}/comments", "POST", body=body)["html_url"]
