---
name: review-issue
description: Have the other coding agent (Claude Code or Codex) review a GitHub issue while its author refines it. Use when the user asks for a cross-agent or independent review of an issue.
---

<!-- Installed by agent-tools. Run `agent-tools setup` to update it. -->

# Review a GitHub issue with the other agent

Run this in the repository:

    agent-tools review issue NUMBER --author AUTHOR

- AUTHOR is the agent that wrote it, `claude` or `codex`. That is you only if you wrote it. If you
  don't know, leave `--author` out, and ask the user if the command says it can't tell.
- It starts both agents itself, so don't review or fix anything yourself.
- It can take many minutes. Run it in the background, without a short timeout, and wait for it.
- It needs network access and your user's logins. If your sandbox blocks that, ask for approval to
  run this one command outside it.

It may update the issue text and one comment. A finished review is not permission to implement the issue, so stop there.

Then tell the user the outcome as printed, and anything that needs their decision.
