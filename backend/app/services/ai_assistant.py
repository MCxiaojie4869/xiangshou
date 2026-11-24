from datetime import date, datetime
import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models.health_profile import HealthProfile
from app.models.medicine import Medicine
from app.services.ai_recognize import (
    _call_deepseek_json,
    _call_qwen_ocr,
    _normalize_image_data_url,
)
from app.services.expiry_engine import (
    STATUS_EXPIRED,
    STATUS_SAFE,
    STATUS_SEVERITY,
    STATUS_URGENT,
    STATUS_WARNING,
    compute_expiry_info,
    refresh_batches_status,
)

MEDICAL_DISCLAIMER = (
    "免责声明：箱守及 AI 辅助功能提供的信息仅供家庭药箱整理与健康科普参考，"
    "不构成临床医疗诊断、处方或用药建议；如身体不适、高热不退或症状持续加重，请立即前往正规医院就医。"
)

QTY_EPSILON = 1e-9

DOCTOR_RED_FLAGS = (
    "呼吸困难",
    "胸痛",
    "胸闷",
    "昏迷",
    "抽搐",
    "过敏性休克",
    "喉头水肿",
    "持续高烧",
    "高热不退",
    "40度",
    "便血",
    "呕血",
    "意识模糊",
    "剧烈腹痛",
    "孕妇",
    "新生儿",
)

SYMPTOM_RULES: list[tuple[tuple[str, ...], tuple[str, ...], str]] = [
    (
        ("发烧", "发热", "高烧", "退烧", "头痛", "牙痛", "肌肉痛", "感冒"),
        ("布洛芬", "对乙酰氨基酚", "美林", "泰诺", "感冒", "氨酚", "维C"),
        "退热止痛/感冒常备药，注意同一时间勿叠加多种退热复方成分",
    ),
    (
        ("咳嗽", "咳痰", "咽痛", "嗓子疼", "喉咙", "扁桃体"),
        ("氨溴索", "右美沙芬", "急支", "枇杷", "含片", "西地碘", "金嗓子", "连花清瘟", "阿莫西林"),
        "呼吸止咳及咽喉护理方向药品，若持续咳嗽伴高热请就医排查",
    ),
    (
        ("拉肚子", "腹泻", "肚子疼", "胃痛", "胃胀", "反酸", "恶心", "消化", "拉稀"),
        ("蒙脱石", "奥美拉唑", "铝碳酸镁", "黄连素", "小檗碱", "益生菌", "健胃", "藿香"),
        "肠胃消化类药品；严重脱水、血便或剧烈腹痛请立即就医",
    ),
    (
        ("过敏", "鼻炎", "起疹", "瘙痒", "荨麻疹", "打喷嚏", "眼痒"),
        ("氯雷他定", "西替利嗪", "糠酸莫米松", "炉甘石", "地奈德"),
        "抗过敏/鼻炎外用方向药品；若出现呼吸困难或嘴唇肿胀请急诊就医",
    ),
    (
        ("眼睛", "眼干", "眼涩", "红眼", "结膜炎", "视疲劳"),
        ("滴眼液", "玻璃酸钠", "左氧氟沙星", "红霉素眼膏"),
        "眼科用药请注意查看是否已开封，开封后一般仅 28 天有效",
    ),
    (
        ("烫伤", "划伤", "擦伤", "伤口", "消毒", "红肿", "消炎", "扭伤"),
        ("碘伏", "酒精", "莫匹罗星", "红霉素软膏", "创可贴", "双氯芬酸"),
        "外伤处理请注意勿给酒精过敏成员使用含酒精敷料",
    ),
    (
        ("血压", "降压", "血糖", "糖尿病", "心脏", "心绞痛"),
        ("氨氯地平", "硝苯地平", "缬沙坦", "二甲双胍", "硝酸甘油", "阿司匹林"),
        "慢病常备及急救药务必严格遵医嘱规律服用，急救症状请立即拨打 120",
    ),
]

ACTIVE_INGREDIENT_GROUPS: list[tuple[str, tuple[str, ...], str, str]] = [
    (
        "对乙酰氨基酚成分重复风险",
        ("对乙酰氨基酚", "感冒灵", "氨酚", "酚麻美敏", "酚咖", "泰诺", "白加黑", "快克", "感康", "小儿氨酚"),
        "danger",
        "所选多种药物均可能含有「对乙酰氨基酚」退热成分，同服极易导致超量并引发急性肝损伤，严禁同时服用。",
    ),
    (
        "非甾体抗炎解热镇痛药（NSAIDs）重复风险",
        ("布洛芬", "芬必得", "美林", "阿司匹林", "洛索洛芬", "双氯芬酸", "吲哚美辛", "萘普生"),
        "danger",
        "同时使用多种非甾体抗炎镇痛药不会增强疗效，但会显著增加胃肠道出血与肾脏负担。",
    ),
    (
        "抗组胺成分叠加嗜睡提醒",
        ("氯雷他定", "开瑞坦", "西替利嗪", "扑尔敏", "氯苯那敏", "氨酚黄那敏", "感冒灵"),
        "warning",
        "多种药物均含抗组胺（抗过敏/镇静）成分，联合使用易引发明显嗜睡、乏力与口干，服药期间勿驾驶车辆。",
    ),
]

