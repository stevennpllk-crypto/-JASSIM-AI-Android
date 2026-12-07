"""Streaming importer for Kaikki/Wiktextract JSONL dumps.

Run from the repository root:
  python backend/ingest_wiktextract.py --input /path/to/kaikki.jsonl.gz

The default target is JASSIM's shared reference corpus. Run this only as an
administrator on a controlled host with the same DATABASE_URL/JASSIM_DATA_DIR
as the JASSIM API. The importer never downloads a dataset by itself.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
from collections import Counter
from itertools import islice
from pathlib import Path
from urllib.parse import quote

import storage
from knowledge import KnowledgeStore, SHARED_KNOWLEDGE_OWNER

MAX_FIELD_ITEMS = 20
MAX_TEXT_FIELD = 500
LICENSE_LABEL = "CC BY-SA 4.0 / GFDL (Wiktionary-derived)"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"


def _text(value, limit=MAX_TEXT_FIELD):
    if isinstance(value, str):
        return value.strip()[:limit]
    if isinstance(value, dict):
        for key in ("text", "value", "word", "form"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()[:limit]
    return ""


def _strings(values, limit=MAX_FIELD_ITEMS):
    result = []
    if not isinstance(values, list):
        return result
    for value in values:
        text = _text(value)
        if text and text not in result:
            result.append(text)
        if len(result) >= limit:
            break
    return result


def _sense_data(record):
    glosses, examples = [], []
    senses = record.get("senses", [])
    if not isinstance(senses, list):
        return glosses, examples
    for sense in senses:
        if not isinstance(sense, dict):
            continue
        for item in _strings(sense.get("glosses", []), 8):
            if item not in glosses:
                glosses.append(item)
        for example in sense.get("examples", [])[:3] if isinstance(sense.get("examples"), list) else []:
            if isinstance(example, dict):
                text = _text(example.get("text") or example.get("example"))
                if text and text not in examples:
                    examples.append(text)
        if len(glosses) >= 40:
            break
    if not glosses:
        glosses = _strings(record.get("definitions", []), 40)
    return glosses[:40], examples[:20]


def _translations(record):
    items = record.get("translations", [])
    out = []
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        word = _text(item.get("word") or item.get("translation"))
        language = _text(item.get("lang") or item.get("language") or item.get("code"), 80)
        if word:
            value = f"{word} ({language})" if language else word
            if value not in out:
                out.append(value)
        if len(out) >= MAX_FIELD_ITEMS:
            break
    return out


def record_to_document(record, edition="en", languages=("ar", "en", "fr"),
                       owner_id=SHARED_KNOWLEDGE_OWNER):
    if not isinstance(record, dict):
        return None
    word = _text(record.get("word"), 300)
    lang = _text(record.get("lang"), 120)
    lang_code = _text(record.get("lang_code"), 24)
    if not word or not lang_code or lang_code not in languages:
        return None
    glosses, examples = _sense_data(record)
    if not glosses:
        return None

    pos = _text(record.get("pos"), 40)
    synonyms = _strings(record.get("synonyms", []), 16)
    antonyms = _strings(record.get("antonyms", []), 16)
    related = _strings(record.get("related", []), 16)
    forms = []
    for form in record.get("forms", [])[:20] if isinstance(record.get("forms"), list) else []:
        form_text = _text(form.get("form") if isinstance(form, dict) else form, 120)
        if form_text and form_text != word and form_text not in forms:
            forms.append(form_text)
    sounds = []
    for sound in record.get("sounds", [])[:8] if isinstance(record.get("sounds"), list) else []:
        if isinstance(sound, dict):
            sound_text = _text(sound.get("ipa") or sound.get("raw") or sound.get("enpr"), 120)
            if sound_text and sound_text not in sounds:
                sounds.append(sound_text)
    translations = _translations(record)

    gloss_language = {"en": "English", "fr": "French"}.get(edition, edition)
    sections = [
        f"Word: {word}",
        f"Language: {lang} [{lang_code}]",
        f"Gloss language: {gloss_language}",
    ]
    if pos:
        sections.append(f"Part of speech: {pos}")
    sections.append("Definitions / glosses:\n" + "\n".join(f"- {x}" for x in glosses))
    if translations:
        sections.append("Translations:\n" + "\n".join(f"- {x}" for x in translations))
    if synonyms:
        sections.append("Synonyms:\n" + ", ".join(synonyms))
    if antonyms:
        sections.append("Antonyms:\n" + ", ".join(antonyms))
    if related:
        sections.append("Related terms:\n" + ", ".join(related))
    if forms:
        sections.append("Forms:\n" + ", ".join(forms))
    if sounds:
        sections.append("Pronunciation: " + ", ".join(sounds))
    if examples:
        sections.append("Examples:\n" + "\n".join(f"- {x}" for x in examples))
    content = "\n\n".join(sections)[:30_000]

    key_seed = f"{edition}|{lang_code}|{word.casefold()}|{pos.casefold()}"
    key_hash = hashlib.sha256(key_seed.encode("utf-8")).hexdigest()[:32]
    source_key = f"kaikki:{edition}:{lang_code}:{key_hash}"
    page = quote(word.replace(" ", "_"), safe="()")
    source_url = f"https://{edition}.wiktionary.org/wiki/{page}"
    return {
        "owner_id": owner_id,
        "source_key": source_key,
        "title": f"{word} — {lang}" + (f" ({pos})" if pos else ""),
        "content": content,
        "language": lang_code,
        "source_url": source_url,
        "license_name": LICENSE_LABEL,
        "metadata": {
            "dataset": "Kaikki / Wiktextract",
            "edition": edition,
            "word": word,
            "language_name": lang,
            "language_code": lang_code,
            "gloss_language": gloss_language,
            "part_of_speech": pos,
            "attribution": "Wiktionary contributors; Kaikki / Wiktextract",
            "license_url": LICENSE_URL,
            "changes": "Structured entry converted to bounded plain-text reference.",
        },
    }


def iter_documents(path: Path, edition: str, languages: tuple[str, ...], owner_id=SHARED_KNOWLEDGE_OWNER):
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    malformed = 0
    for line_number, raw in enumerate(opener(path, "rt", encoding="utf-8", errors="replace"), 1):
        if not raw.strip():
            continue
        try:
            record = json.loads(raw)
        except json.JSONDecodeError:
            malformed += 1
            continue
        document = record_to_document(record, edition=edition, languages=languages, owner_id=owner_id)
        if document:
            yield document
        if line_number % 100_000 == 0:
            print(f"Read {line_number:,} lines; malformed so far: {malformed:,}", file=sys.stderr)
    if malformed:
        print(f"Skipped malformed JSONL lines: {malformed:,}", file=sys.stderr)


def create_store(database_path=None):
    """Use an explicitly requested SQLite file, or the API's configured shared DB."""
    if database_path is not None:
        return KnowledgeStore(database_path=database_path, backend="sqlite")
    db = storage.connect()
    try:
        storage.ensure_schema(db)
    finally:
        db.close()
    return KnowledgeStore(
        connection_factory=storage.connect,
        backend=storage.backend_name(),
    )


