"""The review loops with real Git, and stand-ins for GitHub and the two agents."""

import subprocess

import pytest

from agent_tools import Stop, cli, review, shell

SERIOUS = {"title": "Crash", "severity": "serious", "detail": "Why", "location": "app.py:1"}
CLAUDE = "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"


def reviewed(*findings, **previous):
    items = [
        {"id": i, "status": status, "reason": "reviewer says"} for i, status in previous.items()
    ]
    return {"summary": "s", "previous": items, "findings": list(findings)}


def answered(action="fixed"):
    responses = [{"id": "F1", "action": action, "reason": "because"}]
    return {"responses": responses, "commit_message": "Fix the crash"}


def sh(cwd, *args):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class World:
    """A repository with an open PR, a local folder in place of GitHub, and scripted agents."""

    def __init__(self, tmp_path, monkeypatch):
        self.remote, self.root = tmp_path / "remote.git", tmp_path / "repo"
        sh(tmp_path, "git", "init", "-q", "--bare", str(self.remote))
        sh(tmp_path, "git", "init", "-q", "-b", "main", str(self.root))
        sh(self.root, "git", "config", "user.name", "T")
        sh(self.root, "git", "config", "user.email", "t@example.com")
        sh(self.root, "git", "config", f"url.{self.remote}.insteadOf", "https://github.com/a/b.git")
        self.base = self.commit(".agent-tools.toml", 'test = "touch junk; ! grep bug app.py"')
        sh(self.root, "git", "switch", "-qc", "topic")
        self.head = self.commit("app.py", "bug", f"Add app\n\n{CLAUDE}")
        sh(self.root, "git", "push", "-q", str(self.remote), "main", "topic")
        sh(self.root, "git", "switch", "-q", "main")
        self.script, self.asked, self.posted, self.prompts = [], [], [], []
        self.issue = {"title": "I", "body": "old", "state": "open", "author_association": "OWNER"}
        self.full_name, self.target = "a/b", "topic"
        monkeypatch.setattr(review, "repo_name", lambda _: "a/b")
        monkeypatch.setattr(review, "discussion", lambda *_: "")
        monkeypatch.setattr(review, "api", self.api)
        monkeypatch.setattr(review, "ask", self.ask)
        monkeypatch.setattr(review, "post_summary", lambda *a: self.posted.append(a[2]) or "url")

    def commit(self, name, text, message="m"):
        (self.root / name).write_text(text)
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-qm", message)
        return sh(self.root, "git", "rev-parse", "HEAD")

    def api(self, path, method="GET", **fields):
        if "/issues/" in path:
            self.issue.update(fields)
            return dict(self.issue)
        return {
            "state": "open", "title": "T", "body": "Closes #1",
            "head": {"sha": self.head, "ref": self.target, "repo": {"full_name": self.full_name}},
            "base": {"sha": self.base, "repo": {"full_name": "a/b"}},
        }  # fmt: skip

    def ask(self, agent, prompt, schema, cwd, edit=False):
        self.asked.append((agent, edit))
        self.prompts.append(prompt)
        step = self.script.pop(0)
        if callable(step):
            step = step(cwd)
        return step

    def pushed(self):
        return sh(self.remote, "git", "log", "-1", "--format=%s", self.target)

    def add_to_pr(self, text):
        sh(self.root, "git", "switch", "-q", "topic")
        self.move_pr(self.commit("app.py", text))
        sh(self.root, "git", "switch", "-q", "main")

    def move_pr(self, head):
        self.head = head
        sh(self.root, "git", "push", "-qf", str(self.remote), f"{head}:refs/heads/topic")


@pytest.fixture
def world(tmp_path, monkeypatch):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "AGENT_TOOLS_WORKER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    return World(tmp_path, monkeypatch)


def fix(tree):
    (tree / "app.py").write_text("fine")
    return answered()


def run_printed_push(world, capsys):
    hint = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("  git "))
    sh(world.root, "sh", "-c", hint)


def test_pr_is_fixed_and_kept_local(world, capsys):
    world.script = [reviewed(SERIOUS), fix, reviewed(F1="resolved")]
    assert review.review_pr(world.root, 5)
    assert world.asked == [("codex", False), ("claude", True), ("codex", False)]
    assert world.pushed() == "Add app"
    run_printed_push(world, capsys)
    assert world.pushed() == "Fix the crash"
    files = sh(world.root, "git", "show", "--stat", "--format=%B", "agent-tools/pr-5")
    assert "Co-Authored-By: Claude" in files and "app.py" in files and "junk" not in files
    assert "Ready once you push the fixes" in world.posted[0]
    assert "Review the whole diff" in world.prompts[0] and "follow-up" not in world.prompts[0]
    assert "follow-up" in world.prompts[2]
    assert "+fine" in world.prompts[2].split("<latest_changes>")[-1].split("</latest_changes>")[0]
    assert sh(world.root, "git", "status", "--porcelain") == ""


