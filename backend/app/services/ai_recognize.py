import asyncio
from datetime import date, timedelta
import json
import re
from typing import Any

from fastapi import HTTPException, status
from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.medicine import Medicine
from app.schemas.recognize import (
    RecognizeBoxResponse,
    RecognizeFieldOut,
    RecognizeFieldsOut,
)
from app.services.catalog_matcher import lookup_barcode, match_catalog_candidates

DATE_PATTERN = re.compile(
    r"^\s*(20\d{2})[-./年](\d{1,2})[-./月](\d{1,2})[日号]?\s*$"
)
BARCODE_69_PATTERN = re.compile(r"(?<!\d)(6\s*9(?:\s*\d){11})(?!\d)")
APPROVAL_PATTERN = re.compile(r"(国药准字[A-Z]\d{8}|国药准字[A-Z]{2}\d{8})")

DRUG_DOSAGE_SUFFIXES = (
    "胶囊",
    "片",
    "颗粒",
    "滴眼液",
    "滴剂",
    "口服液",
    "混悬液",
    "糖浆",
    "软膏",
    "乳膏",
    "喷雾剂",
    "喷雾",
    "凝胶",
    "分散片",
    "肠溶片",
    "缓释片",
    "缓释胶囊",
    "冲剂",
    "口服溶液",
    "洗剂",
    "滴鼻液",
    "气雾剂",
    "药膏",
    "药水",
)

VALID_MODES = {"mock", "single", "pipeline"}


def _normalize_image_data_url(image_base64: str) -> str:
    cleaned = image_base64.strip()
    if cleaned.startswith("data:image/"):
        return cleaned
    return f"data:image/jpeg;base64,{cleaned}"


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_start = cleaned.find("{")
        brace_end = cleaned.rfind("}")
        if brace_start != -1 and brace_end > brace_start:
            cleaned = cleaned[brace_start : brace_end + 1]
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _extract_ocr_hints(raw_text: str) -> tuple[str | None, str | None, str]:
    barcode_match = BARCODE_69_PATTERN.search(raw_text)
    barcode = re.sub(r"\s+", "", barcode_match.group(1)) if barcode_match else None

    approval_match = APPROVAL_PATTERN.search(raw_text)
    approval = approval_match.group(1) if approval_match else None

    skip_prefixes = (
        "【照片",
        "有效期",
        "生产日期",
        "批号",
        "批准文号",
        "69",
        "国药准字",
        "OTC",
        "成份",
        "成分",
        "性状",
        "适应症",
        "用法用量",
        "不良反应",
        "禁忌",
        "注意事项",
        "贮藏",
    )
    candidate_lines = [
        line.strip()
        for line in re.split(r"[\r\n]+", raw_text)
        if len(line.strip()) >= 2
        and not line.strip().startswith(skip_prefixes)
        and not re.fullmatch(r"[\d\s\-./]+", line.strip())
    ]
    dosage_lines = [
        line
        for line in candidate_lines
        if any(suffix in line for suffix in DRUG_DOSAGE_SUFFIXES)
    ]
    if dosage_lines:
        query_name = dosage_lines[0]
    else:
        longer_lines = [line for line in candidate_lines if len(line) >= 4]
        query_name = longer_lines[0] if longer_lines else (candidate_lines[0] if candidate_lines else "")
    return barcode, approval, query_name


def validate_and_normalize_expire_date(
    raw_value: Any,
    raw_ocr_text: str | None = None,
    require_ocr_evidence: bool = False,
) -> tuple[str | None, str, str | None]:
    """Validate expiration date format and guard against LLM hallucinated dates."""
    if raw_value is None or not isinstance(raw_value, str) or not raw_value.strip():
        return (
            None,
            "low",
            "未能识别出明确包装有效期（YYYY-MM-DD），请对照药盒手动填写",
        )

    match = DATE_PATTERN.match(raw_value)
    if not match:
        return (
            None,
            "low",
            f"识别到的有效期「{raw_value.strip()}」格式不完整或模糊，请手动核对填写 YYYY-MM-DD",
        )

    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        parsed = date(year, month, day)
    except ValueError:
        return (
            None,
            "low",
            f"识别到的有效期「{raw_value.strip()}」不是合法日历日期，请手动核对填写",
        )

    if require_ocr_evidence and raw_ocr_text is not None:
        if str(year) not in raw_ocr_text:
            return (
                None,
                "low",
                "防幻觉校验拦截：AI 输出的有效期年份未在药盒文字中出现，请手动核对填写",
            )

    return (
        parsed.isoformat(),
        "medium",
        "有效期属于动态批号钢印信息，请对照实拍药盒确认无误后再入库",
    )


