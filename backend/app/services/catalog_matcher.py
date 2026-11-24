from difflib import SequenceMatcher
import re

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models.drug_catalog import DrugCatalog
from app.models.medicine import Medicine

try:
    from rapidfuzz import fuzz as _rapidfuzz
except ImportError:  # pragma: no cover - fallback when rapidfuzz is unavailable
    _rapidfuzz = None


_VITAMIN_CODE_RE = re.compile(r"维(?:生素)?([A-Z]\d*)")


def normalize_text(value: str | None) -> str:
    """Normalize whitespace and punctuation for catalog matching."""
    if not value:
        return ""
    cleaned = re.sub(r"[\s\-_()（）【】\[\]·.,，。/]+", "", value.strip())
    return cleaned.upper()


def _vitamins_conflict(q: str, t: str) -> bool:
    """Return True when query and candidate refer to incompatible vitamin letters (e.g. E vs D3)."""
    q_vits = set(_VITAMIN_CODE_RE.findall(q))
    t_vits = set(_VITAMIN_CODE_RE.findall(t))
    if not q_vits or not t_vits:
        return False
    for a in q_vits:
        for b in t_vits:
            if a == b:
                return False
            if len(a) == 1 and b.startswith(a) and b[1:].isdigit():
                return False
            if len(b) == 1 and a.startswith(b) and a[1:].isdigit():
                return False
    return True


def _similarity_score(query: str, target: str) -> float:
    q = normalize_text(query)
    t = normalize_text(target)
    if not q or not t:
        return 0.0
    if q == t:
        return 100.0
    if _vitamins_conflict(q, t):
        return 35.0
    shorter = min(len(q), len(t))
    longer = max(len(q), len(t))
    if shorter <= 2:
        ratio = SequenceMatcher(None, q, t).ratio() * 100.0
        return round(min(ratio, 72.0), 2)
    if q in t or t in q:
        if shorter >= 3:
            return round(85.0 + 14.0 * (shorter / longer), 2)

    if _rapidfuzz is not None:
        wratio = float(_rapidfuzz.WRatio(q, t))
        partial = float(_rapidfuzz.partial_ratio(q, t))
        score = 0.65 * wratio + 0.35 * partial
        return round(min(score, 98.0), 2)

    ratio = SequenceMatcher(None, q, t).ratio() * 100.0
    return round(min(ratio, 98.0), 2)


def _catalog_to_candidate(item: DrugCatalog, score: float, match_type: str) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "aliases": list(item.aliases or []),
        "barcode": item.barcode,
        "approval_number": item.approval_number,
        "category": item.category,
        "target_group": item.target_group,
        "default_unit": item.default_unit,
        "default_open_shelf_days": item.default_open_shelf_days,
        "source": item.source,
        "score": round(score, 2),
        "match_type": match_type,
    }


def match_catalog_candidates(
    db: Session,
    *,
    barcode: str | None = None,
    approval_number: str | None = None,
    query_name: str | None = None,
    top_k: int = 3,
) -> list[dict]:
    """Match DrugCatalog by exact barcode/approval_number first, then fuzzy name/aliases."""
    all_items = list(db.scalars(select(DrugCatalog)).all())
    if not all_items:
        return []

    norm_barcode = barcode.strip() if barcode and barcode.strip() else None
    norm_approval = normalize_text(approval_number)
    norm_query = query_name.strip() if query_name and query_name.strip() else ""

    scored: dict[int, tuple[float, str, DrugCatalog]] = {}

    for item in all_items:
        best_score = 0.0
        best_type = "fuzzy"

        if norm_barcode and item.barcode and item.barcode.strip() == norm_barcode:
            best_score = 100.0
            best_type = "barcode"
        elif (
            norm_approval
            and item.approval_number
            and normalize_text(item.approval_number) == norm_approval
        ):
            best_score = 99.0
            best_type = "approval_number"
        elif norm_query:
            name_score = _similarity_score(norm_query, item.name)
            best_score = name_score
            best_type = "name_exact" if name_score == 100.0 else "name_fuzzy"

            for alias in item.aliases or []:
                alias_score = _similarity_score(norm_query, alias)
                if alias_score > best_score:
                    best_score = alias_score
                    best_type = "alias_exact" if alias_score == 100.0 else "alias_fuzzy"

        if best_score > 0:
            scored[item.id] = (best_score, best_type, item)

    ranked = sorted(
        scored.values(),
        key=lambda entry: (-entry[0], entry[2].id),
    )

    filtered = [entry for entry in ranked if entry[0] >= 40.0]
    if len(filtered) < top_k:
        filtered = [entry for entry in ranked if entry[0] >= 25.0]

    return [
        _catalog_to_candidate(item, score, match_type)
        for score, match_type, item in filtered[:top_k]
    ]


