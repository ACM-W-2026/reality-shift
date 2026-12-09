# Assets pipeline

Synthetic examples live in `fixtures/synthetic/`. Keep actual question packs and forensic inputs outside Git.

Mount a private directory on the backend through `PRIVATE_DATA_DIR`. The next phase will load `sets/A/` and `sets/B/`, each with separate public-question and private-evaluation files plus an asset manifest. Serve validated views and gated assets through FastAPI. Avoid mounting this directory as static content or copying it into frontend or CI build inputs.
