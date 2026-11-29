"""Idempotent 1,000+ operational & multi-family dataset seeder for XiangShou graduation project."""

from datetime import date, datetime, timedelta
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models.auth_security import LoginLog
from app.models.batch import Batch
from app.models.drug_catalog import DrugCatalog
from app.models.family import Family
from app.models.health_profile import HealthProfile
from app.models.medication_plan import MedicationCheckin, MedicationPlan
from app.models.medicine import Medicine
from app.models.usage_log import UsageLog
from app.models.user import User
from app.scripts.catalog_data import CATALOG_ITEMS
from app.scripts.seed_catalog import seed_catalog_data
from app.security import hash_password
from app.services.expiry_engine import compute_expiry_info

_SAMPLE_LOCATIONS = [
    "客厅主药箱",
    "主卧床头抽屉",
    "冰箱冷藏层",
    "儿童房高处收纳格",
    "老人房床头药盒",
    "餐厅备用医药格",
]

_SAMPLE_FAMILY_NAMES = [
    ("翠竹苑陈家药箱", "陈建国", "林淑芬"),
    ("木棉湾李家药箱", "李志强", "王雅琴"),
    ("岐江畔黄家药箱", "黄伟明", "周慧敏"),
    ("香山庭院梁家药箱", "梁国栋", "何嘉欣"),
    ("紫马岭刘家药箱", "刘振华", "吴晓燕"),
    ("东区雅居吴家药箱", "吴家豪", "郑思琪"),
    ("石岐老街郑家药箱", "郑文博", "冯丽华"),
    ("火炬花园赵家药箱", "赵海涛", "邓婉仪"),
    ("小榄水乡罗家药箱", "罗志远", "唐敏华"),
    ("古镇灯都何家药箱", "何耀辉", "卢佩珊"),
    ("坦洲明珠谢家药箱", "谢俊杰", "麦淑仪"),
    ("三乡温泉郭家药箱", "郭浩然", "苏映雪"),
]


