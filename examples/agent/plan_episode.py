"""Agent example: doctor -> scan -> plan -> dry-run fill.

Usage: python examples/agent/plan_episode.py [ROOT] [EPISODE_ID]
Prints one JSON envelope per step; exits non-zero if any step fails.
Nothing is filled for real: fill stays in dry-run here.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from publisher import agent_api  # noqa: E402


def show(envelope):
    print(json.dumps(envelope, ensure_ascii=False, indent=2))
    return envelope["ok"]


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else None
    episode_id = sys.argv[2] if len(sys.argv) > 2 else None

    if not show(agent_api.doctor(root)):
        return 1
    scanned = agent_api.scan(root)
    if not show(scanned):
        return 1
    episodes = scanned["data"]["episodes"]
    if not episodes:
        print("No episodes in root", file=sys.stderr)
        return 1
    episode_id = episode_id or episodes[0]["id"]
    if not show(agent_api.plan(root, episode_id)):
        return 1
    # Dry-run is the default; a real fill needs dry_run=False and a
    # human to review the opened pages and click Publish.
    if not show(agent_api.fill(root, episode_id, dry_run=True)):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
