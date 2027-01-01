"""Portable input validation. No scraping; no assumptions about missing fields."""
from __future__ import annotations

import csv
import json
import io
import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

COUNTS = ("views", "reach", "follows", "likes", "comments", "shares", "saves", "engaged_views", "profile_visits")
FLOATS = ("duration_seconds", "avg_watch_seconds", "skip_percent", "completion_percent")
DIMENSIONS = ("series", "format", "hook", "cta")
TEXTS = ("title", "experiment", "variant") + DIMENSIONS
REQUIRED = ("platform", "post_id", "published_at", "captured_at")
FIELDS = REQUIRED + TEXTS + COUNTS + FLOATS
ALIASES = {
    "platform": ("platform", "платформа"),
    "post_id": ("post_id", "video_id", "reel_id", "id", "ид публикации", "id публикации", "content id"),
    "published_at": ("published_at", "publish_time", "published at", "publication time", "дата публикации"),
    "captured_at": ("captured_at", "snapshot_time", "captured at", "snapshot timestamp", "дата замера"),
    "title": ("title", "caption", "video title", "название"),
    "experiment": ("experiment", "test_id", "эксперимент"),
    "variant": ("variant", "group", "вариант"),
    "series": ("series", "content series", "серия контента", "сериал"),
    "format": ("format", "content format", "формат"),
    "hook": ("hook", "hook type", "тип хука", "хук"),
    "cta": ("cta", "call to action", "призыв к действию"),
    "views": ("views", "video views", "просмотры"),
    "reach": ("reach", "accounts reached", "охват", "охваченные аккаунты"),
    "follows": ("follows", "followers gained", "subscribers gained", "подписки", "новые подписчики"),
    "likes": ("likes", "лайки", "отметки нравится"),
    "comments": ("comments", "комментарии"),
    "shares": ("shares", "пересылки", "поделились"),
    "saves": ("saves", "сохранения"),
    "engaged_views": ("engaged_views", "engaged views"),
    "profile_visits": ("profile_visits", "profile visits", "посещения профиля"),
    "duration_seconds": ("duration_seconds", "duration (s)", "duration seconds", "длительность (с)"),
    "avg_watch_seconds": ("avg_watch_seconds", "average watch time (s)", "average view duration (s)", "среднее время просмотра (с)"),
    "skip_percent": ("skip_percent", "skip rate (%)", "пропуски (%)"),
    "completion_percent": ("completion_percent", "completion rate (%)", "досмотры (%)"),
}
MISSING = {"", "na", "n/a", "null", "none", "-", "—", "н/д"}
MAX_INT = 10 ** 15
MAX_ABS_FLOAT = 10 ** 9


def canonical_name(value: str) -> str:
    return re.sub(r"[\s_]+", " ", value.strip().casefold())


@dataclass(frozen=True)
class Snapshot:
    platform: str
    post_id: str
    published_at: datetime
    captured_at: datetime
    title: str
    experiment: str
    variant: str
    metrics: dict[str, int | float | None]
    dimensions: dict[str, str] = field(default_factory=dict)

    @property
    def key(self) -> tuple[str, str]:
        return self.platform, self.post_id

    @property
    def age(self) -> float:
        return (self.captured_at - self.published_at).total_seconds() / 3600

    def as_dict(self) -> dict[str, Any]:
        return dict(platform=self.platform, post_id=self.post_id,
                    published_at=iso(self.published_at), captured_at=iso(self.captured_at),
                    title=self.title, experiment=self.experiment, variant=self.variant,
                    **{k: self.dimensions.get(k, "") for k in DIMENSIONS}, **self.metrics)


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def is_missing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip().casefold() in MISSING)


def parse_date(value: Any, field: str) -> datetime:
    if is_missing(value) or not isinstance(value, str):
        raise ValueError(f"{field}: timezone-aware ISO 8601 timestamp required")
    try:
        date = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field}: invalid ISO 8601 timestamp") from exc
    if date.tzinfo is None or date.utcoffset() is None:
        raise ValueError(f"{field}: UTC offset required (e.g. +03:00 or Z)")
    try:
        return date.astimezone(timezone.utc)
    except OverflowError as exc:
        raise ValueError(f"{field}: timestamp out of UTC range") from exc