ALLERGY_CONFLICT_RULES: list[tuple[tuple[str, ...], tuple[str, ...], str]] = [
    (
        ("青霉素",),
        ("阿莫西林", "氨苄", "青霉素", "美洛西林", "阿莫西林克拉维酸"),
        "青霉素类过敏者禁用阿莫西林等青霉素家族药物，存在严重过敏性休克风险！",
    ),
    (
        ("头孢",),
        ("头孢",),
        "头孢类过敏者严禁使用任何头孢菌素类抗菌药物，请由医生更换其他抗菌方案。",
    ),
    (
        ("磺胺",),
        ("磺胺", "复方新诺明", "柳氮磺吡啶"),
        "磺胺类过敏者应严格规避含磺胺结构的口服及外用药物。",
    ),
    (
        ("布洛芬", "解热镇痛", "阿司匹林"),
        ("布洛芬", "芬必得", "美林", "阿司匹林", "双氯芬酸", "洛索洛芬"),
        "该成员对解热镇痛/NSAIDs 类药物存在过敏史，请勿使用布洛芬或阿司匹林类制剂。",
    ),
    (
        ("酒精",),
        ("酒精", "藿香正气水", "十滴水"),
        "该成员酒精过敏，传统藿香正气水与酒精棉片含有乙醇，建议改用无醇型软胶囊或碘伏消毒。",
    ),
]


def _is_live_deepseek_enabled() -> bool:
    return settings.AI_RECOGNIZE_MODE.strip().lower() != "mock" and bool(
        settings.DEEPSEEK_API_KEY.strip()
    )


def _is_live_qwen_enabled() -> bool:
    return (
        settings.AI_RECOGNIZE_MODE.strip().lower() == "pipeline"
        and bool(settings.QWEN_API_KEY.strip())
        and _is_live_deepseek_enabled()
    )


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(x) for x in data if str(x).strip()]
    except Exception:
        pass
    return []


def _summarize_cabinet_inventory(db: Session, family_id: int) -> dict[str, Any]:
    """Load and summarize live family medicines and batch states for grounded AI context."""
    medicines = list(
        db.scalars(
            select(Medicine)
            .options(selectinload(Medicine.batches))
            .where(Medicine.family_id == family_id)
            .order_by(Medicine.id.asc())
        ).all()
    )
    today = date.today()
    all_batches = [b for m in medicines for b in m.batches]
    if all_batches:
        refresh_batches_status(db, all_batches, commit=True)
    eff_date_map = {
        b.id: compute_expiry_info(
            b.expire_date,
            b.opened_at,
            b.open_shelf_days,
            today=today,
        )[0]
        for b in all_batches
    }

    med_views: list[dict[str, Any]] = []
    med_map: dict[int, dict[str, Any]] = {}

    active_batches = 0
    safe_count = 0
    warning_count = 0
    urgent_count = 0
    expired_count = 0
    low_stock_names: list[str] = []
    expired_med_names: list[str] = []
    urgent_med_names: list[str] = []

    for med in medicines:
        batches = sorted(
            med.batches,
            key=lambda b: (eff_date_map[b.id], b.id),
        )
        non_empty = [b for b in batches if b.qty > QTY_EPSILON]
        usable = [b for b in non_empty if b.status != STATUS_EXPIRED]

        avail_qty = round(sum(b.qty for b in usable), 4)
        if avail_qty <= QTY_EPSILON:
            avail_qty = 0.0
        exp_batch_cnt = sum(1 for b in non_empty if b.status == STATUS_EXPIRED)

        for b in non_empty:
            active_batches += 1
            if b.status == STATUS_SAFE:
                safe_count += 1
            elif b.status == STATUS_WARNING:
                warning_count += 1
            elif b.status == STATUS_URGENT:
                urgent_count += 1
            elif b.status == STATUS_EXPIRED:
                expired_count += 1

        if avail_qty <= float(med.min_stock) + QTY_EPSILON:
            low_stock_names.append(med.name)
        if exp_batch_cnt > 0:
            expired_med_names.append(med.name)
        if any(b.status == STATUS_URGENT for b in usable):
            urgent_med_names.append(med.name)

        if usable:
            top_batch = usable[0]
            eff = eff_date_map[top_batch.id]
            med_status = max(usable, key=lambda x: STATUS_SEVERITY.get(x.status, 0)).status
            nearest_str = eff.isoformat()
            unit = top_batch.unit
        elif non_empty:
            med_status = STATUS_EXPIRED
            eff = eff_date_map[non_empty[0].id]
            nearest_str = eff.isoformat()
            unit = non_empty[0].unit
        else:
            med_status = "EMPTY"
            nearest_str = None
            unit = batches[0].unit if batches else None

        view = {
            "id": med.id,
            "name": med.name,
            "category": med.category,
            "location": med.location,
            "target_group": med.target_group,
            "available_qty": avail_qty,
            "unit": unit,
            "nearest_expire_date": nearest_str,
            "status": med_status,
            "min_stock": med.min_stock,
            "expired_batch_count": exp_batch_cnt,
            "is_usable": avail_qty > QTY_EPSILON,
        }
        med_views.append(view)
        med_map[med.id] = view

    if active_batches > 0:
        weighted = safe_count * 1.0 + warning_count * 0.65 + urgent_count * 0.25
        health_score = max(0, min(100, round((weighted / active_batches) * 100)))
    else:
        health_score = 100

    return {
        "med_views": med_views,
        "med_map": med_map,
        "total_medicines": len(medicines),
        "active_batches": active_batches,
        "safe_count": safe_count,
        "warning_count": warning_count,
        "urgent_count": urgent_count,
        "expired_count": expired_count,
        "low_stock_names": low_stock_names,
        "expired_med_names": expired_med_names,
        "urgent_med_names": urgent_med_names,
        "health_score": health_score,
        "today": today.isoformat(),
    }


