# RAG baseline evaluation harness

This directory contains the pre-data evaluation scaffold for RAGFlow knowledge
base work. It is intentionally small and retrieval-first:

- `baseline_config.json` freezes the protected retrieval and generation knobs.
- `golden_set.schema.json` defines the golden-set case contract.
- `golden_set.smoke.jsonl` provides a minimal smoke set before real data arrives.
- `fixtures/customer_service_policy.md` is a tiny document that can be uploaded
  manually to a smoke dataset when API-backed retrieval needs to be tested.

## Dry run

Use dry run before any dataset is available. It validates the golden set,
captures protected config, and creates the same report shape that later online
runs will use.

```bash
python tools/rag_baseline_eval.py \
  --config evals/rag_baseline/baseline_config.json \
  --golden-set evals/rag_baseline/golden_set.smoke.jsonl \
  --dry-run
```

The report is written to `reports/eval-baseline-YYYYMMDD-HHMMSS/`.

## Online retrieval baseline

After a dataset exists and the fixture or real documents have been parsed:

```bash
export RAGFLOW_BASE_URL=http://127.0.0.1:9380
export RAGFLOW_API_KEY=your_api_key

python tools/rag_baseline_eval.py \
  --config evals/rag_baseline/baseline_config.json \
  --golden-set evals/rag_baseline/golden_set.smoke.jsonl \
  --dataset-id your_dataset_id
```

The runner calls `/api/v1/retrieval` and writes:

- `config.json`
- `golden_set.jsonl`
- `protected_config.json`
- `config_drift.json`
- `retrieval_results.jsonl`
- `metrics.json`
- `failures.md`
- `baseline_report.md`

## Config protection

The protected config hash is derived from the keys listed in
`protected_config_keys`. To detect accidental drift:

```bash
python tools/rag_baseline_eval.py \
  --config evals/rag_baseline/baseline_config.json \
  --reference-config path/to/previous/config.json \
  --golden-set evals/rag_baseline/golden_set.smoke.jsonl \
  --dry-run \
  --fail-on-gate
```

No embedding model, matching mechanism, reranker, knowledge graph setting, or
prompt/workflow switch should be changed without a new baseline report.
