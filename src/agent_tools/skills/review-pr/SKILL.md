---
name: review-pr
description: Have the other coding agent (Claude Code or Codex) review a GitHub pull request while its author fixes the findings. Use when the user asks for a cross-agent or independent review of a PR.
---

<!-- Installed by agent-tools. Run `agent-tools setup` to update it. -->

# Review a pull request with the other agent

Run this in the repository:

    agent-tools review pr NUMBER --author AUTHOR

- AUTHOR is the agent that wrote it, `claude` or `codex`. That is you only if you wrote it. If you
  don't know, leave `--author` out, and ask the user if the command says it can't tell.
- It starts both agents itself, so don't review or fix anything yourself.
- It can take many minutes. Run it in the background, without a short timeout, and wait for it.
- It needs network access and your user's logins. If your sandbox blocks that, ask for approval to
  run this one command outside it.

It commits fixes to a separate local branch and updates one PR comment. Only add `--push` if the user asks for it. Never merge the PR.

Then tell the user the outcome as printed, and anything that needs their decision.