def _resolve_patient_profile(
    db: Session,
    family_id: int,
    patient_profile_id: int | None,
) -> HealthProfile | None:
    if patient_profile_id is None:
        return None
    profile = db.scalar(
        select(HealthProfile).where(
            HealthProfile.id == patient_profile_id,
            HealthProfile.family_id == family_id,
        )
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定的家庭健康档案不存在",
        )
    return profile


def _check_allergy_for_medicine(allergies: list[str], med_name: str, med_category: str) -> str | None:
    haystack = f"{med_name} {med_category}"
    for allergy in allergies:
        a_lower = allergy.strip()
        if not a_lower:
            continue
        for allergy_keys, drug_keys, message in ALLERGY_CONFLICT_RULES:
            if any(k in a_lower for k in allergy_keys) and any(d in haystack for d in drug_keys):
                return f"【{allergy}】冲突：{message}"
        if len(a_lower) >= 2 and a_lower.rstrip("类药") in haystack:
            return f"【{allergy}】关键词命中「{med_name}」，请勿给该成员使用！"
    return None


def _match_cabinet_for_question(
    med_views: list[dict[str, Any]],
    question: str,
    patient: HealthProfile | None,
) -> tuple[list[dict[str, Any]], list[str], list[str], bool]:
    """Deterministically rank usable family medicines and detect allergy/red-flag warnings."""
    q = question.strip()
    usable = [m for m in med_views if m["is_usable"]]
    need_doctor = any(flag in q for flag in DOCTOR_RED_FLAGS)

    # Check if user asks about expiry / restock / cabinet overview
    asking_expiry = any(k in q for k in ("过期", "临期", "预警", "清理", "检查", "盘点", "缺货", "补货"))

    scored: list[tuple[int, dict[str, Any]]] = []
    matched_tips: list[str] = []

    for sym_keys, drug_keys, tip in SYMPTOM_RULES:
        if any(k in q for k in sym_keys):
            matched_tips.append(tip)
            for med in usable:
                text = f"{med['name']} {med['category']}"
                hits = sum(1 for dk in drug_keys if dk in text)
                if hits > 0:
                    bonus = 5 if (patient and patient.age_group == med["target_group"]) else 0
                    scored.append((10 + hits + bonus, med))

    # Direct medicine name / category / target_group match
    for med in usable:
        score = 0
        if med["name"] in q or q in med["name"]:
            score += 20
        elif any(tok in med["name"] for tok in q if len(tok.strip()) >= 2):
            score += 4
        if med["category"] in q:
            score += 8
        if asking_expiry and med["status"] in {STATUS_URGENT, STATUS_WARNING}:
            score += 6
        if patient and patient.age_group == "儿童专用" and med["target_group"] == "儿童专用":
            score += 4
        if score > 0:
            scored.append((score, med))

    dedup: dict[int, tuple[int, dict[str, Any]]] = {}
    for sc, med in scored:
        if med["id"] not in dedup or sc > dedup[med["id"]][0]:
            dedup[med["id"]] = (sc, med)

    ranked = [item[1] for item in sorted(dedup.values(), key=lambda x: (-x[0], x[1]["id"]))[:4]]

    safety_alerts: list[str] = []
    if patient:
        allergies = _parse_json_list(patient.allergies)
        safe_ranked: list[dict[str, Any]] = []
        for med in ranked:
            conflict = _check_allergy_for_medicine(allergies, med["name"], med["category"])
            if conflict:
                safety_alerts.append(f"{patient.name}不可用「{med['name']}」：{conflict}")
            else:
                if patient.age_group == "儿童专用" and med["target_group"] != "儿童专用":
                    safety_alerts.append(
                        f"「{med['name']}」档案标示为「{med['target_group']}」，给儿童（{patient.name}）使用前请核对儿科剂量或咨询医生。"
                    )
                safe_ranked.append(med)
        ranked = safe_ranked

    return ranked, safety_alerts, matched_tips, need_doctor


