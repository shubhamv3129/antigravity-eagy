#!/usr/bin/env python3
"""CLI for antigravity-eagy Continuous Learning (instincts) & Session Memory (checkpoints)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eagy_store  # noqa: E402


def _cmd_status(store: eagy_store.ProjectStore, _args: argparse.Namespace) -> None:
    proj_inst = store.load_instincts("project")
    glob_inst = store.load_instincts("global")
    cps = store.load_checkpoints()
    obs = store.recent_observations(limit=500)
    out = {
        "project_id": store.project_id,
        "project_name": store.git_info["name"],
        "branch": store.git_info.get("branch", ""),
        "data_dir": str(store.project_dir),
        "project_instincts": len(proj_inst),
        "global_instincts": len(glob_inst),
        "checkpoints": len(cps),
        "recent_observations": len(obs),
        "latest_checkpoint": cps[-1] if cps else None,
    }
    print(json.dumps(out, indent=2))


def _cmd_list(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    if args.scope == "all":
        items = store.load_instincts("project") + store.load_instincts("global")
    else:
        items = store.load_instincts(args.scope)
    items.sort(key=lambda x: (-float(x.get("confidence", 0)), x.get("title", "")))
    print(json.dumps(items, indent=2))


def _cmd_add(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    entry = store.add_or_update_instinct(
        title=args.title,
        trigger=args.trigger,
        guidance=args.guidance,
        domain=args.domain,
        confidence=args.confidence,
        scope=args.scope,
        source=args.source,
    )
    print(json.dumps(entry, indent=2))


def _cmd_reinforce(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    entry = store.adjust_instinct_confidence(args.id, abs(args.delta), scope=args.scope)
    if not entry:
        sys.stderr.write(f"Instinct not found: {args.id}\n")
        raise SystemExit(1)
    print(json.dumps(entry, indent=2))


def _cmd_decay(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    entry = store.adjust_instinct_confidence(args.id, -abs(args.delta), scope=args.scope)
    if not entry:
        sys.stderr.write(f"Instinct not found: {args.id}\n")
        raise SystemExit(1)
    print(json.dumps(entry, indent=2))


def _cmd_promote(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    entry = store.promote_instinct(args.id)
    if not entry:
        sys.stderr.write(f"Project instinct not found: {args.id}\n")
        raise SystemExit(1)
    print(json.dumps(entry, indent=2))


def _cmd_prune(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    removed = store.prune_instincts(min_confidence=args.min_confidence, scope=args.scope)
    print(json.dumps({"removed": removed, "scope": args.scope, "min_confidence": args.min_confidence}))


def _cmd_observations(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    print(json.dumps(store.recent_observations(limit=args.limit), indent=2))


def _cmd_evolve(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    """Draft a Antigravity SKILL.md from high-confidence instincts in a domain."""
    items = [
        i
        for i in store.load_instincts(args.scope)
        if float(i.get("confidence", 0)) >= args.min_confidence
        and (not args.domain or i.get("domain") == args.domain)
    ]
    items.sort(key=lambda x: -float(x.get("confidence", 0)))
    if not items:
        print("No instincts met the confidence/domain threshold for skill evolution.")
        return

    skill_slug = args.skill_name or f"{store.git_info['name']}-{args.domain or 'conventions'}"
    skill_slug = eagy_store._slugify(skill_slug)
    lines = [
        "---",
        f"name: {skill_slug}",
        f"description: Learned conventions for {store.git_info['name']} ({args.domain or 'general'}) evolved from {len(items)} high-confidence EAGY instincts.",
        "---",
        "",
        f"# {skill_slug}",
        "",
        "Auto-drafted from repeated verified engineering instincts:",
        "",
    ]
    for inst in items:
        lines.append(f"## {inst['title']} (confidence {inst['confidence']:.2f}, n={inst.get('evidence_count', 1)})")
        lines.append(f"- **When:** {inst['trigger']}")
        lines.append(f"- **Do:** {inst['guidance']}")
        lines.append("")
    print("\n".join(lines))


def _cmd_cp_save(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    entry = store.save_checkpoint(
        summary=args.summary,
        decisions=args.decision or [],
        next_steps=args.next_step or [],
        modified_files=args.file or [],
        conversation_id=args.conversation_id or "",
    )
    print(json.dumps(entry, indent=2))


def _cmd_cp_list(store: eagy_store.ProjectStore, args: argparse.Namespace) -> None:
    cps = store.load_checkpoints()
    print(json.dumps(cps[-args.limit :], indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description="antigravity-eagy instincts & memory CLI.")
    parser.add_argument("--workspace", default=".", help="Target workspace path.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Show project store summary.")

    p_list = sub.add_parser("list", help="List instincts.")
    p_list.add_argument("--scope", choices=("project", "global", "all"), default="all")

    p_add = sub.add_parser("add", help="Add or reinforce an atomic instinct.")
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--trigger", required=True)
    p_add.add_argument("--guidance", required=True)
    p_add.add_argument("--domain", default="general")
    p_add.add_argument("--confidence", type=float, default=0.55)
    p_add.add_argument("--scope", choices=("project", "global"), default="project")
    p_add.add_argument("--source", default="manual")

    p_reinf = sub.add_parser("reinforce", help="Increase instinct confidence.")
    p_reinf.add_argument("--id", required=True)
    p_reinf.add_argument("--delta", type=float, default=0.1)
    p_reinf.add_argument("--scope", choices=("project", "global"), default="project")

    p_decay = sub.add_parser("decay", help="Decrease instinct confidence.")
    p_decay.add_argument("--id", required=True)
    p_decay.add_argument("--delta", type=float, default=0.15)
    p_decay.add_argument("--scope", choices=("project", "global"), default="project")

    p_prom = sub.add_parser("promote", help="Promote a project instinct to global scope.")
    p_prom.add_argument("--id", required=True)

    p_prune = sub.add_parser("prune", help="Prune low-confidence instincts.")
    p_prune.add_argument("--min-confidence", type=float, default=0.25)
    p_prune.add_argument("--scope", choices=("project", "global"), default="project")

    p_obs = sub.add_parser("observations", help="Show recent sanitized tool observations.")
    p_obs.add_argument("--limit", type=int, default=25)

    p_evolve = sub.add_parser("evolve", help="Generate a draft SKILL.md from mature instincts.")
    p_evolve.add_argument("--domain", default="")
    p_evolve.add_argument("--min-confidence", type=float, default=0.7)
    p_evolve.add_argument("--scope", choices=("project", "global"), default="project")
    p_evolve.add_argument("--skill-name", default="")

    p_cps = sub.add_parser("checkpoint-save", help="Save a structured session checkpoint.")
    p_cps.add_argument("--summary", required=True)
    p_cps.add_argument("--decision", action="append")
    p_cps.add_argument("--next-step", action="append")
    p_cps.add_argument("--file", action="append")
    p_cps.add_argument("--conversation-id", default="")

    p_cpl = sub.add_parser("checkpoint-list", help="List recent session checkpoints.")
    p_cpl.add_argument("--limit", type=int, default=10)

    args = parser.parse_args()
    store = eagy_store.ProjectStore(Path(args.workspace))

    handlers = {
        "status": _cmd_status,
        "list": _cmd_list,
        "add": _cmd_add,
        "reinforce": _cmd_reinforce,
        "decay": _cmd_decay,
        "promote": _cmd_promote,
        "prune": _cmd_prune,
        "observations": _cmd_observations,
        "evolve": _cmd_evolve,
        "checkpoint-save": _cmd_cp_save,
        "checkpoint-list": _cmd_cp_list,
    }
    handlers[args.cmd](store, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