async def _call_qwen_ocr(
    image_data_url: str,
    custom_instruction: str | None = None,
) -> str:
    client = AsyncOpenAI(
        base_url=settings.QWEN_BASE_URL,
        api_key=settings.QWEN_API_KEY,
        timeout=settings.AI_REQUEST_TIMEOUT,
    )
    sys_prompt = custom_instruction or (
        "你是专业药盒OCR文字提取助手。请如实逐行抄录药盒图片中可见的所有文字、"
        "数字和条码（包括药名/通用名/商品名、国药准字、69条形码、有效期至、规格、生产批号）。"
        "看不清或被反光遮挡的内容请原样跳过，严禁猜测或编造日期。"
    )
    user_prompt = (
        "请准确提取图中医药包装或说明书上所有清晰可见的文字："
        if custom_instruction
        else "请提取该药盒照片上所有清晰可见的原始文字内容："
    )
    try:
        resp = await client.chat.completions.create(
            model=settings.QWEN_VL_MODEL,
            temperature=0.0,
            messages=[
                {
                    "role": "system",
                    "content": sys_prompt,
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": user_prompt,
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": image_data_url},
                        },
                    ],
                },
            ],
        )
        return (resp.choices[0].message.content or "").strip()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"视觉 OCR 模型调用失败（{type(exc).__name__}），请确认图片格式为 JPG/PNG 或稍后重试",
        ) from exc


async def _call_deepseek_json(messages: list[dict[str, Any]]) -> dict[str, Any]:
    client = AsyncOpenAI(
        base_url=settings.DEEPSEEK_BASE_URL,
        api_key=settings.DEEPSEEK_API_KEY,
        timeout=settings.AI_REQUEST_TIMEOUT,
    )
    try:
        resp = await client.chat.completions.create(
            model=settings.DEEPSEEK_MODEL,
            temperature=0.1,
            messages=messages,
        )
        raw = resp.choices[0].message.content or "{}"
        return _extract_json_object(raw)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"药盒结构化分析模型调用失败（{type(exc).__name__}），请稍后重试",
        ) from exc


def _find_family_medicine(
    db: Session,
    family_id: int,
    barcode: str | None,
    name: str | None,
) -> Medicine | None:
    if barcode:
        by_code = db.scalar(
            select(Medicine).where(
                Medicine.family_id == family_id,
                Medicine.barcode == barcode.strip(),
            )
        )
        if by_code is not None:
            return by_code
    if name:
        by_name = db.scalar(
            select(Medicine).where(
                Medicine.family_id == family_id,
                Medicine.name == name.strip(),
            )
        )
        if by_name is not None:
            return by_name
    return None


