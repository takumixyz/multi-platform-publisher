"""Agent example: batch readiness sweep over every episode.

Usage: python examples/agent/batch_check.py [ROOT] [platform,platform]
Exit code 0 when every episode is ready on the selected platforms
(or already linked), 2 when some episode needs fixes, 1 on error.
Suitable as a cron/CI gate before a human fill session.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from publisher import agent_api  # noqa: E402


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else None
    platforms = sys.argv[2] if len(sys.argv) > 2 else None
    result = agent_api.batch_plan(root, platforms)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["ok"]:
        return 1
    needs_work = [row for row in result["data"]["episodes"]
                  if row["not_ready"]]
    return 2 if needs_work else 0


if __name__ == "__main__":
    raise SystemExit(main())
