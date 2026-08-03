# Local demo FAQ

## Can I skip Postgres?
Yes. Set `DATABASE_URL=sqlite:///./dev.db` for a quick local run.

## Do I need Redis?
No. `QUEUE_BACKEND=inline` is enough for demos. Use Redis when you want a separate worker.

## What if Ollama is down?
The API falls back to a deterministic mock client so the portfolio walkthrough still works.
