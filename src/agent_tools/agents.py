"""Ask Claude Code or Codex for one structured answer, in a fresh session."""

import json
import os
import tempfile
from pathlib import Path

from agent_tools import Stop
from agent_tools.shell import run

NAMES = {"claude": "Claude Code", "codex": "Codex"}
TRAILERS = {
    "claude": "Co-Authored-By: Claude <noreply@anthropic.com>",
    "codex": "Co-Authored-By: Codex <noreply@openai.com>",
}
TIMEOUT = 30 * 60
# Set when Claude Code itself runs this tool. A new session must not think it is part of that one.
SESSION = {"CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ID",
           "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_EFFORT"}  # fmt: skip


def ask(agent, prompt, schema, cwd, edit=False):
    """Without `edit`, the agent can read the folder but not change it."""
    # The first variable stops an agent from starting another review. The second keeps the user's
    # account connectors, such as email, out of the session.
    env = {key: value for key, value in os.environ.items() if key not in SESSION}
    env |= {"AGENT_TOOLS_WORKER": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}
    with tempfile.TemporaryDirectory() as scratch:
        schema_file, answer_file = Path(scratch, "schema.json"), Path(scratch, "answer.json")
        schema_file.write_text(json.dumps(schema))
        if agent == "claude":
            argv = [
                "claude", "--print", "--output-format", "json", "--json-schema", json.dumps(schema),
                "--strict-mcp-config", "--no-session-persistence",
                "--tools", "Read,Grep,Glob" + (",Edit,Write" if edit else ""),
                "--permission-mode", "acceptEdits" if edit else "dontAsk",
            ]  # fmt: skip
        else:
            argv = [
                "codex", "exec", "--ephemeral", "--disable", "apps", "--skip-git-repo-check",
                "--sandbox", "workspace-write" if edit else "read-only",
                "--output-schema", str(schema_file), "--output-last-message", str(answer_file), "-",
            ]  # fmt: skip
        done = run(argv, cwd, stdin=prompt, timeout=TIMEOUT, env=env)
        try:
            if agent == "claude":
                answer = json.loads(done.stdout)["structured_output"]
            else:
                answer = json.loads(answer_file.read_text())
            if done.returncode == 0 and set(answer) == set(schema["properties"]):
                return answer
        except (OSError, ValueError, KeyError, TypeError):
            pass
    detail = (done.stderr.strip() or done.stdout.strip())[-500:]
    raise Stop(f"{NAMES[agent]} did not return a usable answer.\n{detail}")
