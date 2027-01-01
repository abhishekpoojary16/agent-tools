import argparse
import os
import sys
from importlib import resources
from pathlib import Path

from agent_tools import Stop
from agent_tools.review import review_issue, review_pr
from agent_tools.shell import git

SKILL_FOLDERS = (".claude/skills", ".agents/skills")


def setup():
    """Install the two skills for Claude Code and Codex."""
    for folder in SKILL_FOLDERS:
        for name in ("review-issue", "review-pr"):
            target = Path.home() / folder / name / "SKILL.md"
            if target.exists() and "Installed by agent-tools" not in target.read_text():
                raise Stop(f"You already have a different skill at {target}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                (resources.files("agent_tools") / "skills" / name / "SKILL.md").read_text()
            )
            print(f"Installed {target}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="agent-tools",
        description="Claude Code and Codex review each other's GitHub issues and pull requests.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="install the skills for Claude Code and Codex")
    review = commands.add_parser("review", help="review an issue or a PR")
    review.add_argument("kind", choices=("issue", "pr"))
    review.add_argument("number", type=int)
    review.add_argument("--author", choices=("claude", "codex"), help="who wrote it")
    review.add_argument("--push", action="store_true", help="push the fixes to the PR")
    review.add_argument(
        "--dry-run", action="store_true", help="print the result, change nothing on GitHub"
    )
    args = parser.parse_args(argv)
    try:
        if os.environ.get("AGENT_TOOLS_WORKER"):
            raise Stop("A reviewing agent cannot start another review")
        if args.command == "setup":
            setup()
            return 0
        root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel"))
        post = not args.dry_run
        if args.kind == "issue":
            ready = review_issue(root, args.number, args.author, post)
        else:
            ready = review_pr(root, args.number, args.author, args.push and post, post)
        return 0 if ready else 2
    except Stop as problem:
        print(f"Stopped: {problem}", file=sys.stderr)
        return 1