def seed_large_operational_data(db: Session | None = None) -> dict[str, int]:
    """Ensure drug_catalog >= 1,020 and operational tables >= 1,500 rows idempotently."""
    import app.models  # noqa: F401

    init_db()
    owns_session = db is None
    session = db or SessionLocal()
    today = date.today()
    now = datetime.now()

    try:
        catalog_stats = seed_catalog_data(db=session, reset=False)

        # 1. Enrich primary demo family ("XS2026") history without adding home-screen clutter
        demo_family = session.scalar(select(Family).where(Family.invite_code == "XS2026"))
        if demo_family is not None:
            demo_users = session.scalars(
                select(User).where(User.family_id == demo_family.id)
            ).all()
            demo_meds = session.scalars(
                select(Medicine).where(Medicine.family_id == demo_family.id)
            ).all()
            demo_batches = (
                session.scalars(
                    select(Batch)
                    .join(Medicine, Batch.med_id == Medicine.id)
                    .where(Medicine.family_id == demo_family.id)
                ).all()
                if demo_meds
                else []
            )
            demo_profiles = session.scalars(
                select(HealthProfile).where(HealthProfile.family_id == demo_family.id)
            ).all()
            demo_plans = session.scalars(
                select(MedicationPlan).where(MedicationPlan.family_id == demo_family.id)
            ).all()

            existing_demo_logs = session.scalar(
                select(func.count(UsageLog.id)).where(UsageLog.family_id == demo_family.id)
            ) or 0

            if existing_demo_logs < 200 and demo_users and demo_batches:
                action_templates = [
                    ("OUT_FEFO", -2.0, "日常按需取用（FEFO 先到期批次优先扣减）"),
                    ("OUT_FEFO", -1.0, "家人居家常备取用登记"),
                    ("IN", 2.0, "社区药房购入新批号补货入库"),
                    ("OPEN", 0.0, "首次拆封启用并自动重算开封后效期"),
                    ("OUT_FEFO", -1.0, "慢病规律服药自动扣减库存"),
                    ("DISCARD", -1.0, "家庭药箱定期巡检清理临期/过期残余"),
                ]
                new_demo_logs: list[UsageLog] = []
                for idx in range(230):
                    act_type, delta_val, note_text = action_templates[idx % len(action_templates)]
                    batch_obj = demo_batches[idx % len(demo_batches)]
                    user_obj = demo_users[idx % len(demo_users)]
                    prof_obj = demo_profiles[idx % len(demo_profiles)] if demo_profiles else None
                    days_back = 165 - int(idx * 160 / 230)
                    ts = now - timedelta(days=days_back, hours=(idx * 3) % 14, minutes=(idx * 11) % 60)
                    new_demo_logs.append(
                        UsageLog(
                            family_id=demo_family.id,
                            batch_id=batch_obj.id,
                            user_id=user_obj.id,
                            patient_profile_id=prof_obj.id if prof_obj and act_type == "OUT_FEFO" else None,
                            patient_name=prof_obj.name if prof_obj and act_type == "OUT_FEFO" else None,
                            action_type=act_type,
                            delta=delta_val,
                            note=note_text,
                            created_at=ts,
                        )
                    )
                session.add_all(new_demo_logs)
                session.flush()

            # Backfill 55 days of realistic check-ins for demo_plans (leaving today open)
            if demo_plans and demo_users:
                existing_pairs = set(
                    session.execute(
                        select(MedicationCheckin.plan_id, MedicationCheckin.checkin_date).where(
                            MedicationCheckin.family_id == demo_family.id
                        )
                    ).all()
                )
                new_demo_checkins: list[MedicationCheckin] = []
                for days_ago in range(7, 62):
                    chk_date = today - timedelta(days=days_ago)
                    chk_dt = datetime.combine(chk_date, datetime.min.time()) + timedelta(hours=8, minutes=30)
                    for p_idx, plan in enumerate(demo_plans):
                        if (days_ago + p_idx) % 9 == 0:
                            continue  # ~89% adherence rate
                        if (plan.id, chk_date) in existing_pairs:
                            continue
                        existing_pairs.add((plan.id, chk_date))
                        new_demo_checkins.append(
                            MedicationCheckin(
                                plan_id=plan.id,
                                family_id=demo_family.id,
                                user_id=demo_users[p_idx % len(demo_users)].id,
                                checkin_date=chk_date,
                                deducted_amount=plan.dose_amount,
                                note=f"按计划完成服药打卡：{plan.title}",
                                created_at=chk_dt + timedelta(hours=(p_idx * 3) % 12),
                            )
                        )
                if new_demo_checkins:
                    session.add_all(new_demo_checkins)
                    session.flush()

        # 2. Seed 12 isolated multi-tenant community families if not yet seeded
        existing_sample = session.scalar(select(Family).where(Family.invite_code == "SMP001"))
        if existing_sample is None:
            shared_pw_hash = hash_password("123456")
            catalog_len = len(CATALOG_ITEMS)

            for fam_idx, (fam_name, admin_nick, member_nick) in enumerate(_SAMPLE_FAMILY_NAMES, start=1):
                fam = Family(
                    name=fam_name,
                    invite_code=f"SMP{fam_idx:03d}",
                    warning_days=90,
                    created_at=now - timedelta(days=180 - fam_idx * 5),
                )
                session.add(fam)
                session.flush()

                u_admin = User(
                    username=f"fam{fam_idx:02d}_admin",
                    password_hash=shared_pw_hash,
                    nickname=admin_nick,
                    phone=f"1392026{fam_idx:02d}01",
                    email=f"fam{fam_idx:02d}_admin@xiangshou.local",
                    gender="男",
                    relation_label="户主",
                    bio=f"{fam_name}药箱管理员",
                    family_id=fam.id,
                    role="admin",
                    last_login_at=now - timedelta(days=fam_idx % 5, hours=3),
                    created_at=fam.created_at,
                )
                u_member = User(
                    username=f"fam{fam_idx:02d}_member",
                    password_hash=shared_pw_hash,
                    nickname=member_nick,
                    phone=f"1392026{fam_idx:02d}02",
                    email=f"fam{fam_idx:02d}_member@xiangshou.local",
                    gender="女",
                    relation_label="配偶",
                    bio="协同维护家庭常备药与老人提醒",
                    family_id=fam.id,
                    role="member",
                    last_login_at=now - timedelta(days=(fam_idx + 1) % 6, hours=6),
                    created_at=fam.created_at + timedelta(hours=2),
                )
                session.add_all([u_admin, u_member])
                session.flush()

                p_self = HealthProfile(
                    family_id=fam.id,
                    user_id=u_admin.id,
                    name=admin_nick,
                    relation="本人",
                    gender="男",
                    age_group="成人通用",
                    allergies=json.dumps([], ensure_ascii=False),
                    chronic_conditions=json.dumps([], ensure_ascii=False),
                    is_managed=False,
                )
                p_elder = HealthProfile(
                    family_id=fam.id,
                    user_id=None,
                    name=f"{admin_nick[0]}爷爷",
                    relation="父亲",
                    gender="男",
                    age_group="老人慢病",
                    allergies=json.dumps(["青霉素类"] if fam_idx % 2 == 0 else ["磺胺类"], ensure_ascii=False),
                    chronic_conditions=json.dumps(["原发性高血压", "高脂血症"], ensure_ascii=False),
                    notes="每日晨起规律监测血压并按时服药",
                    is_managed=True,
                )
                p_child = HealthProfile(
                    family_id=fam.id,
                    user_id=None,
                    name=f"小{member_nick[-1]}",
                    relation="子女",
                    gender="女" if fam_idx % 2 == 0 else "男",
                    age_group="儿童专用",
                    allergies=json.dumps([], ensure_ascii=False),
                    chronic_conditions=json.dumps([], ensure_ascii=False),
                    notes="按儿童体重折算退热与止咳剂量",
                    is_managed=True,
                )
                session.add_all([p_self, p_elder, p_child])
                session.flush()

                fam_batches: list[Batch] = []
                chronic_meds: list[Medicine] = []
                for m_offset in range(16):
                    cat_item = CATALOG_ITEMS[(fam_idx * 47 + m_offset * 19) % catalog_len]
                    loc_name = _SAMPLE_LOCATIONS[(fam_idx + m_offset) % len(_SAMPLE_LOCATIONS)]
                    med = Medicine(
                        family_id=fam.id,
                        name=cat_item["name"],
                        barcode=cat_item["barcode"],
                        approval_number=cat_item["approval_number"],
                        category=cat_item["category"],
                        location=loc_name,
                        target_group=cat_item["target_group"],
                        min_stock=2 if cat_item["target_group"] == "老人慢病" else 1,
                        created_at=fam.created_at + timedelta(days=m_offset),
                    )
                    session.add(med)
                    session.flush()
                    if cat_item["target_group"] == "老人慢病" or m_offset < 2:
                        chronic_meds.append(med)

                    batch_count = 2 if m_offset % 2 == 0 else 1
                    for b_idx in range(batch_count):
                        offset_days = [-18, 16, 58, 160, 290, 420][(fam_idx + m_offset + b_idx) % 6]
                        exp_d = today + timedelta(days=offset_days)
                        open_days = cat_item["default_open_shelf_days"]
                        opened_d = (today - timedelta(days=10)) if (open_days and b_idx == 0) else None
                        _, _, b_status = compute_expiry_info(
                            expire_date=exp_d,
                            opened_at=opened_d,
                            open_shelf_days=open_days,
                            today=today,
                        )
                        b_obj = Batch(
                            med_id=med.id,
                            qty=float(2 + ((fam_idx + m_offset + b_idx) % 12)),
                            unit=cat_item["default_unit"],
                            expire_date=exp_d,
                            opened_at=opened_d,
                            open_shelf_days=open_days,
                            status=b_status,
                            created_at=med.created_at + timedelta(hours=b_idx * 6),
                        )
                        session.add(b_obj)
                        fam_batches.append(b_obj)
                session.flush()

                # Add 68 realistic usage logs per sample family (12 * 68 = 816 logs)
                fam_logs: list[UsageLog] = []
                for l_idx in range(68):
                    target_batch = fam_batches[l_idx % len(fam_batches)]
                    act_code, d_val, l_note = [
                        ("IN", 6.0, "新购常备药核对效期入库"),
                        ("OUT_FEFO", -1.0, "家庭成员日常取用（FEFO 自动扣减）"),
                        ("OUT_FEFO", -2.0, "长辈慢病规律服药扣减"),
                        ("OPEN", 0.0, "首次开封登记启用日期"),
                        ("DISCARD", -1.0, "定期巡检清理过期批次"),
                    ][l_idx % 5]
                    fam_logs.append(
                        UsageLog(
                            family_id=fam.id,
                            batch_id=target_batch.id,
                            user_id=u_admin.id if l_idx % 2 == 0 else u_member.id,
                            patient_profile_id=p_elder.id if l_idx % 5 == 2 else (p_self.id if l_idx % 5 == 1 else None),
                            patient_name=p_elder.name if l_idx % 5 == 2 else (p_self.name if l_idx % 5 == 1 else None),
                            action_type=act_code,
                            delta=d_val,
                            note=l_note,
                            created_at=now - timedelta(days=150 - l_idx * 2, hours=(l_idx * 5) % 20),
                        )
                    )
                session.add_all(fam_logs)

                # Add 2 medication plans + 22 check-ins each per sample family (24 plans, 528 check-ins)
                for pl_idx, pl_med in enumerate(chronic_meds[:2]):
                    pl = MedicationPlan(
                        family_id=fam.id,
                        med_id=pl_med.id,
                        patient_profile_id=p_elder.id,
                        patient_name=p_elder.name,
                        title=f"{p_elder.name}日常用药：{pl_med.name[:16]}",
                        dose_amount=1.0,
                        dose_unit="片",
                        time_slot="08:00" if pl_idx == 0 else "19:30",
                        frequency="每日一次",
                        note="温水送服，按时记录",
                        is_active=True,
                        created_by=u_admin.id,
                        created_at=fam.created_at + timedelta(days=3),
                    )
                    session.add(pl)
                    session.flush()
                    for c_day in range(1, 23):
                        c_date = today - timedelta(days=c_day)
                        session.add(
                            MedicationCheckin(
                                plan_id=pl.id,
                                family_id=fam.id,
                                user_id=u_admin.id if c_day % 2 == 0 else u_member.id,
                                checkin_date=c_date,
                                deducted_amount=1.0,
                                note="规律服药已完成打卡",
                                created_at=datetime.combine(c_date, datetime.min.time()) + timedelta(hours=8 + pl_idx * 11),
                            )
                        )

                # Add 4 login audit logs per sample family
                for lg_i in range(4):
                    session.add(
                        LoginLog(
                            user_id=u_admin.id if lg_i % 2 == 0 else u_member.id,
                            login_method="password",
                            client_type="H5" if lg_i < 2 else "MP-WEIXIN",
                            ip_address=f"192.168.1.{20 + fam_idx + lg_i}",
                            success=True,
                            detail="密码与图形验证码校验通过",
                            created_at=now - timedelta(days=20 - lg_i * 4, hours=9),
                        )
                    )

        session.commit()

        summary = {
            "drug_catalog": session.scalar(select(func.count(DrugCatalog.id))) or 0,
            "families": session.scalar(select(func.count(Family.id))) or 0,
            "users": session.scalar(select(func.count(User.id))) or 0,
            "health_profiles": session.scalar(select(func.count(HealthProfile.id))) or 0,
            "medicines": session.scalar(select(func.count(Medicine.id))) or 0,
            "batches": session.scalar(select(func.count(Batch.id))) or 0,
            "usage_logs": session.scalar(select(func.count(UsageLog.id))) or 0,
            "medication_plans": session.scalar(select(func.count(MedicationPlan.id))) or 0,
            "medication_checkins": session.scalar(select(func.count(MedicationCheckin.id))) or 0,
            "login_logs": session.scalar(select(func.count(LoginLog.id))) or 0,
            "catalog_inserted": catalog_stats["inserted"],
        }
        summary["total_core_rows"] = sum(
            v for k, v in summary.items() if k != "catalog_inserted"
        )
        return summary
    finally:
        if owns_session:
            session.close()


def main() -> None:
    stats = seed_large_operational_data()
    print("=== 箱守千条级数据集扩充完成 ===")
    for key, val in stats.items():
        print(f"  {key}: {val}")


if __name__ == "__main__":
    main()