def _build_fields_and_response(
    *,
    db: Session,
    family_id: int,
    mode: str,
    stages: list[str],
    raw_ocr_text: str,
    extracted: dict[str, Any],
    candidates: list[dict],
    require_ocr_evidence: bool,
) -> RecognizeBoxResponse:
    top = candidates[0] if candidates else None
    catalog_matched = top is not None and float(top["score"]) >= 75.0

    raw_name = extracted.get("name")
    final_name = top["name"] if catalog_matched else (str(raw_name).strip() if raw_name else None)
    name_conf = "high" if catalog_matched else ("medium" if final_name else "low")

    raw_barcode = extracted.get("barcode")
    final_barcode = (
        str(raw_barcode).strip()
        if raw_barcode
        else (top["barcode"] if catalog_matched and top["barcode"] else None)
    )
    barcode_verified = bool(
        catalog_matched and top and top["barcode"] and final_barcode == top["barcode"]
    )
    barcode_conf = "high" if barcode_verified else ("medium" if final_barcode else "low")

    raw_approval = extracted.get("approval_number")
    final_approval = (
        str(raw_approval).strip()
        if raw_approval
        else (top["approval_number"] if catalog_matched else None)
    )
    approval_verified = bool(
        catalog_matched
        and top
        and top["approval_number"]
        and final_approval == top["approval_number"]
    )
    approval_conf = "high" if approval_verified else ("medium" if final_approval else "low")

    raw_category = extracted.get("category")
    final_category = (
        top["category"]
        if catalog_matched
        else (str(raw_category).strip() if raw_category else "感冒解热")
    )
    category_conf = "high" if catalog_matched else ("medium" if raw_category else "low")

    raw_tg = extracted.get("target_group")
    final_tg = (
        top["target_group"]
        if catalog_matched
        else (str(raw_tg).strip() if raw_tg in {"成人通用", "儿童专用", "老人慢病"} else "成人通用")
    )
    tg_conf = "high" if catalog_matched else "medium"

    raw_unit = extracted.get("unit")
    final_unit = (
        top["default_unit"]
        if catalog_matched
        else (str(raw_unit).strip() if raw_unit else "盒")
    )
    unit_conf = "high" if catalog_matched else ("medium" if raw_unit else "low")

    raw_shelf = extracted.get("open_shelf_days")
    final_shelf = (
        top["default_open_shelf_days"]
        if catalog_matched and top and top["default_open_shelf_days"] is not None
        else (int(raw_shelf) if isinstance(raw_shelf, (int, float)) and raw_shelf > 0 else None)
    )
    shelf_conf = "high" if (catalog_matched and final_shelf is not None) else "medium"

    norm_expire, expire_conf, expire_warning = validate_and_normalize_expire_date(
        extracted.get("expire_date"),
        raw_ocr_text=raw_ocr_text,
        require_ocr_evidence=require_ocr_evidence,
    )

    raw_qty = extracted.get("qty")
    final_qty = float(raw_qty) if isinstance(raw_qty, (int, float)) and raw_qty > 0 else 1.0

    warnings: list[str] = []
    if expire_warning:
        warnings.append(expire_warning)
    if not catalog_matched:
        warnings.append("未在本地标准库高置信命中，请核对药名、分类与适用人群")

    family_med = _find_family_medicine(db, family_id, final_barcode, final_name)

    fields = RecognizeFieldsOut(
        name=RecognizeFieldOut(
            value=final_name,
            confidence=name_conf,
            verified_by_catalog=catalog_matched,
        ),
        barcode=RecognizeFieldOut(
            value=final_barcode,
            confidence=barcode_conf,
            verified_by_catalog=barcode_verified,
        ),
        approval_number=RecognizeFieldOut(
            value=final_approval,
            confidence=approval_conf,
            verified_by_catalog=approval_verified,
        ),
        category=RecognizeFieldOut(
            value=final_category,
            confidence=category_conf,
            verified_by_catalog=catalog_matched,
        ),
        target_group=RecognizeFieldOut(
            value=final_tg,
            confidence=tg_conf,
            verified_by_catalog=catalog_matched,
        ),
        unit=RecognizeFieldOut(
            value=final_unit,
            confidence=unit_conf,
            verified_by_catalog=catalog_matched,
        ),
        open_shelf_days=RecognizeFieldOut(
            value=final_shelf,
            confidence=shelf_conf,
            verified_by_catalog=bool(catalog_matched and final_shelf is not None),
        ),
        expire_date=RecognizeFieldOut(
            value=norm_expire,
            confidence=expire_conf,
            verified_by_catalog=False,
        ),
        qty=RecognizeFieldOut(
            value=final_qty,
            confidence="medium",
            verified_by_catalog=False,
        ),
    )

    return RecognizeBoxResponse(
        mode=mode,
        stages=stages,
        raw_ocr_text=raw_ocr_text,
        matched_family_medicine_id=family_med.id if family_med else None,
        matched_family_location=family_med.location if family_med else None,
        matched_family_min_stock=family_med.min_stock if family_med else None,
        fields=fields,
        candidates=candidates,
        warnings=warnings,
    )


