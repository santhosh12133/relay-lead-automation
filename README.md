# Relay • lead qualification for a services studio

Replay synthetic website and Instagram messages, inspect the CRM and follow each decision from evidence to an approved response. Python 3.11+ and SQLite keep the demo portable. No account or network call is required after installation in local mode.

[Product brief](PRODUCT.md) · [Scoring](RUBRIC.md) · [Evaluation](REPORT.md) · [Prompt pack](prompts.json) · [Reflection](REFLECTION.md)

## Run

~~~sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python evaluate.py
python relay.py < sample.jsonl
~~~

On Windows activate with .venv/Scripts/activate. The CLI accepts one JSON object per line. Replaying the same file against relay.db returns current state with no extra messages. Evaluation creates fresh temporary databases and rewrites REPORT.md, results.json and prompts.json. Read leads.csv for the labels. Use synthetic inputs only.

~~~mermaid
flowchart TD
 I[Instagram DM] --> N[Normalise contacts and event ID]
 W[Web form] --> N
 N --> C{SQLite identity and replay check}
 C -->|Replay| R[Return current state]
 C -->|New event| G{Consent and safety}
 G -->|Stop| O[Suppress contact]
 G -->|Sensitive| H[Human review]
 G -->|Allowed| Q[Extract typed facts]
 Q -->|Invalid| T[Repair and retry]
 T -->|Exhausted| E[Error queue and local fallback]
 E --> H
 Q --> S[Score evidence and persist]
 S -->|Hot| M[Request Meet preferences]
 M -->|Reply| H
 S -->|Warm| F[Ask up to two questions]
 F -->|Reply| N
 S -->|Cold| P[Park]
 S -->|Uncertain| H
 M --> D[Simulated outbox]
 F --> D
 D -->|Failed after retries| H
 C -->|Write failure| B[Retry then disk error queue]
~~~

## Model choices

Local mode uses character TF-IDF with nearest neighbour or multinomial Naive Bayes for service intent, then exact span rules. Set RELAY_MODE to bayes for the second model. Local runs are reproducible offline and do not call an LLM.

For schema-constrained LLM extraction set RELAY_MODE to llm and set LLM_URL to a trusted full chat completions endpoint, LLM_MODEL to a structured-output model ID and LLM_KEY to a secret from your environment. Run the same CLI. No credential belongs in the repository. This sends synthetic message text to that endpoint. The LLM path was tested with simulated responses only. Check the errors table for provider failures.

The versioned system and repair prompts and strict JSON schema are exported from qualify.py. Missing fields require null. Exact span checks reject invented text. The model cannot choose actions. Two retries are allowed before a local estimate with mandatory review. Templates are fixed in relay.py. Pattern checks reduce injection risk but cannot cover every paraphrase.

## Operating assumptions

- Event IDs are unique per channel. Exact email, Indian phone normalization or Instagram sender ID links contacts. No fuzzy name merge. Unlinked identities stay separate. Conflicting aliases are held for review.
- Start New, then Qualifying and Scored. FLOW enforces the normal next states. A fresh reply can start another cycle. The opt-out state is sticky. Scheduling replies go to sales. See the product brief for manual steps.
- Two simulated messages per lead lifetime, no timers and no duplicate template. This conservative cap prevents an unattended loop. A Google Meet request starts scheduling. Calendar confirmation stays manual.
- SQLite stores current personal fields in leads, identities in aliases, masked activity in events, simulated deliveries in messages and retry failures in errors. Inspect with SELECT audit FROM events ORDER BY rowid. Audit stores a digest and length instead of free text, plus field presence, model, version, signals, transitions and action. Protect the database. Hashes alone do not anonymise data.
- CRM and delivery retry three attempts total. A disk queue records failed event hashes for upstream replay. The simulated send is a database insert. Any future external sender must honour the event key. There is no live sending or calendar connection.

## AI assistance

OpenAI Codex generated the implementation, documentation, synthetic examples, tests, evaluation and captioned demo and ran the local checks. The submission uses AI assistance extensively. The performance figures come from executed local tests.

## Demo

[Watch the captioned demo](Relay-demo.mp4) (3 minutes 12 seconds). The recording captures a dashboard rendered from four live local workflow runs. It is silent. To regenerate, install Pillow and FFmpeg with libx264, point FONT_DIR at a directory with OpenSans-Regular.ttf and OpenSans-Bold.ttf and run python demo.py. The output is written one directory above the project. No external accounts are used.
