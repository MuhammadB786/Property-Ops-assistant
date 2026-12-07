Search and accuracy tests.

- `hand_tests.yaml` (phase 3): 39 hand-written questions, run with
  `uv run scripts/hand_test.py`. Results in `docs/search.md`.
- `questions.yaml` (phase 4): the 55-question accuracy test set, run with
  `uv run scripts/eval_retrieval.py` and by GitHub Actions on every push.
  The file's header explains every field; results in `docs/search.md`.

To add a question, copy one of the same type, give it a new `id`, and run
`uv run scripts/eval_retrieval.py -v` to see where its section lands.