def number(value: Any, name: str, decimal_comma: bool = False) -> int | float | None:
    if is_missing(value):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{name}: boolean is not a metric")
    if isinstance(value, (int, float, Decimal)):
        # JSON numbers can have exponents; use Decimal directly, without formatting
        # a potentially huge exponent into a multi-megabyte string.
        n = Decimal(str(value))
    else:
        s = str(value).strip().replace("\u202f", " ").replace("\xa0", " ")
        if " " in s:
            if not re.fullmatch(r"[+-]?\d{1,3}(?: \d{3})+(?:[.,]\d+)?%?", s):
                raise ValueError(f"{name}: invalid digit grouping")
            s = s.replace(" ", "")
        if s.endswith("%") and name.endswith("_percent"):
            s = s[:-1]
        if decimal_comma:
            if "," in s and "." in s:
                raise ValueError(f"{name}: mixed decimal separators")
            s = s.replace(",", ".")
        if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", s):
            raise ValueError(f"{name}: expected plain nonnegative decimal number")
        try:
            n = Decimal(s)
        except InvalidOperation as exc:
            raise ValueError(f"{name}: expected number") from exc
    if not n.is_finite() or n < 0:
        raise ValueError(f"{name}: expected finite nonnegative number")
    if name in COUNTS:
        if n > MAX_INT or n != n.to_integral_value():
            raise ValueError(f"{name}: expected integer <= {MAX_INT}")
        return int(n)
    if n > MAX_ABS_FLOAT:
        raise ValueError(f"{name}: numeric value too large")
    if name == "duration_seconds" and (n <= 0 or float(n) == 0):
        raise ValueError(f"{name}: duration must be positive")
    if name.endswith("_percent") and n > 100:
        raise ValueError(f"{name}: expected 0–100 percent, not 0–1 fraction")
    result = float(n)
    if n != 0 and result == 0:
        raise ValueError(f"{name}: numeric value too small to represent")
    return result


def select_headers(headers: list[str], mapping: dict[str, str]) -> dict[str, str]:
    if len(set(headers)) != len(headers):
        raise ValueError("Duplicate input headers")
    normalized: dict[str, list[str]] = {}
    for header in headers:
        normalized.setdefault(canonical_name(header), []).append(header)
    fields: dict[str, str] = {}
    for field in FIELDS:
        if field in mapping:
            if mapping[field] not in headers:
                raise ValueError(f"mapped source header {mapping[field]!r} for {field} not found")
            fields[field] = mapping[field]
            continue
        candidates = set()
        for alias in ALIASES[field]:
            candidates.update(normalized.get(canonical_name(alias), []))
        if len(candidates) > 1:
            raise ValueError(f"ambiguous headers for {field}: {', '.join(sorted(candidates))}; use --mapping")
        if candidates:
            fields[field] = next(iter(candidates))
    if len(set(fields.values())) != len(fields):
        raise ValueError("source header mapped to multiple canonical fields")
    missing = [k for k in REQUIRED if k not in fields]
    if missing:
        raise ValueError(f"Required columns absent: {', '.join(missing)}")
    if not any(k in fields for k in COUNTS + FLOATS):
        raise ValueError("No metrics found; use --mapping for vendor-specific headers")
    return fields


def parse_row(raw: dict[str, Any], headers: dict[str, str], comma: bool) -> Snapshot:
    values = {k: raw.get(v) for k, v in headers.items()}
    platform = values.get("platform")
    post_id = values.get("post_id")
    if is_missing(platform) or not isinstance(platform, str):
        raise ValueError("platform: required text")
    if is_missing(post_id) or not isinstance(post_id, (str, int)) or isinstance(post_id, bool):
        raise ValueError("post_id: required text or integer")
    def validate_text(v: str, name: str, limit: int, multiline: bool = False) -> str:
        value = v.strip()
        if len(value) > limit:
            raise ValueError(f"{name}: text longer than {limit} characters")
        try:
            value.encode("utf-8", "strict")
        except UnicodeError as exc:
            raise ValueError(f"{name}: not valid UTF-8 text") from exc
        if any(ord(c)<32 and not (multiline and c in "\n\r\t") for c in value):
            raise ValueError(f"{name}: control characters are not supported")
        return value
    def txt(name):
        v = values.get(name)
        # Literal manually assigned segment labels can intentionally say "none".
        # Only null / empty means unlabeled; do not merge "no CTA" with unknown.
        if name in DIMENSIONS:
            if v is None or (isinstance(v, str) and not v.strip()):
                return ""
        elif is_missing(v):
            return ""
        if not isinstance(v, str):
            raise ValueError(f"{name}: expected text")
        return validate_text(v, name, 4000 if name == "title" else 256, multiline=name=="title")
    published = parse_date(values.get("published_at"), "published_at")
    captured = parse_date(values.get("captured_at"), "captured_at")
    if captured < published:
        raise ValueError("captured_at must not precede published_at")
    experiment, variant = txt("experiment"), txt("variant")
    if bool(experiment) != bool(variant):
        raise ValueError("experiment and variant must both be set, or both blank")
    metrics = {k: number(values.get(k), k, comma) for k in COUNTS + FLOATS}
    if all(v is None for v in metrics.values()):
        raise ValueError("no supplied metrics in this snapshot")
    return Snapshot(validate_text(platform.casefold(),"platform",128), validate_text(str(post_id),"post_id",256), published, captured,
                    txt("title"), experiment, variant, metrics, {k: txt(k) for k in DIMENSIONS})


def unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON field: {key}")
        obj[key] = value
    return obj


def json_decimal(value: str) -> Decimal:
    try:
        return Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("invalid or out-of-range JSON decimal") from exc