def main():
    parser = argparse.ArgumentParser(description="Import a local Wiktextract JSONL or JSONL.GZ dump into JASSIM.")
    parser.add_argument("--input", required=True, type=Path, help="Existing local JSONL or JSONL.GZ file; no automatic download.")
    parser.add_argument("--edition", choices=("en", "fr"), default="en", help="Wiktionary edition used as the source of the dump.")
    parser.add_argument("--languages", default="ar,en,fr", help="Comma-separated language codes to retain.")
    parser.add_argument("--batch-size", type=int, default=250, help="Rows per database transaction (1..1000).")
    parser.add_argument("--max-documents", type=int, default=0, help="Optional cap for a controlled sample; 0 means all matching records.")
    parser.add_argument("--dry-run", action="store_true", help="Scan and count matching records without writing to the database.")
    parser.add_argument("--database", type=Path, default=None, help="Optional SQLite database path; otherwise uses JASSIM_DATA_DIR or DATABASE_URL.")
    parser.add_argument("--owner-id", default=SHARED_KNOWLEDGE_OWNER, help="Admin-only knowledge namespace; default is the shared JASSIM corpus.")
    args = parser.parse_args()

    if not args.input.is_file():
        parser.error(f"Input file does not exist: {args.input}")
    if args.max_documents < 0:
        parser.error("--max-documents cannot be negative")
    languages = tuple(dict.fromkeys(x.strip() for x in args.languages.split(",") if x.strip()))
    if not languages or len(languages) > 20 or any(len(x) > 24 for x in languages):
        parser.error("Provide between 1 and 20 valid language codes.")

    documents = iter_documents(args.input, args.edition, languages, owner_id=args.owner_id)
    if args.max_documents:
        documents = islice(documents, args.max_documents)
    print(f"Reading {args.input} for language codes: {', '.join(languages)}")
    if args.dry_run:
        counts = Counter(document["language"] for document in documents)
        print(json.dumps({
            "dry_run": True,
            "matching_documents": sum(counts.values()),
            "language_counts": dict(counts),
            "database_written": False,
        }, ensure_ascii=False, indent=2))
        return

    store = create_store(args.database)
    print(f"Database backend: {storage.backend_name()}; owner namespace: {args.owner_id}")
    totals = store.ingest(documents, batch_size=args.batch_size)
    print(json.dumps({"result": totals, "stats": store.stats(args.owner_id)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