def _to_ref_med(med: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": med["id"],
        "name": med["name"],
        "category": med["category"],
        "location": med["location"],
        "target_group": med["target_group"],
        "available_qty": med["available_qty"],
        "unit": med["unit"],
        "nearest_expire_date": med["nearest_expire_date"],
        "status": med["status"],
    }


async def chat_with_cabinet(
    *,
    db: Session,
    family_id: int,
    question: str,
    patient_profile_id: int | None = None,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Answer user medication queries grounded strictly in family inventory and health profiles."""
    inv = _summarize_cabinet_inventory(db, family_id)
    patient = _resolve_patient_profile(db, family_id, patient_profile_id)
    ranked_fallback, rule_alerts, matched_tips, need_doctor = _match_cabinet_for_question(
        inv["med_views"],
        question,
        patient,
    )

    usable_meds = [m for m in inv["med_views"] if m["is_usable"]]
    expired_only = [m["name"] for m in inv["med_views"] if not m["is_usable"] and m["expired_batch_count"] > 0]

    if _is_live_deepseek_enabled():
        profile_ctx = None
        if patient is not None:
            profile_ctx = {
                "name": patient.name,
                "relation": patient.relation,
                "age_group": patient.age_group,
                "allergies": _parse_json_list(patient.allergies),
                "chronic_conditions": _parse_json_list(patient.chronic_conditions),
                "special_status": patient.special_status,
            }

        cabinet_ctx = [
            {
                "id": m["id"],
                "name": m["name"],
                "category": m["category"],
                "location": m["location"],
                "target_group": m["target_group"],
                "available_qty": m["available_qty"],
                "unit": m["unit"],
                "nearest_expire_date": m["nearest_expire_date"],
                "status": m["status"],
            }
            for m in usable_meds[:40]
        ]

        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    "你是“箱守”家庭智能药箱助手。请严格基于提供的【家庭在库未过期药品清单】和【用药人健康档案】回答问题。"
                    "必须输出严格 JSON："
                    '{"answer": str, "recommended_medicine_ids": int[], "safety_alerts": str[], "need_doctor": bool}。'
                    "硬性约束：\n"
                    "1. 只能推荐或引用在库清单里真实存在的药品 id，严禁编造库存里没有的 id。\n"
                    "2. 若用药人存在过敏史或特殊人群禁忌，必须在 safety_alerts 明确警告。\n"
                    "3. 若家里无对应可用药、已过期或症状严重（如高热不退、呼吸困难、胸痛、孕妇/婴儿突发急症），设置 need_doctor=true 并叮嘱立即就医。\n"
                    "4. 用通俗易懂的中文回答，明确给出存放位置与余量，并严禁下医疗诊断结论。"
                ),
            }
        ]
        for msg in (history or [])[-4:]:
            messages.append({"role": msg["role"], "content": msg["content"]})

        messages.append(
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "question": question,
                        "patient_profile": profile_ctx,
                        "usable_cabinet_medicines": cabinet_ctx,
                        "expired_medicines_warning": expired_only,
                        "rule_safety_alerts": rule_alerts,
                    },
                    ensure_ascii=False,
                ),
            }
        )

        try:
            ai_out = await _call_deepseek_json(messages)
            answer_text = str(ai_out.get("answer") or "").strip()
            if answer_text:
                raw_ids = ai_out.get("recommended_medicine_ids") or []
                valid_refs: list[dict[str, Any]] = []
                seen_ids: set[int] = set()
                for rid in raw_ids:
                    try:
                        mid = int(rid)
                    except (TypeError, ValueError):
                        continue
                    med_view = inv["med_map"].get(mid)
                    if med_view and med_view["is_usable"] and mid not in seen_ids:
                        seen_ids.add(mid)
                        valid_refs.append(_to_ref_med(med_view))

                ai_alerts = [
                    str(x).strip()
                    for x in (ai_out.get("safety_alerts") or [])
                    if str(x).strip()
                ]
                merged_alerts = list(dict.fromkeys([*rule_alerts, *ai_alerts]))
                return {
                    "answer": answer_text,
                    "referenced_medicines": valid_refs,
                    "safety_alerts": merged_alerts,
                    "need_doctor": bool(ai_out.get("need_doctor")) or need_doctor,
                    "mode": "deepseek",
                    "disclaimer": MEDICAL_DISCLAIMER,
                }
        except Exception:
            # Gracefully degrade to deterministic RAG answer on upstream network/API error
            pass

    # Deterministic mock / fallback answer
    lines: list[str] = []
    if patient:
        lines.append(f"已结合「{patient.name}（{patient.age_group}）」的健康档案检索当前家庭在库未过期药品：")
    else:
        lines.append("已为您实时核对当前家庭药箱的在库未过期药品：")

    if any(k in question for k in ("过期", "临期", "预警", "清理", "检查")):
        lines.append(
            f"当前药箱健康度 {inv['health_score']}%：共有 {inv['expired_count']} 批已过期待清理、"
            f"{inv['urgent_count']} 批紧急预警（30天内）、{inv['warning_count']} 批临期关注。"
        )
        if inv["low_stock_names"]:
            lines.append(f"低库存待补货药品：{'、'.join(inv['low_stock_names'][:5])}。")
    elif ranked_fallback:
        for med in ranked_fallback:
            expire_hint = f"，最近效期 {med['nearest_expire_date']}" if med["nearest_expire_date"] else ""
            lines.append(
                f"• 「{med['name']}」（{med['target_group']}）：现存 {med['available_qty']:g} {med['unit'] or ''}，"
                f"放在【{med['location']}】{expire_hint}。"
            )
        if matched_tips:
            lines.append(f"贴士：{matched_tips[0]}")
    else:
        lines.append("当前在库未过期药品中暂未直接命中与您描述高度匹配的药品，建议勿盲目用药并视情况前往医院或药店咨询执业药师。")
        need_doctor = True

    if need_doctor:
        lines.append("⚠ 您提及的情况或症状提示存在较高就医指征，如持续不适或症状加重请立即前往正规医院就诊。")

    return {
        "answer": "\n".join(lines),
        "referenced_medicines": [_to_ref_med(m) for m in ranked_fallback],
        "safety_alerts": rule_alerts,
        "need_doctor": need_doctor,
        "mode": "mock",
        "disclaimer": MEDICAL_DISCLAIMER,
    }


async def check_medication_safety(
    *,
    db: Session,
    family_id: int,
    medicine_ids: list[int],
    patient_profile_id: int | None = None,
) -> dict[str, Any]:
    """Run deterministic ingredient-overlap & allergy-conflict audit, optionally enriched by DeepSeek."""
    unique_ids = list(dict.fromkeys(medicine_ids))
    meds = list(
        db.scalars(
            select(Medicine)
            .options(selectinload(Medicine.batches))
            .where(Medicine.family_id == family_id, Medicine.id.in_(unique_ids))
        ).all()
    )
    if not meds:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未在当前家庭药箱找到所选药品",
        )

    all_batches = [b for m in meds for b in m.batches]
    if all_batches:
        refresh_batches_status(db, all_batches, commit=True)

    patient = _resolve_patient_profile(db, family_id, patient_profile_id)
    med_names = [m.name for m in meds]
    findings: list[dict[str, str]] = []

    # 1. Ingredient overlap / therapeutic class duplication
    for title, keywords, severity, detail in ACTIVE_INGREDIENT_GROUPS:
        hits = [m.name for m in meds if any(k in m.name for k in keywords)]
        if len(hits) >= 2:
            findings.append(
                {
                    "severity": severity,
                    "title": f"{title}（{' + '.join(hits)}）",
                    "detail": detail,
                }
            )

    # 2. Allergy, target group & special status checks
    if patient is not None:
        allergies = _parse_json_list(patient.allergies)
        for med in meds:
            conflict = _check_allergy_for_medicine(allergies, med.name, med.category)
            if conflict:
                findings.append(
                    {
                        "severity": "danger",
                        "title": f"{patient.name}过敏禁用警告：{med.name}",
                        "detail": conflict,
                    }
                )
            if patient.age_group == "儿童专用" and med.target_group != "儿童专用":
                findings.append(
                    {
                        "severity": "warning",
                        "title": f"儿童用药人群核对：{med.name}",
                        "detail": f"该药标示为「{med.target_group}」，{patient.name}为儿童专用档案，使用前请务必由医生/药师核算儿童体重剂量。",
                    }
                )
            elif patient.age_group == "老人慢病" and any(
                k in med.name for k in ("布洛芬", "阿司匹林", "氯苯那敏", "氨基比林")
            ):
                findings.append(
                    {
                        "severity": "warning",
                        "title": f"老年群体谨慎用药提示：{med.name}",
                        "detail": f"老年人使用解热镇痛或第一代抗组胺药可能影响胃黏膜、血压或增加跌倒风险，建议先核对基础疾病。",
                    }
                )

        if patient.special_status:
            findings.append(
                {
                    "severity": "warning",
                    "title": f"特殊健康关注：{patient.special_status}",
                    "detail": f"{patient.name}档案记录有「{patient.special_status}」，联合服药前请对照说明书禁忌项或咨询医师。",
                }
            )

    # 3. Expiry / zero stock checks
    for med in meds:
        usable_qty = sum(
            b.qty for b in med.batches if b.qty > QTY_EPSILON and b.status != STATUS_EXPIRED
        )
        expired_cnt = sum(
            1 for b in med.batches if b.qty > QTY_EPSILON and b.status == STATUS_EXPIRED
        )
        if usable_qty <= QTY_EPSILON:
            findings.append(
                {
                    "severity": "warning",
                    "title": f"无可用未过期库存：{med.name}",
                    "detail": "该药当前无有效库存（或全部已过期），请勿取用过期批次。",
                }
            )
        elif expired_cnt > 0:
            findings.append(
                {
                    "severity": "info",
                    "title": f"含过期批次待清理：{med.name}",
                    "detail": f"该药同时存在 {expired_cnt} 个已过期批次，取用时请注意核对批号或走 FEFO 自动扣减。",
                }
            )

    has_danger = any(f["severity"] == "danger" for f in findings)
    has_warning = any(f["severity"] == "warning" for f in findings)
    risk_level = "danger" if has_danger else ("caution" if has_warning else "safe")

    if not findings:
        findings.append(
            {
                "severity": "info",
                "title": "未发现明显成分重复或档案过敏冲突",
                "detail": "基础规则校验通过；如同时服用其他处方药或中成药，请间隔半小时以上并遵说明书核对。",
            }
        )

    summary = (
        f"发现严重成分冲突或过敏高风险，请立即停止联用并咨询医生。"
        if risk_level == "danger"
        else (
            f"存在需要核对的注意事项（人群剂量、嗜睡或效期提示），建议先看详情或咨询药师。"
            if risk_level == "caution"
            else f"所选 {len(meds)} 种药品暂未检出重复成分及档案过敏冲突，仍请按说明书规范使用。"
        )
    )

    mode = "mock"
    if _is_live_deepseek_enabled():
        try:
            ai_res = await _call_deepseek_json(
                [
                    {
                        "role": "system",
                        "content": (
                            "你是临床用药安全科普顾问。请根据所选药品、用药人健康档案和系统初筛风险，给出简明客观的中文总结。"
                            '只返回严格 JSON：{"summary": str, "extra_finding": {"severity": "warning"|"info", "title": str, "detail": str}|null}。'
                            "严禁替代医生下临床诊断，严禁淡化已有高风险过敏或重复成分警告。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "medicines": med_names,
                                "patient": (
                                    {
                                        "name": patient.name,
                                        "age_group": patient.age_group,
                                        "allergies": _parse_json_list(patient.allergies),
                                        "chronic_conditions": _parse_json_list(patient.chronic_conditions),
                                        "special_status": patient.special_status,
                                    }
                                    if patient
                                    else None
                                ),
                                "rule_risk_level": risk_level,
                                "rule_findings": findings,
                            },
                            ensure_ascii=False,
                        ),
                    },
                ]
            )
            ai_summary = str(ai_res.get("summary") or "").strip()
            if ai_summary:
                summary = ai_summary
                extra = ai_res.get("extra_finding")
                if isinstance(extra, dict) and extra.get("title") and extra.get("detail"):
                    sev = extra.get("severity") if extra.get("severity") in {"warning", "info"} else "info"
                    findings.append(
                        {
                            "severity": sev,
                            "title": str(extra["title"])[:60],
                            "detail": str(extra["detail"])[:220],
                        }
                    )
                mode = "deepseek"
        except Exception:
            pass

    return {
        "risk_level": risk_level,
        "summary": summary,
        "findings": findings,
        "checked_medicines": med_names,
        "patient_name": patient.name if patient else None,
        "mode": mode,
        "disclaimer": MEDICAL_DISCLAIMER,
    }


MOCK_LEAFLET_PRESETS: list[tuple[tuple[str, ...], dict[str, str], str]] = [
    (
        ("布洛芬", "芬必得", "ibuprofen"),
        {
            "indications": "缓解轻至中度疼痛（头痛、牙痛、痛经、肌肉酸痛、关节痛），以及普通感冒或流感引起的发热。",
            "dosage": "口服：成人一次 1 粒（0.3g），一日 2 次（早晚各一次）。缓释胶囊须整粒吞服，不可掰开或嚼碎。",
            "contraindications": "对布洛芬、阿司匹林或其他非甾体抗炎药过敏者禁用；活动性消化道溃疡、严重肝肾心衰及孕妇禁用；服药期间忌饮酒。",
            "storage": "遮光、密封保存（置于阴凉干燥处，儿童不易拿到处）。",
        },
        "芬必得 布洛芬缓释胶囊 说明书关键段落：【适应症】用于缓解轻至中度疼痛…【用法用量】成人一次1粒，一日2次…",
    ),
    (
        ("阿莫西林", "amoxicillin"),
        {
            "indications": "适用于敏感菌所致呼吸道感染（扁桃体炎、咽炎、中耳炎）、泌尿生殖道感染及皮肤软组织感染等细菌性炎症。",
            "dosage": "口服：成人一次 0.5g，每 6~8 小时 1 次，每日总剂量不超过 4g；儿童请严格按医生核定体重剂量给药。",
            "contraindications": "青霉素过敏及青霉素皮肤试验阳性患者严禁使用！服药期间如出现皮疹、胸闷需立即停药就医。",
            "storage": "遮光、密封，在阴凉干燥处保存。",
        },
        "阿莫西林胶囊 说明书关键段落：【禁忌】青霉素过敏及青霉素皮试阳性患者禁用…【用法用量】成人一次0.5g，每6~8小时1次…",
    ),
    (
        ("滴眼液", "玻璃酸钠", "左氧氟沙星"),
        {
            "indications": "用于缓解眼部干涩、视疲劳或眼科医师评估后的眼部表层细菌感染/干眼症状护理。",
            "dosage": "滴眼：每次 1 滴，每日 3~5 次；滴眼时瓶口切勿接触眼睑或睫毛以免污染药液。",
            "contraindications": "对本品任一成分过敏者禁用；滴用后若出现持续眼红、刺痛或视物模糊请停用并就诊；戴隐形眼镜时请遵说明书先摘镜。",
            "storage": "室温或按说明书阴凉密封保存；重点提醒：首次开封后一般仅 28 天（4 周）内有效，过期切勿再用。",
        },
        "眼科滴眼液 说明书关键段落：开封后请在 4 周（28 天）内使用完，超过期限请丢弃…",
    ),
]


def _pick_mock_leaflet(name: str, mock_sample: str | None) -> tuple[dict[str, str], str]:
    target = f"{name} {mock_sample or ''}".lower()
    for keywords, summary, ocr in MOCK_LEAFLET_PRESETS:
        if any(k in target for k in keywords):
            return summary, ocr
    return (
        {
            "indications": f"「{name}」用于对应家庭常见症状的规范对症处理，请以包装盒及盒内纸质说明书为准。",
            "dosage": "请严格按药品说明书规定的年龄/体重对应剂量及每日频次服用，勿自行加量或缩短间隔。",
            "contraindications": "过敏体质、孕妇及哺乳期妇女、肝肾功能不全者、儿童与老年慢性病患者用药前务必先咨询医师或药师。",
            "storage": "密封置于阴凉干燥处（部分滴眼液/口服糖浆开封后有效天数大幅缩短），请远离儿童。",
        },
        f"{name} 说明书结构化科普模板（当前为本地参考示例）",
    )


async def read_medicine_leaflet(
    *,
    db: Session,
    family_id: int,
    image_base64: str | None = None,
    medicine_id: int | None = None,
    medicine_name: str | None = None,
    save_to_medicine: bool = False,
    mock_sample: str | None = None,
) -> dict[str, Any]:
    """OCR and distill a medicine leaflet into 4 large-print cards, optionally saving to Medicine."""
    target_med: Medicine | None = None
    if medicine_id is not None:
        target_med = db.scalar(
            select(Medicine).where(Medicine.id == medicine_id, Medicine.family_id == family_id)
        )
        if target_med is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标药品不存在")

    resolved_name = (
        (target_med.name if target_med else None)
        or medicine_name
        or (mock_sample if mock_sample else "家庭常备药品")
    )

    raw_ocr_text = ""
    summary_dict: dict[str, str] | None = None
    mode = "mock"

    if image_base64 and image_base64.strip() and _is_live_qwen_enabled():
        try:
            image_url = _normalize_image_data_url(image_base64)
            raw_ocr_text = await _call_qwen_ocr(
                image_url,
                custom_instruction=(
                    "你是医药说明书 OCR 提取助手。请准确提取图中可见的药品名称、适应症/功能主治、"
                    "用法用量、禁忌与注意事项、贮藏方法等关键段落，如实抄录原文，不编造未出现的信息。"
                ),
            )
            if raw_ocr_text:
                extracted = await _call_deepseek_json(
                    [
                        {
                            "role": "system",
                            "content": (
                                "你是家庭用药科普助手。请把医药说明书/药盒原文提炼成老人都能看懂的 4 段简洁大白话中文。"
                                '只返回严格 JSON：{"medicine_name": str, "indications": str, "dosage": str, "contraindications": str, "storage": str}。'
                                "严禁编造原文中不存在的剂量数字。"
                            ),
                        },
                        {"role": "user", "content": raw_ocr_text[:4000]},
                    ]
                )
                if extracted.get("indications") and extracted.get("dosage"):
                    resolved_name = str(extracted.get("medicine_name") or resolved_name).strip()
                    summary_dict = {
                        "indications": str(extracted.get("indications")).strip(),
                        "dosage": str(extracted.get("dosage")).strip(),
                        "contraindications": str(
                            extracted.get("contraindications") or "请核对纸质说明书禁忌项，过敏或孕妇慎用。"
                        ).strip(),
                        "storage": str(extracted.get("storage") or "请密封置于阴凉干燥处，远离儿童。").strip(),
                    }
                    mode = "pipeline"
        except Exception:
            summary_dict = None

    elif (not image_base64 or not image_base64.strip()) and _is_live_deepseek_enabled() and resolved_name != "家庭常备药品":
        try:
            extracted = await _call_deepseek_json(
                [
                    {
                        "role": "system",
                        "content": (
                            "你是家庭药箱科普助手。用户未上传图片，请针对指定药品名称输出通俗易懂的【常规说明书参考摘要】。"
                            '只返回严格 JSON：{"indications": str, "dosage": str, "contraindications": str, "storage": str}。'
                            "在 dosage 与 contraindications 中提醒用户以实际购买盒内纸质说明书与医嘱为准。"
                        ),
                    },
                    {"role": "user", "content": f"药品名称：{resolved_name}"},
                ]
            )
            if extracted.get("indications") and extracted.get("dosage"):
                summary_dict = {
                    "indications": str(extracted["indications"]).strip(),
                    "dosage": str(extracted["dosage"]).strip(),
                    "contraindications": str(
                        extracted.get("contraindications") or "过敏者禁用，孕妇儿童老人请遵医嘱核对。"
                    ).strip(),
                    "storage": str(extracted.get("storage") or "遮光密封，阴凉干燥保存。").strip(),
                }
                raw_ocr_text = f"按药品名称「{resolved_name}」生成大白话参考摘要"
                mode = "deepseek"
        except Exception:
            summary_dict = None

    if summary_dict is None:
        summary_dict, fallback_ocr = _pick_mock_leaflet(resolved_name, mock_sample)
        raw_ocr_text = raw_ocr_text or fallback_ocr

    updated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    structured = {**summary_dict, "updated_at": updated_at}

    saved = False
    if save_to_medicine and target_med is not None:
        target_med.leaflet_summary = json.dumps(structured, ensure_ascii=False)
        db.commit()
        saved = True

    return {
        "medicine_name": resolved_name,
        "raw_ocr_text": raw_ocr_text,
        "summary": structured,
        "saved_to_medicine": saved,
        "mode": mode,
        "disclaimer": MEDICAL_DISCLAIMER,
    }


async def generate_cabinet_report(db: Session, family_id: int) -> dict[str, Any]:
    """Generate a live family medicine cabinet health & safety briefing."""
    inv = _summarize_cabinet_inventory(db, family_id)
    profiles = list(
        db.scalars(select(HealthProfile).where(HealthProfile.family_id == family_id)).all()
    )
    allergy_people = [p.name for p in profiles if _parse_json_list(p.allergies)]

    health_score = inv["health_score"]
    headline = (
        f"当前药箱健康度 {health_score}%：共 {inv['total_medicines']} 种药品、"
        f"{inv['active_batches']} 个在库批号"
    )
    highlights = [
        f"效期构成：安全 {inv['safe_count']} 批 · 临期关注 {inv['warning_count']} 批 · 紧急预警 {inv['urgent_count']} 批 · 已过期 {inv['expired_count']} 批。",
        f"已建档家庭健康档案 {len(profiles)} 份"
        + (f"（含过敏关注成员：{'、'.join(allergy_people)}）" if allergy_people else "（暂未登记高风险过敏成员）")
        + "。",
    ]

    action_items: list[str] = []
    if inv["expired_med_names"]:
        action_items.append(
            f"优先清理已过期批次：{'、'.join(inv['expired_med_names'][:4])}，系统已自动锁定过期批号不可取用。"
        )
    if inv["urgent_med_names"]:
        action_items.append(
            f"近期即将到期关注：{'、'.join(inv['urgent_med_names'][:4])}，使用“快速取用 (FEFO)”会自动优先消耗最快到期批次。"
        )
    if not action_items:
        action_items.append("全库在库批号效期状态良好，建议每季度随换季整理核对一次常备药。")

    restock_suggestions = (
        [f"建议及时补货「{name}」（当前有效余量已低于或等于预警阈值）" for name in inv["low_stock_names"][:5]]
        if inv["low_stock_names"]
        else ["当前全部在库药品余量充足，暂无急需补货项。"]
    )

    mode = "mock"
    if _is_live_deepseek_enabled():
        try:
            ai_res = await _call_deepseek_json(
                [
                    {
                        "role": "system",
                        "content": (
                            "你是家庭药箱健康简报助手。请根据给定的真实药箱统计数据生成简明、贴心、中文的周期体检总结。"
                            '只返回严格 JSON：{"headline": str, "highlights": str[], "action_items": str[], "restock_suggestions": str[]}。'
                            "严禁篡改数据数字，保持每条简短实用。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "health_score": health_score,
                                "total_medicines": inv["total_medicines"],
                                "active_batches": inv["active_batches"],
                                "safe": inv["safe_count"],
                                "warning": inv["warning_count"],
                                "urgent": inv["urgent_count"],
                                "expired": inv["expired_count"],
                                "expired_medicines": inv["expired_med_names"],
                                "urgent_medicines": inv["urgent_med_names"],
                                "low_stock_medicines": inv["low_stock_names"],
                                "health_profile_count": len(profiles),
                                "allergy_members": allergy_people,
                            },
                            ensure_ascii=False,
                        ),
                    },
                ]
            )
            if ai_res.get("headline") and isinstance(ai_res.get("action_items"), list):
                headline = str(ai_res["headline"]).strip()
                if isinstance(ai_res.get("highlights"), list) and ai_res["highlights"]:
                    highlights = [str(x).strip() for x in ai_res["highlights"][:4] if str(x).strip()]
                if ai_res["action_items"]:
                    action_items = [str(x).strip() for x in ai_res["action_items"][:4] if str(x).strip()]
                if isinstance(ai_res.get("restock_suggestions"), list) and ai_res["restock_suggestions"]:
                    restock_suggestions = [
                        str(x).strip() for x in ai_res["restock_suggestions"][:4] if str(x).strip()
                    ]
                mode = "deepseek"
        except Exception:
            pass

    return {
        "health_score": health_score,
        "headline": headline,
        "highlights": highlights,
        "action_items": action_items,
        "restock_suggestions": restock_suggestions,
        "mode": mode,
        "disclaimer": MEDICAL_DISCLAIMER,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
