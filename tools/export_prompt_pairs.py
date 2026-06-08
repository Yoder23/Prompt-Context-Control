from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from context_compiler import compile_agent_package
from context_compiler.tokenizer import estimate_tokens
from tools.external_validation import _select_handoff_prompt


def main() -> int:
    parser = argparse.ArgumentParser(description="Export messy/clean prompt pairs for manual A/B testing.")
    parser.add_argument("--cases", default="external_validation/cases")
    parser.add_argument("--mode", default="balanced")
    parser.add_argument("--agent", default="codex")
    parser.add_argument("--out", default="external_validation/manual_handoff/all_prompt_pairs.json")
    parser.add_argument(
        "--copy-out",
        default="external_validation/manual_handoff/all_prompt_pairs_copy_paste.txt",
        help="Plain-text copy/paste friendly output file.",
    )
    parser.add_argument(
        "--split-dir",
        default="external_validation/manual_handoff/prompt_pairs",
        help="Directory where per-case messy/clean prompt files are written.",
    )
    args = parser.parse_args()

    case_root = ROOT / args.cases
    rows: list[dict] = []
    for case in sorted([p for p in case_root.iterdir() if p.is_dir()]):
        prompt_path = case / "input.txt"
        if not prompt_path.exists():
            continue
        raw = prompt_path.read_text(encoding="utf-8")
        package = compile_agent_package(raw, mode=args.mode, target_agent=args.agent)
        clean = _select_handoff_prompt(raw, package)
        rows.append(
            {
                "case": case.name,
                "mode": args.mode,
                "agent": args.agent,
                "messy_prompt": raw,
                "clean_prompt": clean,
                "messy_tokens": estimate_tokens(raw),
                "clean_tokens": estimate_tokens(clean),
            }
        )

    out_path = ROOT / args.out
    copy_path = ROOT / args.copy_out
    split_dir = ROOT / args.split_dir

    out_path.parent.mkdir(parents=True, exist_ok=True)
    copy_path.parent.mkdir(parents=True, exist_ok=True)
    split_dir.mkdir(parents=True, exist_ok=True)

    out_path.write_text(json.dumps({"pairs": rows}, indent=2), encoding="utf-8")

    blocks: list[str] = []
    blocks.append("PROMPT PAIRS (COPY/PASTE READY)")
    blocks.append(f"mode={args.mode} agent={args.agent} cases={len(rows)}")
    blocks.append("Copy one prompt block at a time. Clean prompts are the v4/v5 handoff output.")
    blocks.append("")
    for idx, row in enumerate(rows, start=1):
        case_dir = split_dir / row["case"]
        case_dir.mkdir(parents=True, exist_ok=True)
        messy_file = case_dir / "messy_prompt.txt"
        clean_file = case_dir / "clean_prompt.txt"
        messy_file.write_text(row["messy_prompt"], encoding="utf-8")
        clean_file.write_text(row["clean_prompt"], encoding="utf-8")

        blocks.append("=" * 80)
        blocks.append(f"CASE {idx}: {row['case']}")
        blocks.append(f"tokens: messy={row['messy_tokens']} clean={row['clean_tokens']}")
        blocks.append(f"messy file: {messy_file.as_posix()}")
        blocks.append(f"clean file: {clean_file.as_posix()}")
        blocks.append("")
        blocks.append("MESSY PROMPT")
        blocks.append(row["messy_prompt"].rstrip())
        blocks.append("")
        blocks.append("CLEAN PROMPT")
        blocks.append(row["clean_prompt"].rstrip())
        blocks.append("")

    copy_path.write_text("\n".join(blocks).strip() + "\n", encoding="utf-8")

    print(f"wrote {len(rows)} pairs -> {out_path}")
    print(f"wrote copy/paste layout -> {copy_path}")
    print(f"wrote per-case files -> {split_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
