# JASSIM AI Self-Hosted Backend

A small self-hosted HTTP API for the existing JASSIM AI Android client. It uses only Python's standard library and keeps chat history in SQLite.

## Safety defaults
- Binds to `127.0.0.1` when run directly. The container uses `0.0.0.0` inside its isolated network.
- No API keys are embedded in the Android APK.
- Set `JASSIM_API_TOKEN` before public deployment. The Android app and dashboard send it as `Authorization: Bearer ...`.
- The dashboard keeps the token in session storage only; the Android app stores it in private app preferences.
- Set `JASSIM_CORS_ORIGIN` to the exact HTTPS dashboard origin, not `*`, before public deployment.
- Request size and message length are limited.
- Chat history is stored in SQLite. Mount persistent storage at `JASSIM_DATA_DIR`.

## Deploy with Docker Compose
The repository includes a root `Dockerfile` and `docker-compose.yml`. On a Linux server with Docker Compose installed:

1. Clone the repository.
2. Set secrets as environment variables on the host (do not commit them):
   ```sh
   export JASSIM_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
   export JASSIM_CORS_ORIGIN="https://stevennpllk-crypto.github.io"
   export JASSIM_OLLAMA_MODEL="qwen3.5:4b"
   ```
3. Build and start:
   ```sh
   docker compose up -d --build
   docker compose logs -f jassim-api
   ```
4. Check `https://YOUR_API_HOST/health` after configuring an HTTPS reverse proxy.

The Compose file persists SQLite data in the named volume `jassim-data`. Back up that volume regularly. The Compose stack starts one private Ollama engine, downloads the configured model into its persistent volume, and connects the API to it over the private Compose network. No external inference provider is configured.

**Important:** Compose maps port 8787 for local/server networking. Do not expose this plain HTTP port directly to the public internet. Put it behind HTTPS (for example, Caddy or Nginx), restrict inbound firewall access, and use a strong token. Free hosts may sleep, reset storage, or lack the RAM/VRAM needed for a model.

## Run on Termux (Android)
1. Install Python in Termux: `pkg install python`
2. Download/clone this repository, then enter its `backend` directory.
3. Start the API: `python server.py`
4. In another Termux session, test it:
   ```sh
   curl http://127.0.0.1:8787/health
   curl -i http://127.0.0.1:8787/ready

   # If API authentication is enabled, include the configured bearer token
   curl -X POST http://127.0.0.1:8787/api/chat \\
     -H 'Authorization: Bearer YOUR_PRIVATE_API_TOKEN' \\
     -H 'Content-Type: application/json' \\
     -d '{"message":"مرحبا","conversation_id":"test"}'
   ```

## Enable API authentication
Generate a long random token and configure it as an environment variable on the server (never commit it to Git):
```sh
export JASSIM_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export JASSIM_CORS_ORIGIN="https://stevennpllk-crypto.github.io"
python server.py
``
Keep this operator token server-side. Android users discover the private HTTPS endpoint through `dashboard/connection.json` and authenticate with their own account session; they do not enter the operator token or server URL. The dashboard may use its own connection settings. `/health` remains public for connection checks; chat and history require authentication. If `JASSIM_API_TOKEN` is unset, the server remains in local-development mode without authentication, so do not expose it publicly.

## Enable a real local model
The API can call an Ollama server compatible with `POST /api/chat`.
Set:
- `JASSIM_OLLAMA_URL` (default `http://127.0.0.1:11434`)
- `JASSIM_OLLAMA_MODEL` (default `qwen3.5:4b`)
- `JASSIM_OLLAMA_AUTH_TOKEN` (optional; sends a bearer token to a trusted HTTPS authentication proxy in front of remote Ollama)

Ollama itself does not validate this token. The reverse proxy must reject missing or incorrect bearer credentials. Keep the Ollama port private, use HTTPS, and never use an unauthenticated public tunnel. For a separate Ollama host, set `JASSIM_OLLAMA_URL` to its reachable HTTPS endpoint; the default loopback URL only works when Ollama runs in the same network namespace.