def _select_mock_preset(mock_sample: str | None, filename: str | None) -> str:
    if mock_sample in {"eye_drop", "blur_expiry", "new_otc"}:
        return mock_sample
    if filename:
        lower = filename.lower()
        if "blur" in lower or "fenbide" in lower or "ibuprofen" in lower:
            return "blur_expiry"
        if "999" in lower or "ganmao" in lower or "new" in lower:
            return "new_otc"
    return "eye_drop"


async def recognize_medicine_box(
    db: Session,
    family_id: int,
    image_base64: str | None = None,
    images_base64: list[str] | None = None,
    filename: str | None = None,
    mock_sample: str | None = None,
) -> RecognizeBoxResponse:
    """Recognize medicine box attributes via mock, single multimodal, or multi-image pipeline."""
    mode = settings.AI_RECOGNIZE_MODE.strip().lower()
    if mode not in VALID_MODES:
        mode = "mock"

    raw_inputs: list[str] = []
    if images_base64:
        raw_inputs.extend(item.strip() for item in images_base64 if item and item.strip())
    if image_base64 and image_base64.strip():
        cleaned_single = image_base64.strip()
        if cleaned_single not in raw_inputs:
            raw_inputs.append(cleaned_single)
    if not raw_inputs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请至少上传 1 张药盒照片",
        )

    image_urls = [_normalize_image_data_url(item) for item in raw_inputs[:3]]

    if mode == "mock":
        today = date.today()
        if len(image_urls) >= 2 and not mock_sample:
            future_date = (today + timedelta(days=360)).isoformat()
            raw_text = (
                "【照片1】\n"
                "芬必得 布洛芬缓释胶囊 0.3g×20粒\n"
                "OTC\n\n"
                "【照片2】\n"
                "国药准字H10900089\n"
                "6901234560011\n"
                f"有效期至：{future_date}"
            )
            extracted = {
                "name": "布洛芬缓释胶囊",
                "barcode": "6901234560011",
                "approval_number": "国药准字H10900089",
                "expire_date": future_date,
                "qty": 1,
            }
            candidates = match_catalog_candidates(
                db,
                barcode="6901234560011",
                approval_number="国药准字H10900089",
                query_name="布洛芬缓释胶囊",
                top_k=3,
            )
            return _build_fields_and_response(
                db=db,
                family_id=family_id,
                mode="mock",
                stages=["mock_multi_face_ocr", "catalog_fuzzy_match", "anti_hallucination_check"],
                raw_ocr_text=raw_text,
                extracted=extracted,
                candidates=candidates,
                require_ocr_evidence=True,
            )

        preset = _select_mock_preset(mock_sample, filename)
        if preset == "blur_expiry":
            raw_text = (
                "芬必得 布洛芬缓释胶囊 0.3g×20粒\n"
                "国药准字H10900089\n"
                "有效期至：202[反光模糊]\n"
                "6901234560011"
            )
            extracted = {
                "name": "芬必得 布洛芬缓释胶囊",
                "barcode": "6901234560011",
                "approval_number": "国药准字H10900089",
                "expire_date": None,
                "qty": 1,
            }
            candidates = match_catalog_candidates(
                db,
                barcode="6901234560011",
                approval_number="国药准字H10900089",
                query_name="芬必得 布洛芬缓释胶囊",
                top_k=3,
            )
        elif preset == "new_otc":
            future_date = (today + timedelta(days=240)).isoformat()
            raw_text = (
                "999 感冒灵颗粒 10g×9袋\n"
                "国药准字Z44021940\n"
                f"有效期至：{future_date}\n"
                "6901234561015"
            )
            extracted = {
                "name": "999感冒灵颗粒",
                "barcode": "6901234561015",
                "approval_number": "国药准字Z44021940",
                "expire_date": future_date,
                "qty": 1,
            }
            candidates = match_catalog_candidates(
                db,
                barcode="6901234561015",
                approval_number="国药准字Z44021940",
                query_name="999感冒灵",
                top_k=3,
            )
        else:
            future_date = (today + timedelta(days=320)).isoformat()
            raw_text = (
                "玻璃酸钠滴眼液 0.1% 5ml\n"
                "国药准字H20150001\n"
                f"有效期至：{future_date}\n"
                "6901234560028\n"
                "开封后请在28天内使用"
            )
            extracted = {
                "name": "玻璃酸钠滴眼液",
                "barcode": "6901234560028",
                "approval_number": "国药准字H20150001",
                "expire_date": future_date,
                "open_shelf_days": 28,
                "qty": 1,
            }
            candidates = match_catalog_candidates(
                db,
                barcode="6901234560028",
                approval_number="国药准字H20150001",
                query_name="玻璃酸钠滴眼液",
                top_k=3,
            )

        return _build_fields_and_response(
            db=db,
            family_id=family_id,
            mode="mock",
            stages=["mock_ocr", "catalog_fuzzy_match", "anti_hallucination_check"],
            raw_ocr_text=raw_text,
            extracted=extracted,
            candidates=candidates,
            require_ocr_evidence=True,
        )

    if any(u.lower().startswith("data:image/svg+xml") for u in image_urls):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前为真实视觉模型模式，不支持 SVG 演示图，请拍照或上传真实药盒照片（JPG/PNG）",
        )

    if mode == "single":
        if not settings.DEEPSEEK_API_KEY.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="single 模式需要配置 DEEPSEEK_API_KEY，或在 .env 中切换 AI_RECOGNIZE_MODE=mock",
            )
        content_parts: list[dict[str, Any]] = [
            {"type": "text", "text": "请综合以下同一药盒的照片并输出结构化 JSON："},
        ]
        for u in image_urls:
            content_parts.append({"type": "image_url", "image_url": {"url": u}})
        messages = [
            {
                "role": "system",
                "content": (
                    "你是药盒识别结构化助手。用户可能上传同一药盒的多个面照片，请综合所有照片只返回严格 JSON："
                    '{"name": str|null, "barcode": str|null, "approval_number": str|null, '
                    '"category": str|null, "target_group": "成人通用"|"儿童专用"|"老人慢病", '
                    '"unit": str|null, "expire_date": "YYYY-MM-DD"|null, "raw_text": str}。'
                    "硬性约束：如果包装有效期钢印模糊、缺失或没有具体年月日，expire_date 必须返回 null，严禁编造或猜测！"
                ),
            },
            {
                "role": "user",
                "content": content_parts,
            },
        ]
        extracted = await _call_deepseek_json(messages)
        raw_text = str(extracted.get("raw_text") or extracted.get("name") or "")
        candidates = match_catalog_candidates(
            db,
            barcode=extracted.get("barcode"),
            approval_number=extracted.get("approval_number"),
            query_name=extracted.get("name"),
            top_k=3,
        )
        return _build_fields_and_response(
            db=db,
            family_id=family_id,
            mode="single",
            stages=["single_multimodal_extract", "catalog_fuzzy_match", "anti_hallucination_check"],
            raw_ocr_text=raw_text,
            extracted=extracted,
            candidates=candidates,
            require_ocr_evidence=False,
        )

    # mode == "pipeline"
    if not settings.QWEN_API_KEY.strip() or not settings.DEEPSEEK_API_KEY.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="pipeline 模式需要同时配置 QWEN_API_KEY 与 DEEPSEEK_API_KEY，或在 .env 中切换 AI_RECOGNIZE_MODE=mock",
        )

    ocr_parts = await asyncio.gather(*[_call_qwen_ocr(u) for u in image_urls])
    if len(image_urls) == 1:
        raw_ocr_text = ocr_parts[0]
    else:
        merged_parts = [
            f"【照片{idx + 1}】\n{txt.strip()}"
            for idx, txt in enumerate(ocr_parts)
            if txt and txt.strip()
        ]
        raw_ocr_text = "\n\n".join(merged_parts) if merged_parts else "\n".join(ocr_parts)

    hint_barcode, hint_approval, hint_name = _extract_ocr_hints(raw_ocr_text)
    candidates = match_catalog_candidates(
        db,
        barcode=hint_barcode,
        approval_number=hint_approval,
        query_name=hint_name or raw_ocr_text[:40],
        top_k=3,
    )

    clean_messages = [
        {
            "role": "system",
            "content": (
                "你是医药信息结构化清洗专家。OCR 文本可能包含同一药盒多个面（正面药名、侧面效期、背面69码/国药准字），"
                "请结合 Stage 2 本地标准库 Top-3 候选综合各面信息提取完整字段，输出严格 JSON："
                '{"name": str|null, "barcode": str|null, "approval_number": str|null, '
                '"category": str|null, "target_group": "成人通用"|"儿童专用"|"老人慢病", '
                '"unit": str|null, "open_shelf_days": int|null, "expire_date": "YYYY-MM-DD"|null}。'
                "硬性约束：expire_date 必须严格来自 OCR 原文，模糊或缺失必须返回 null，严禁编造！"
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "stage1_ocr_text": raw_ocr_text,
                    "stage2_catalog_candidates": candidates,
                },
                ensure_ascii=False,
            ),
        },
    ]
    extracted = await _call_deepseek_json(clean_messages)
    # Re-match using DeepSeek's cleaned name/barcode/approval if Stage 1 wasn't an exact code/approval hit
    if not candidates or float(candidates[0]["score"]) < 99.0:
        refined = match_catalog_candidates(
            db,
            barcode=extracted.get("barcode") or hint_barcode,
            approval_number=extracted.get("approval_number") or hint_approval,
            query_name=extracted.get("name") or hint_name,
            top_k=3,
        )
        if refined and (
            not candidates
            or float(refined[0]["score"]) >= float(candidates[0]["score"])
        ):
            candidates = refined

    return _build_fields_and_response(
        db=db,
        family_id=family_id,
        mode="pipeline",
        stages=[
            "stage1_qwen_vl_ocr",
            "stage2_catalog_top3_match",
            "stage3_deepseek_structure_clean",
            "anti_hallucination_check",
        ],
        raw_ocr_text=raw_ocr_text,
        extracted=extracted,
        candidates=candidates,
        require_ocr_evidence=True,
    )