def fetch_external_barcode_info(code: str) -> dict | None:
    """Optional external 69-barcode API fallback when BARCODE_API_URL is configured."""
    base_url = settings.BARCODE_API_URL.strip()
    if not base_url:
        return None

    headers: dict[str, str] = {}
    params: dict[str, str] = {}
    if "{code}" in base_url:
        url = base_url.replace("{code}", code)
    else:
        url = base_url
        params["barcode"] = code

    if settings.BARCODE_API_KEY.strip():
        api_key = settings.BARCODE_API_KEY.strip()
        headers["Authorization"] = f"Bearer {api_key}"
        params["key"] = api_key

    try:
        resp = httpx.get(url, params=params or None, headers=headers or None, timeout=8.0)
        if resp.status_code != 200:
            return None
        payload = resp.json()
    except Exception:
        return None

    data = payload.get("data") if isinstance(payload, dict) and isinstance(payload.get("data"), dict) else payload
    if not isinstance(data, dict):
        return None

    name = data.get("name") or data.get("goodsName") or data.get("title")
    if not name or not isinstance(name, str):
        return None

    return {
        "name": name.strip(),
        "approval_number": data.get("approval_number") or data.get("approvalNumber"),
        "category": data.get("category") or "家庭常备",
        "target_group": data.get("target_group") or "成人通用",
        "default_unit": data.get("default_unit") or data.get("unit") or "盒",
        "default_open_shelf_days": data.get("default_open_shelf_days"),
    }


def lookup_barcode(db: Session, family_id: int, code: str) -> dict:
    """Resolve 69-barcode across Family history -> DrugCatalog -> optional external API cache."""
    clean_code = code.strip()

    # Tier 1: Family existing medicine
    family_med = db.scalar(
        select(Medicine)
        .options(selectinload(Medicine.batches))
        .where(Medicine.family_id == family_id, Medicine.barcode == clean_code)
    )
    if family_med is not None:
        candidates = match_catalog_candidates(
            db,
            barcode=clean_code,
            approval_number=family_med.approval_number,
            query_name=family_med.name,
            top_k=3,
        )
        top_candidate = candidates[0] if candidates else None
        existing_unit = family_med.batches[0].unit if family_med.batches else None
        return {
            "found": True,
            "source": "FAMILY",
            "barcode": clean_code,
            "matched_medicine_id": family_med.id,
            "name": family_med.name,
            "approval_number": family_med.approval_number,
            "category": family_med.category,
            "location": family_med.location,
            "target_group": family_med.target_group,
            "min_stock": family_med.min_stock,
            "default_unit": existing_unit or (top_candidate["default_unit"] if top_candidate else "盒"),
            "default_open_shelf_days": (
                top_candidate["default_open_shelf_days"] if top_candidate else None
            ),
            "candidates": candidates,
        }

    # Tier 2: Local standard DrugCatalog
    catalog_row = db.scalar(select(DrugCatalog).where(DrugCatalog.barcode == clean_code))
    if catalog_row is not None:
        candidates = match_catalog_candidates(
            db,
            barcode=clean_code,
            query_name=catalog_row.name,
            top_k=3,
        )
        return {
            "found": True,
            "source": "CATALOG",
            "barcode": clean_code,
            "matched_medicine_id": None,
            "name": catalog_row.name,
            "approval_number": catalog_row.approval_number,
            "category": catalog_row.category,
            "location": None,
            "target_group": catalog_row.target_group,
            "min_stock": None,
            "default_unit": catalog_row.default_unit,
            "default_open_shelf_days": catalog_row.default_open_shelf_days,
            "candidates": candidates,
        }

    # Tier 3: Optional external barcode API -> cache back as API_CACHE
    external = fetch_external_barcode_info(clean_code)
    if external is not None:
        cached = DrugCatalog(
            barcode=clean_code,
            approval_number=external.get("approval_number"),
            name=external["name"],
            aliases=[],
            category=external.get("category") or "家庭常备",
            target_group=external.get("target_group") or "成人通用",
            default_unit=external.get("default_unit") or "盒",
            default_open_shelf_days=external.get("default_open_shelf_days"),
            source="API_CACHE",
        )
        db.add(cached)
        db.commit()
        db.refresh(cached)

        candidate = _catalog_to_candidate(cached, 100.0, "api_cache")
        return {
            "found": True,
            "source": "API_CACHE",
            "barcode": clean_code,
            "matched_medicine_id": None,
            "name": cached.name,
            "approval_number": cached.approval_number,
            "category": cached.category,
            "location": None,
            "target_group": cached.target_group,
            "min_stock": None,
            "default_unit": cached.default_unit,
            "default_open_shelf_days": cached.default_open_shelf_days,
            "candidates": [candidate],
        }

    return {
        "found": False,
        "source": "NOT_FOUND",
        "barcode": clean_code,
        "matched_medicine_id": None,
        "name": None,
        "approval_number": None,
        "category": None,
        "location": None,
        "target_group": None,
        "min_stock": None,
        "default_unit": None,
        "default_open_shelf_days": None,
        "candidates": [],
    }