def test_pr_fixes_are_pushed_on_request(world):
    world.script = [reviewed(SERIOUS), fix, reviewed(F1="resolved")]
    assert review.review_pr(world.root, 5, push=True)
    assert world.pushed() == "Fix the crash"
    assert "Ready for you to review and merge" in world.posted[0]


def test_secret_in_an_earlier_commit_is_not_pushed(world):
    def leak(tree):
        (tree / "app.py").write_text("ghp_" + "a" * 36)
        return answered()

    world.script = [reviewed(SERIOUS), leak, reviewed(F1="still_open"), fix]
    world.script.append(reviewed(F1="resolved"))
    with pytest.raises(Stop, match="key or token"):
        review.review_pr(world.root, 5, push=True)
    assert world.pushed() == "Add app"


def test_second_run_continues_with_unpushed_fixes(world):
    world.script = [reviewed(SERIOUS), fix, reviewed(F1="resolved"), reviewed()]
    assert review.review_pr(world.root, 5) and review.review_pr(world.root, 5)
    assert "Fix the crash" in world.posted[1]


def test_unpushed_fixes_are_not_overwritten_when_the_pr_moves(world):
    world.script = [reviewed(SERIOUS), fix, reviewed(F1="resolved")]
    review.review_pr(world.root, 5)
    sh(world.root, "git", "switch", "-q", "topic")
    world.head = world.commit("app.py", "other")
    sh(world.root, "git", "push", "-q", str(world.remote), "topic")
    with pytest.raises(Stop, match="never pushed"):
        review.review_pr(world.root, 5)


def test_commits_removed_from_the_pr_do_not_come_back(world):
    first = world.head
    world.add_to_pr("fine")
    world.script = [reviewed(), reviewed(), answered()]
    assert review.review_pr(world.root, 5)
    world.move_pr(first)
    assert not review.review_pr(world.root, 5, push=True)
    assert first[:10] in world.posted[1] and "Fixes by" not in world.posted[1]
    assert world.pushed() == "Add app"


@pytest.mark.parametrize("by_hand", [False, True])
def test_pushed_fix_removed_from_the_pr_does_not_come_back(world, capsys, by_hand):
    world.script = [reviewed(SERIOUS), fix, reviewed(F1="resolved"), reviewed(), answered()]
    assert review.review_pr(world.root, 5, push=not by_hand)
    if by_hand:
        run_printed_push(world, capsys)
    assert world.pushed() == "Fix the crash"
    world.move_pr(world.head)
    assert not review.review_pr(world.root, 5, push=True)
    assert "Fixes by" not in world.posted[1] and world.pushed() == "Add app"


def test_fixes_on_top_of_removed_commits_stop_the_run(world):
    first = world.head
    world.add_to_pr("another bug")
    world.script = [reviewed(SERIOUS), fix, reviewed(F1="resolved")]
    assert review.review_pr(world.root, 5)
    world.move_pr(first)
    with pytest.raises(Stop, match="never pushed"):
        review.review_pr(world.root, 5, push=True)


def test_pr_that_changes_during_the_review_is_not_ready(world):
    def moved(_):
        world.head = "0" * 40
        return reviewed(F1="resolved")

    world.script = [reviewed(SERIOUS), fix, moved]
    with pytest.raises(Stop, match="changed during the review"):
        review.review_pr(world.root, 5, push=True)
    assert not world.posted and world.pushed() == "Add app"


def test_push_command_quotes_the_branch_name(world, capsys):
    world.target = "fix/$rate"
    sh(world.remote, "git", "branch", world.target, "topic")
    world.script = [reviewed(SERIOUS), fix, reviewed(F1="resolved")]
    assert review.review_pr(world.root, 5)
    run_printed_push(world, capsys)
    assert world.pushed() == "Fix the crash"


def test_failing_tests_are_never_ready(world):
    world.script = [reviewed(), answered()]
    assert not review.review_pr(world.root, 5)
    assert "changed nothing" in world.posted[0] and "FAILED" in world.posted[0]