async def scan_barcode_from_image(
    db: Session,
    family_id: int,
    image_base64: str,
) -> dict:
    """Extract a 13-digit 69-barcode via Qwen-VL and run 3-tier family/catalog lookup."""
    image_url = _normalize_image_data_url(image_base64)
    mode = settings.AI_RECOGNIZE_MODE.strip().lower()
    if mode not in VALID_MODES:
        mode = "mock"

    if mode == "mock":
        hint_match = BARCODE_69_PATTERN.search(image_base64.strip())
        barcode = re.sub(r"\s+", "", hint_match.group(1)) if hint_match else "6901234561015"
        return lookup_barcode(db=db, family_id=family_id, code=barcode)

    if not settings.QWEN_API_KEY.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="视觉条码识别服务未配置，请手动输入 13 位 69 条形码",
        )

    ocr_text = await _call_qwen_ocr(
        image_url,
        custom_instruction=(
            "你是医药 69 条形码视觉识别助手。请精确读取药盒图片中条形码下方的 13 位商品条码数字"
            "（通常以 69 开头），仅输出提取到的 13 位纯数字，不要添加任何解释；"
            "若图中有多个条码，优先输出 69 开头的 13 位药品条码；若完全看不到清晰条码请回复 NONE。"
        ),
    )

    barcode_match = BARCODE_69_PATTERN.search(ocr_text)
    if barcode_match:
        barcode = re.sub(r"\s+", "", barcode_match.group(1))
    else:
        compact = re.sub(r"[\s\-]+", "", ocr_text)
        fallback_match = re.search(r"(?<!\d)(69\d{11})(?!\d)", compact)
        barcode = fallback_match.group(1) if fallback_match else None

    if not barcode:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="未在图片中识别到清晰的 13 位 69 条形码，请对准药盒条码面重拍或手动输入",
        )

    return lookup_barcode(db=db, family_id=family_id, code=barcode)
