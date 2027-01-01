# agent-tools

Claude Code and Codex review each other's GitHub issues and pull requests, so you don't have to
carry messages between them.

    agent-tools review issue 45 --author claude
    agent-tools review pr 46

**Pull requests:** the other agent reviews, the author fixes the valid findings or says why not, your
tests run, and the fixes are committed. This repeats until nothing serious is left, for at most four
rounds. Later rounds only check the earlier findings and the new fixes. The fixes stay on a local
branch, and the command to push them is printed. Add `--push` to push them for you. Merging is always
up to you.

**Issues:** the same with at most two reviews. The issue text is updated if it ends up ready.
Otherwise the proposed text is in the summary comment. Nobody starts implementing.

The description of a PR decides its scope, even if a linked issue asks for more.

Each run keeps one summary comment up to date. If the agents disagree on something serious, or a
product decision is needed, it stops and asks you. A run that is interrupted can just be started
again. Fixes already committed on the local branch are kept. If the PR is closed or its latest commit
changes during a review, nothing is posted or pushed. Other edits, such as to the description, are
not checked.

## Setup

You need `git`, [`gh`](https://cli.github.com), `claude` and `codex`, all logged in, and
[`uv`](https://docs.astral.sh/uv/).

    uv tool install --editable .
    agent-tools setup     # installs the review-issue and review-pr skills for both agents

After that you can also ask either agent: "review PR 46 with the other agent".

To have tests run, add `.agent-tools.toml` to the repository's main branch:

    test = "uv run pytest -q"

Without it, a PR review ends with "no tests were run".

## Options

| Option | Meaning |
|---|---|
| `--author claude` or `codex` | Who wrote it. Only PRs can be detected, from `Co-authored-by` lines. |
| `--push` | Push the fixes to the PR branch. |
| `--dry-run` | Print the result and change nothing on GitHub. |

It exits with 0 if the result is ready, 2 if it needs you and 1 if it could not run.

## Safety

Use this on repositories you trust. The agents run with their own permissions: the reviewer can only
read, and the author can only change files in a separate checkout. Your test command runs as you,
without a sandbox. PRs from forks, issues from people without access to the repository and comments
by them are not used. Your own agent settings, hooks and Codex MCP servers stay active.
