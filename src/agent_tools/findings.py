"""What agents have to return, and the list of findings across rounds."""

from dataclasses import dataclass


def _object(**properties):
    return {
        "type": "object", "properties": properties, "required": list(properties),
        "additionalProperties": False,
    }  # fmt: skip


def _list(**properties):
    return {"type": "array", "items": _object(**properties)}


def _one_of(*values):
    return {"type": "string", "enum": list(values)}


TEXT = {"type": "string"}
REVIEW = _object(
    summary=TEXT,
    previous=_list(id=TEXT, status=_one_of("resolved", "still_open", "withdrawn"), reason=TEXT),
    findings=_list(title=TEXT, severity=_one_of("serious", "minor"), detail=TEXT, location=TEXT),
)
RESPONSES = _list(id=TEXT, action=_one_of("fixed", "declined"), reason=TEXT)
FIX = _object(responses=RESPONSES, commit_message=TEXT)
REVISION = _object(responses=RESPONSES, body=TEXT, questions={"type": "array", "items": TEXT})


@dataclass
class Finding:
    id: str
    title: str
    severity: str
    detail: str
    location: str
    status: str = "open"
    response: str = ""  # what the author said
    reply: str = ""  # what the reviewer said about that
    declined: bool = False
    disputed: bool = False  # the reviewer insists although the author declined


class Findings(list):
    def serious(self):
        return [f for f in self if f.status == "open" and f.severity == "serious"]

    def add_review(self, review):
        known = {f.id: f for f in self if f.status == "open"}
        for item in review["previous"]:
            if finding := known.get(item["id"]):
                finding.reply = item["reason"]
                if item["status"] == "still_open":
                    finding.disputed = finding.declined
                else:
                    finding.status = item["status"]
        for item in review["findings"]:
            self.append(Finding(id=f"F{len(self) + 1}", **item))

    def add_responses(self, responses):
        known = {f.id: f for f in self if f.status == "open"}
        for item in responses:
            if finding := known.get(item["id"]):
                finding.declined = item["action"] == "declined"
                finding.response = f"{item['action']}: {item['reason']}"

    def for_prompt(self):
        """Open findings, for either agent."""
        return "\n\n".join(
            f"{f.id} [{f.severity}] {f.title}\nAt: {f.location}\n{f.detail}"
            + (f"\nAuthor {f.response}" if f.response else "")
            + (f"\nReviewer: {f.reply}" if f.reply else "")
            for f in self
            if f.status == "open"
        )

    def table(self):
        if not self:
            return "No findings."
        rows = ["| | Finding | Severity | Status | Author | Reviewer |", "|---" * 6 + "|"]
        for f in self:
            status = "disputed" if f.disputed and f.status == "open" else f.status
            cells = (f.id, f.title, f.severity, status, f.response, f.reply)
            clean = (c.replace("|", "\\|").replace("\n", " ") for c in cells)
            rows.append(f"| {' | '.join(clean)} |")
        for f in self:
            if f.status == "open":
                rows.append(f"\n**{f.id}: {f.title}** ({f.location})\n\n{f.detail}")
        return "\n".join(rows)