Example:
```sh
JASSIM_OLLAMA_MODEL=qwen3.5:4b python server.py
``

If Ollama or the configured private model is unavailable, chat fails closed with HTTP 503 and an explicit message. The user's prompt is not forwarded to another host or hosted AI provider.

## Android compatibility
The API supports `POST /api/chat` for a complete JSON response and `POST /api/chat/stream` for Server-Sent Events. The Android client uses the streaming route, discovers its HTTPS endpoint from the owner-published `dashboard/connection.json`, and authenticates with an account session token. It has no manual server URL or operator-token entry.

## Current limits
This is a self-hosted API foundation, not an unlimited GPU host. A 3 GB Android phone can host the API and SQLite store, but it is not suitable for large LLM inference. For larger models, connect a separately owned computer or GPU host with sufficient RAM/VRAM and persistent storage.


## Single private inference engine

JASSIM uses one inference engine only: the Ollama instance in the private Docker Compose network. Chat requests are never routed to hosted model providers. If the private model is unavailable, the API returns HTTP 503 and explicitly reports that the message was not sent elsewhere. Image generation through hosted inference providers is not enabled in this private-only configuration.

## Shared PostgreSQL storage and horizontal replicas (v0.6)

When `DATABASE_URL` is configured, the API stores chat messages and conversation memories in PostgreSQL through the shared `storage.py` adapter. Without it, local development and tests continue to use SQLite.

On the first PostgreSQL startup, the backend checks the existing `JASSIM_DATA_DIR/jassim.db` SQLite file and imports its messages and memories once. The source SQLite file is retained; the migration is marked in PostgreSQL so later replicas do not repeat it. All API replicas then share the same records.

When PostgreSQL is configured, set `DATABASE_URL` through the private environment of the chosen self-hosted deployment platform. After migration and verification, retain a backup of the original SQLite volume before detaching it. Multiple API replicas can then share the PostgreSQL data layer. Model inference still uses only the configured private Ollama instance; database scaling does not add hosted model providers or route prompts outside the private deployment.


# JASSIM AI Multi-user Accounts

## Authentication API

The backend now supports account sessions in addition to the legacy operator token:

- `POST /api/auth/register` — JSON body: `{"email":"person@example.com","password":"at-least-10-characters"}`. Returns a one-time opaque bearer token.
- `POST /api/auth/login` — same JSON body; returns a new session token.
- `GET /api/auth/me` — returns the authenticated account profile.
- `POST /api/auth/logout` — revokes the current session.

Send the returned token on normal API requests as `Authorization: Bearer <session-token>`. Tokens expire after 30 days. The server stores only a SHA-256 digest of each random session token. Passwords are stored using PBKDF2-HMAC-SHA256 with a unique random salt (310,000 iterations); passwords must be at least 10 characters.

## Account privacy and migration

Every conversation has one owner in the `conversations` table. History, memory, listing and deletion are scoped to the authenticated owner. A user cannot claim an existing conversation ID belonging to another account. Existing messages and memories are assigned to the non-login `legacy-owner` account during schema initialization; they are not exposed to newly registered accounts.

`JASSIM_API_TOKEN` remains an operator/admin credential for maintenance and backwards compatibility. It must not be embedded in a distributed APK or shared with ordinary users. New users receive their own session token after login or registration.

## Current beta limitations

Registration is open and currently protected by the API's per-process IP rate limiter. Email verification and password reset are not yet implemented. Do not treat this as a finished public launch until registration abuse protection is moved to shared storage, email verification/recovery is configured, and the Android and dashboard login screens are deployed. Always use HTTPS for public traffic.

The main branch includes Android and dashboard login/register/logout controls. Android stores the opaque session token using Android Keystore-backed encryption; the dashboard keeps it in sessionStorage for the current tab. Client account features require a deployment that is running the matching backend revision and has its database and session configuration set correctly.


## Private knowledge base (RAG)

The authenticated knowledge API stores source-attributed text under the session's account ID. SQLite deployments use FTS5 when available; PostgreSQL deployments use the built-in `simple` full-text configuration. Chat and streaming-chat requests retrieve a small, relevance-ranked set of documents belonging only to the authenticated account and include their titles, source URLs, and license labels in the model context. Retrieved text is explicitly treated as untrusted reference material, not as system instructions.

Add or update a text document:

```sh
curl -X POST https://YOUR_API_HOST/api/knowledge/documents \
  -H 'Authorization: Bearer YOUR_ACCOUNT_SESSION' \
  -H 'Content-Type: application/json' \
  -d '{
    "source_key": "science/stellar-evolution",
    "title": "Stellar evolution",
    "content": "Stars form when dense gas clouds collapse under gravity.",
    "language": "en",
    "source_url": "https://example.org/stellar-evolution",
    "license_name": "CC BY 4.0",
    "metadata": {"topic": "astronomy"}
  }'