def test_disagreement_goes_to_the_user(world, capsys):
    world.script = [reviewed(SERIOUS), answered("declined"), reviewed(F1="still_open")]
    assert not review.review_pr(world.root, 5)
    assert "Needs your decision" in world.posted[0] and "reviewer says" in world.posted[0]
    assert "**F1: Crash** (app.py:1)\n\nWhy" in world.posted[0]
    assert "Why" in capsys.readouterr().out


def test_rounds_are_limited(world):
    def change(tree):
        with (tree / "app.py").open("a") as file:
            file.write("more bug")
        return answered()

    world.script = [reviewed(SERIOUS), change] + [reviewed(F1="still_open"), change] * 3
    assert not review.review_pr(world.root, 5)
    assert len(world.asked) == 7 and "after 4 rounds" in world.posted[0]


def test_forks_are_refused(world):
    world.full_name = "stranger/b"
    with pytest.raises(Stop, match="forks"):
        review.review_pr(world.root, 5)
    assert not world.asked


def revised(body, *questions):
    return {"responses": answered()["responses"], "body": body, "questions": list(questions)}


def test_issue_is_updated_when_ready(world):
    world.script = [reviewed(SERIOUS), revised("new"), reviewed(F1="resolved")]
    assert review.review_issue(world.root, 1, "claude")
    assert world.issue["body"] == "new"
    assert world.asked == [("codex", False), ("claude", False), ("codex", False)]


def test_issue_with_questions_is_only_proposed(world):
    world.script = [reviewed(SERIOUS), revised("new", "Which one?"), reviewed(F1="resolved")]
    assert not review.review_issue(world.root, 1, "claude")
    assert world.issue["body"] == "old"
    assert "Which one?" in world.posted[0] and "new" in world.posted[0]


def test_empty_issue_text_is_refused(world):
    world.script = [reviewed(SERIOUS), revised(" ")]
    with pytest.raises(Stop, match="empty"):
        review.review_issue(world.root, 1, "claude")
    assert world.issue["body"] == "old" and not world.posted


def test_issue_edited_meanwhile_is_not_overwritten(world):
    def edited(_):
        world.issue["body"] = "edited by the user"
        return reviewed(F1="resolved")

    world.script = [reviewed(SERIOUS), revised("new"), edited]
    with pytest.raises(Stop, match="edited"):
        review.review_issue(world.root, 1, "claude")
    assert world.issue["body"] == "edited by the user"


def test_dry_run_changes_nothing_on_github(world, capsys):
    world.script = [reviewed(SERIOUS), revised("new"), reviewed(F1="resolved")]
    review.review_issue(world.root, 1, "claude", post=False)
    assert world.issue["body"] == "old" and not world.posted
    assert "Proposed issue text" in capsys.readouterr().out


def test_issue_from_a_stranger_is_refused(world):
    world.issue["author_association"] = "NONE"
    with pytest.raises(Stop, match="without access"):
        review.review_issue(world.root, 1, "claude")


@pytest.mark.parametrize(
    "message, author",
    [(CLAUDE, "claude"), ("co-authored-by: Codex <noreply@openai.com>", "codex"), ("x", None)],
)
def test_author_detection(message, author):
    if author:
        assert review.find_author(None, ["Subject", "", message]) == author
    else:
        with pytest.raises(Stop, match="--author"):
            review.find_author(None, [message])


def test_discussion_skips_strangers_and_our_summary(monkeypatch):
    def comment(who, body):
        return {"user": {"login": "u"}, "author_association": who, "body": body}

    found = [comment("OWNER", "keep"), comment("NONE", "evil"), comment("OWNER", shell.MARKER)]
    monkeypatch.setattr(shell, "comments", lambda *_: found)
    assert shell.discussion("a/b", 1) == "u: keep"


def test_secrets_are_not_posted(monkeypatch):
    monkeypatch.setattr(shell, "api", lambda *_, **__: pytest.fail("posted"))
    with pytest.raises(Stop, match="key or token"):
        shell.post_summary("a/b", 1, "token ghp_" + "a" * 36)


def test_setup_installs_both_skills_but_keeps_foreign_ones(world, capsys):
    assert cli.main(["setup"]) == 0 and cli.main(["setup"]) == 0
    skill = cli.Path.home() / ".agents/skills/review-pr/SKILL.md"
    skill.write_text("mine")
    assert cli.main(["setup"]) == 1 and skill.read_text() == "mine"


def test_agents_cannot_start_reviews(monkeypatch, capsys):
    monkeypatch.setenv("AGENT_TOOLS_WORKER", "1")
    assert cli.main(["review", "pr", "1"]) == 1