def parse_document(text: str, suffix: str, delimiter: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse UTF-8 text in memory. Used by both CLI and local Studio."""
    text = text.removeprefix("\ufeff")
    if suffix.casefold() == ".json":
        obj = json.loads(text, object_pairs_hook=unique_json_object, parse_float=json_decimal,
                         parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"invalid JSON number {x}")))
        if isinstance(obj, dict):
            if obj.get("schema_version", 1) != 1 or isinstance(obj.get("schema_version"), bool):
                raise ValueError("Only schema_version 1 is supported")
            obj = obj.get("snapshots")
        if not isinstance(obj, list) or not all(isinstance(row, dict) for row in obj):
            raise ValueError("JSON: expected an array of snapshot objects or {'snapshots': [...]}")
        headers = list(dict.fromkeys(k for row in obj for k in row))
        return obj, headers
    if suffix.casefold() != ".csv":
        raise ValueError("Input must be .csv or .json")
    f = io.StringIO(text, newline="")
    sample = f.read(8192)
    f.seek(0)
    if delimiter == "auto":
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            sep = dialect.delimiter
        except csv.Error:
            sep = ","
    else:
        sep = {"comma": ",", "semicolon": ";", "tab": "\t"}[delimiter]
    reader = csv.DictReader(f, delimiter=sep, strict=True)
    headers = reader.fieldnames or []
    if len(set(headers)) != len(headers):
        raise ValueError("Duplicate input headers")
    rows = list(reader)
    if any(None in row for row in rows):
        raise ValueError("CSV has unexpected extra columns; check quoting and --delimiter")
    return rows, headers


def load(paths: list[Path], mapping: dict[str, str] | None = None,
         decimal_comma: bool = False, delimiter: str = "auto",
         skip_invalid: bool = False) -> tuple[list[Snapshot], list[str]]:
    """Read files from CLI; Studio calls load_documents without writing input to disk."""
    def documents():
        for path in paths:
            try:
                yield (path.name, path.read_bytes().decode("utf-8-sig"))
            except (UnicodeError, OSError) as exc:
                raise ValueError(f"{path.name}: unable to read UTF-8 input: {exc}") from exc
    return load_documents(documents(), mapping, decimal_comma, delimiter, skip_invalid)


def load_documents(documents, mapping: dict[str, str] | None = None,
                   decimal_comma: bool = False, delimiter: str = "auto",
                   skip_invalid: bool = False, max_rows: int | None = None) -> tuple[list[Snapshot], list[str]]:
    mapping = {} if mapping is None else mapping
    if not isinstance(mapping, dict) or set(mapping) - set(FIELDS) or not all(isinstance(v, str) for v in mapping.values()):
        raise ValueError("mapping must map canonical field names to exact input headers")
    if delimiter not in ("auto", "comma", "semicolon", "tab"):
        raise ValueError("invalid CSV delimiter")
    records: dict[tuple[str, str, datetime], Snapshot] = {}
    identities: dict[tuple[str, str], tuple] = {}
    metadata: dict[tuple[str, str], dict[str, str]] = {}
    errors: list[str] = []
    notices: list[str] = []
    row_count = 0
    for name, content in documents:
        suffix = Path(name).suffix.casefold()
        try:
            rows, headers = parse_document(content, suffix, delimiter)
            row_count += len(rows)
            if max_rows is not None and row_count > max_rows:
                raise ValueError(f"maximum {max_rows:,} input rows in Studio; use CLI for larger files")
            field_headers = select_headers(headers, mapping)
        except (ValueError, OSError, csv.Error, RecursionError) as e:
            raise ValueError(f"{name}: {e}") from e
        for line, row in enumerate(rows, start=2 if suffix == ".csv" else 1):
            try:
                snap = parse_row(row, field_headers, decimal_comma)
                identity = (snap.published_at, snap.experiment, snap.variant)
                key = (*snap.key, snap.captured_at)
                previous = records.get(key)
                if previous is not None and replace(previous, dimensions=snap.dimensions) != snap:
                    raise ValueError("conflicting duplicate snapshot for same platform/id/time")
                if snap.key in identities and identities[snap.key] != identity:
                    raise ValueError("published_at or experiment assignment changed across snapshots")
                existing = metadata.get(snap.key, {})
                for dim, label in snap.dimensions.items():
                    if label and existing.get(dim) and existing[dim] != label:
                        raise ValueError(f"{dim} label changed across snapshots of the same post")
                metadata[snap.key] = {**existing, **{k: v for k, v in snap.dimensions.items() if v}}
                identities[snap.key] = identity
                if previous is not None:
                    notices.append(f"{name}:{line}: duplicate metrics ignored; consistent labels retained")
                    continue
                records[key] = snap
            except ValueError as e:
                errors.append(f"{name}:{line}: {e}")
    if errors and not skip_invalid:
        raise ValueError("Invalid input (use --skip-invalid to explicitly omit bad rows):\n" + "\n".join(errors[:20]) +
                         (f"\n... {len(errors)-20} more" if len(errors) > 20 else ""))
    if not records:
        raise ValueError("No valid snapshots")
    enriched = [replace(s, dimensions={k: metadata[s.key].get(k, "") for k in DIMENSIONS}) for s in records.values()]
    return sorted(enriched, key=lambda s: (*s.key, s.captured_at)), notices + ["SKIPPED " + e for e in errors]
