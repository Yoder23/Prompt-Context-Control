# External Validation Harness

This directory contains mock codebases and messy prompts for validating the CAC compiler as a handoff layer to coding agents.

Each case has:

- `input.txt`: the messy prompt that would be fed into CAC
- `repo/`: the buggy baseline repo
- `solution/`: the reference fixed repo used for scoring

The validation CLI in `tools/external_validation.py` compares:

- raw prompt tokens vs compiled prompt tokens
- candidate file changes vs reference file changes
- test results for the patched repo

Case design guidance:

- Include both simple one-file bugfix repos and complex multi-file/noisy-context repos.
- Keep a deterministic test command and clear expected file-touch footprint.
- Include at least one edge-case assertion in each case's repo tests.

Typical usage:

```bash
py -3 tools/external_validation.py --cases external_validation/cases --mode balanced --agent codex --bundle-root external_validation/runs
```

To score one candidate patch set, pass `--candidate-root` with a directory that contains one subdirectory per case name.

## Raw vs Compiled A/B

To compare messy-prompt fixes against CAC-compiled-prompt fixes, run each case twice and save patched trees in:

- `external_validation/candidates/raw/<case_name>/...`
- `external_validation/candidates/compiled/<case_name>/...`

Then run:

```bash
py -3 tools/external_validation.py \
	--cases external_validation/cases \
	--compare-raw-root external_validation/candidates/raw \
	--compare-compiled-root external_validation/candidates/compiled \
	--mode balanced \
	--agent codex \
	--out external_validation/ab_results.json
```

Reported A/B metrics include:

- raw prompt tokens vs compiled prompt tokens
- raw patch correctness vs compiled patch correctness
- raw test pass rate vs compiled test pass rate
- files touched delta

## Matrix runs

Run multiple mode/agent combinations in one pass:

```bash
py -3 tools/external_validation.py \
	--cases external_validation/cases \
	--compare-raw-root external_validation/candidates/raw \
	--compare-compiled-root external_validation/candidates/compiled \
	--modes safe,balanced,max_savings \
	--agents codex,claude-code,copilot \
	--out external_validation/ab_matrix_results.json
```

## Universal prompt cleansing (non-code and code)

For prompt-cleaning coverage beyond coding tasks, run the mixed prompt dataset:

```bash
py -3 tools/run_prompt_cleansing.py \
	--input external_validation/universal_prompts/prompts.jsonl \
	--mode balanced \
	--agent codex \
	--out external_validation/universal_prompts/cleaned_results.json
```

This produces token and status metrics across coding, docs, email, planning, analysis, and brainstorming prompts.
