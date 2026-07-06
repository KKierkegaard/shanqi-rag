# RAGFlow concurrency load test helper

This helper simulates concurrent requests against a local RAGFlow server.
It is intentionally separate from pytest so it will not run during normal test suites.

## Basic usage

Run from the repository root:

```bash
cd /data/ragflow
uv run python tools/concurrency_load_test.py \
  --base-url http://127.0.0.1:9380 \
  --email your_user@example.com \
  --password 'your_password' \
  --scenarios login \
  --total 100 \
  --concurrency 20
```

You can also use environment variables:

```bash
export RAGFLOW_BASE_URL=http://127.0.0.1:9380
export RAGFLOW_EMAIL=your_user@example.com
export RAGFLOW_PASSWORD='your_password'
```

## Scenarios

Docker all-in-one test. This queries active users from the MySQL container and
uses password `123456` for every exported account:

```bash
cd /data/ragflow
bash tools/run_docker_concurrency_tests.sh
```

Increase load with environment variables:

```bash
BASE_URL=http://127.0.0.1 \
ACCOUNT_LIMIT=50 \
LOGIN_TOTAL=200 LOGIN_CONCURRENCY=50 \
QA_TOTAL=50 QA_CONCURRENCY=10 \
DOCGEN_TOTAL=10 DOCGEN_CONCURRENCY=2 \
MIX_TOTAL=100 MIX_CONCURRENCY=20 \
bash tools/run_docker_concurrency_tests.sh
```

Role-based 50-account test. This prepares 25 `department_manager` accounts and
25 regular `user` accounts with password `123456`, then runs login, QA,
document generation, manager file upload/parse, and mixed workloads:

```bash
cd /data/ragflow
bash tools/run_role_concurrency_tests.sh
```

The default role test uses 50 concurrent login requests, and more conservative
concurrency for model-backed QA/docgen/parse calls. Tune it like this:

```bash
LOGIN_TOTAL=50 LOGIN_CONCURRENCY=50 \
QA_TOTAL=50 QA_CONCURRENCY=10 \
DOCGEN_TOTAL=50 DOCGEN_CONCURRENCY=5 \
MANAGER_PARSE_TOTAL=25 MANAGER_PARSE_CONCURRENCY=5 \
MIX_TOTAL=50 MIX_CONCURRENCY=10 \
bash tools/run_role_concurrency_tests.sh
```

Login only:

```bash
uv run python tools/concurrency_load_test.py --scenarios login --total 200 --concurrency 50
```

QA only. If `--dialog-id` is omitted, the script creates a temporary no-knowledge-base dialog first:

```bash
uv run python tools/concurrency_load_test.py \
  --scenarios qa \
  --qa-question 'Summarize this load test in one sentence.' \
  --total 50 \
  --concurrency 10
```

Document generation submission:

```bash
uv run python tools/concurrency_load_test.py \
  --scenarios docgen \
  --doc-type a1 \
  --doc-topic 'Load test product proposal' \
  --total 20 \
  --concurrency 5
```

Mixed workload:

```bash
uv run python tools/concurrency_load_test.py \
  --scenarios login,qa,docgen \
  --mix login=2,qa=6,docgen=1 \
  --total 90 \
  --concurrency 15 \
  --json-output /tmp/ragflow-load-result.json
```

Poll document generation until each task completes or fails:

```bash
uv run python tools/concurrency_load_test.py \
  --scenarios docgen \
  --docgen-poll \
  --docgen-poll-timeout 900 \
  --total 5 \
  --concurrency 2
```

## Document generation protection

The server now protects `/v1/doc_gen/generate` with a bounded queue and worker
pool so document generation cannot spawn unlimited background processes and
starve login/page APIs.

Runtime knobs:

```bash
DOC_GEN_MAX_WORKERS=3              # max simultaneously running document generations
DOC_GEN_QUEUE_LIMIT=100            # global queued task limit
DOC_GEN_PER_USER_LIMIT=2           # max simultaneously running tasks per user
DOC_GEN_PER_USER_QUEUE_LIMIT=10    # max pending+running tasks per user
DOC_GEN_PENDING_TASK_TIMEOUT_SECONDS=86400
DOC_GEN_STALE_TASK_TIMEOUT_SECONDS=180
```

Queue status is available at:

```text
GET /v1/doc_gen/queue
```

## Multiple accounts

Use a CSV file:

```csv
email,password
user1@example.com,password1
user2@example.com,password2
```

Then run:

```bash
uv run python tools/concurrency_load_test.py --accounts-file accounts.csv --scenarios qa --total 100 --concurrency 20
```

JSON is also supported:

```json
[
  {"email": "user1@example.com", "password": "password1"},
  {"email": "user2@example.com", "password": "password2"}
]
```

## Notes

- Passwords are encrypted with the same RSA/base64 helper used by the project before calling `/v1/user/login`.
- QA uses `/v1/dialog/set`, `/v1/conversation/set`, and `/v1/conversation/completion`.
- Document generation uses `/v1/doc_gen/generate`; without `--docgen-poll`, latency is task submission latency, not final document completion latency.
- Use conservative concurrency first on a real model-backed server, then increase gradually.
