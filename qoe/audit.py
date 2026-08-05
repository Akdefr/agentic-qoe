"""
Audit trail. Every decision the agent makes is logged: what the model proposed, its
confidence, whether it was routed to a human, and the final call. This is what makes the
system defensible to an auditor or a deal team.
"""
from __future__ import annotations
import csv, json, os


class AuditLog:
    def __init__(self) -> None:
        self.records: list[dict] = []

    def log(self, **record) -> None:
        self.records.append(record)

    def write(self, out_dir: str) -> None:
        """
        Write the trail, and do not let a locked file kill the run.

        The CSV is the file a reviewer is most likely to have open in Excel while the
        pipeline runs — which on Windows takes an exclusive lock and raises PermissionError.
        Losing an entire run because someone was reading the previous one is a bad trade,
        and it happens exactly when it hurts most: during a demo.

        The JSON is the machine-readable copy and always gets written first, so nothing is
        actually lost when the CSV is blocked. The warning is loud rather than silent
        because a reader who does not know the CSV is stale will trust it.
        """
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "audit_trail.json"), "w", encoding="utf-8") as f:
            json.dump(self.records, f, indent=2)
        if not self.records:
            return

        cols = list(self.records[0].keys())
        path = os.path.join(out_dir, "audit_trail.csv")
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                for r in self.records:
                    w.writerow({k: (";".join(v) if isinstance(v, list) else v)
                                for k, v in r.items()})
        except PermissionError:
            print(f"  [!] {os.path.basename(path)} is locked — close it in Excel and re-run "
                  f"if you need the CSV. audit_trail.json was written and is current.")