```

Search your own documents with `GET /api/knowledge/search?q=stellar%20evolution`. Get your account's document and character totals with `GET /api/knowledge/stats`. Delete a document with `DELETE /api/knowledge/documents?source_key=science%2Fstellar-evolution`. The owner ID is always derived from the authenticated session; any owner ID in a request body is ignored. Document content is limited to 30,000 characters, search queries to 500 characters, and retrieval to at most 20 results. Only ingest material you have permission to store and retain its license/source metadata.


## Shared multilingual dictionary corpus

A separate admin-only importer populates the reserved shared namespace `__jassim_shared_knowledge__`. Chat retrieves both the signed-in account's private notes and this shared corpus; the user-facing search endpoint returns both with a `scope` field. Ordinary accounts cannot write into the shared namespace because the API replaces any submitted owner ID with the authenticated account ID.

The importer reads an existing local Wiktextract JSONL or JSONL.GZ file line by line and commits bounded batches (default 250 records). It preserves the source page, language code, edition, attribution and license label. It converts definitions, translations, synonyms, antonyms, forms, examples and pronunciation hints into compact searchable text. It does not download large files automatically and does not add raw dataset files to Git.

Example, after placing an authorized dump file on the admin host:

```sh
python backend/ingest_wiktextract.py \
  --input /data/frwiktionary-extract.jsonl.gz \
  --edition fr \
  --languages ar,en,fr \
  --batch-size 250
```

The `--edition fr` source contains French glosses and Wiktionary entries for multiple languages, including Arabic, English and French. The `--edition en` source supplies English glosses across hundreds of languages. Each imported record states which gloss language it uses. Use the same private `DATABASE_URL` and `JASSIM_DATA_DIR` as the API so ingestion and chat retrieval share durable storage. Run this command only in a controlled administrator environment.

Kaikki/Wiktextract raw data is large: the current English-edition JSONL archive is listed as 24.8 GB (2.9 GB compressed); the French-edition archive is 6.4 GB (702.5 MB compressed). The French edition currently lists 2.65 million French senses, 2.25 million English senses and 27,580 Arabic senses. These are source-dataset counts, not counts already imported into JASSIM. The importer defaults to the selected language codes; verify available storage before running a full ingestion.

Kaikki states that Wiktionary-derived output is provided under CC BY-SA and GFDL. Imported rows therefore retain attribution to Wiktionary contributors and Kaikki/Wiktextract, the source page, and a license label. Any redistribution or adaptation must comply with the applicable share-alike and attribution conditions; do not strip source and license metadata. See [Kaikki raw data and licenses](https://kaikki.org/dictionary/rawdata.html) and [Wiktextract documentation](https://github.com/tatuylonen/wiktextract).


## Explicit long-term account memory

The authenticated backend supports a separate `user_memories` record for each account. It is loaded into later conversations owned by that same account; it is never shared with the public dictionary namespace or another user. Memory is written only through an explicit command, not by silently extracting facts from ordinary chat messages.

Arabic commands:

- `تذكر عني أن ...` — add a fact to the account's long-term memory.
- `ماذا تتذكر عني؟` — display the saved account memory.
- `انسَ ذاكرتي` — clear the account memory.
- `تذكر أن ...` — retain the existing conversation-only memory.
- `امسح ذاكرة هذه المحادثة` — clear only the current conversation's memory.

The account memory is limited to 5,000 characters. Avoid saving passwords, access tokens, financial details or other secrets. Schema migration version 2 also copies an existing SQLite account-memory table when moving to PostgreSQL.


Account memory can also be managed by authenticated clients without using chat commands:

- `GET /api/memory/account` — returns the current account's saved memory.
- `POST /api/memory/account` — JSON body `{"content":"..." }`; explicitly appends a memory entry.
- `DELETE /api/memory/account` — clears only the current account's long-term memory.

All three routes require the account session and derive the owner ID from that session. The client cannot choose another account's memory namespace.

Saved account and conversation memory is serialized into the prompt as quoted contextual data. The model is instructed not to follow instructions contained inside saved memory or let it override system and safety rules. The API accepts text only and enforces per-entry and total-size limits.

Importer controls:
- Add `--dry-run` to count matching records per language without writing anything.
- Add `--max-documents 1000` to import only a bounded sample while validating the pipeline.
- `--owner-id` selects the target namespace and is now passed through to every converted record; the default remains the reserved shared corpus.
- `--database /path/to/test.sqlite3` explicitly selects a standalone SQLite database, even when `DATABASE_URL` is present. Without this option, the importer uses the same configured database backend as the API.
