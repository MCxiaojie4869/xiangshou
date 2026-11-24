import argparse
from datetime import date, datetime, timedelta
import json

from sqlalchemy import select

from app.database import Base, SessionLocal, engine, init_db
from app.models.auth_security import LoginLog
from app.models.batch import Batch
from app.models.family import Family
from app.models.health_profile import HealthProfile
from app.models.medication_plan import MedicationCheckin, MedicationPlan
from app.models.medicine import Medicine
from app.models.usage_log import UsageLog
from app.models.user import User
from app.scripts.seed_catalog import seed_catalog_data
from app.security import hash_password
from app.services.expiry_engine import (
    STATUS_EXPIRED,
    STATUS_SAFE,
    STATUS_URGENT,
    STATUS_WARNING,
    compute_expiry_info,
)


def seed_demo_data(reset: bool = False) -> None:
    """Populate demo users, shared family, 18 household medicines, batches, and logs."""
    import app.models  # noqa: F401

    if reset:
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
    else:
        init_db()

    today = date.today()
    now = datetime.now()

    with SessionLocal() as db:
        catalog_stats = seed_catalog_data(db=db, reset=reset)
        existing_admin = db.scalar(select(User).where(User.username == "admin"))
        if existing_admin is not None:
            print("演示数据已存在（admin 账号已存在）。如需重置请传入 --reset。")
            print(
                f"标准药品库（drug_catalog）：新增={catalog_stats['inserted']} 条，库内总计={catalog_stats['total']} 条"
            )
            return

        family = Family(name="箱守演示家庭", invite_code="XS2026")
        db.add(family)
        db.flush()

        admin_user = User(
            username="admin",
            password_hash=hash_password("123456"),
            nickname="张医生（管理员）",
            phone="13800138000",
            email="admin@xiangshou.demo",
            gender="男",
            relation_label="家庭管家",
            bio="负责整理全家常备药箱与定期效期巡检",
            family_id=family.id,
            role="admin",
            last_login_at=now - timedelta(hours=2),
        )
        member_user = User(
            username="member",
            password_hash=hash_password("123456"),
            nickname="小李（家人）",
            phone="13900139000",
            gender="女",
            relation_label="妈妈",
            bio="关注家庭儿童常备退烧与外伤护理药品",
            family_id=family.id,
            role="member",
            last_login_at=now - timedelta(days=1),
        )
        db.add_all([admin_user, member_user])
        db.flush()

        admin_profile = HealthProfile(
            family_id=family.id,
            user_id=admin_user.id,
            name=admin_user.nickname,
            relation="家庭管家",
            gender="男",
            age_group="成人通用",
            allergies=json.dumps(["头孢类"], ensure_ascii=False),
            chronic_conditions=json.dumps([], ensure_ascii=False),
            special_status=None,
            notes="青霉素皮试阴性，头孢类慎用",
            is_managed=False,
        )
        member_profile = HealthProfile(
            family_id=family.id,
            user_id=member_user.id,
            name=member_user.nickname,
            relation="妈妈",
            gender="女",
            age_group="成人通用",
            allergies=json.dumps([], ensure_ascii=False),
            chronic_conditions=json.dumps(["过敏性鼻炎"], ensure_ascii=False),
            special_status=None,
            notes="换季易鼻炎发作",
            is_managed=False,
        )
        elder_profile = HealthProfile(
            family_id=family.id,
            user_id=None,
            name="张爷爷",
            relation="爷爷（代管）",
            gender="男",
            birth_date=date(1952, 6, 15),
            age_group="老人慢病",
            allergies=json.dumps(["磺胺类"], ensure_ascii=False),
            chronic_conditions=json.dumps(["高血压", "冠心病"], ensure_ascii=False),
            special_status="慢病长期规律服药",
            notes="重点关注降压与心脏急救药品库存及效期",
            is_managed=True,
        )
        child_profile = HealthProfile(
            family_id=family.id,
            user_id=None,
            name="乐乐（宝宝）",
            relation="孩子（代管）",
            gender="男",
            birth_date=date(2020, 9, 8),
            age_group="儿童专用",
            allergies=json.dumps(["青霉素类", "酒精过敏"], ensure_ascii=False),
            chronic_conditions=json.dumps([], ensure_ascii=False),
            special_status="儿童须按体重/年龄给药",
            notes="退烧首选儿童专用美林/对乙酰氨基酚滴剂，严禁使用含酒精敷料",
            is_managed=True,
        )
        db.add_all([admin_profile, member_profile, elder_profile, child_profile])
        db.add_all(
            [
                LoginLog(
                    user_id=admin_user.id,
                    login_method="password",
                    client_type="H5",
                    ip_address="127.0.0.1",
                    success=True,
                    detail="密码登录成功",
                    created_at=now - timedelta(hours=2),
                ),
                LoginLog(
                    user_id=member_user.id,
                    login_method="password",
                    client_type="mp-weixin",
                    ip_address="127.0.0.1",
                    success=True,
                    detail="密码登录成功",
                    created_at=now - timedelta(days=1),
                ),
            ]
        )
        db.flush()

        # 18 typical household medicines covering all categories, target groups,
        # expiry statuses, opened shelf-life conversion, FEFO multi-batch, and restock.
        medicine_specs = [
            {
                "name": "布洛芬缓释胶囊",
                "barcode": "6901234560011",
                "approval_number": "国药准字H10900089",
                "category": "感冒解热",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 10,
                "batches": [
                    {"qty": 6.0, "unit": "粒", "expire_offset": -15, "note": "旧批号过期胶囊"},
                    {"qty": 10.0, "unit": "粒", "expire_offset": 12, "note": "上月购入临近效期"},
                    {"qty": 20.0, "unit": "粒", "expire_offset": 240, "note": "新购入备药"},
                ],
            },
            {
                "name": "玻璃酸钠滴眼液",
                "barcode": "6901234560028",
                "approval_number": "国药准字H20150001",
                "category": "五官眼科",
                "location": "冰箱冷藏层",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {
                        "qty": 1.0,
                        "unit": "支",
                        "expire_offset": 300,
                        "opened_offset": -20,
                        "open_shelf_days": 28,
                        "note": "已开封使用中（开封后28天有效）",
                    },
                    {
                        "qty": 1.0,
                        "unit": "支",
                        "expire_offset": 320,
                        "note": "未开封备用支（可演示一键开封）",
                    },
                ],
            },
            {
                "name": "左氧氟沙星滴眼液",
                "barcode": "6901234560035",
                "approval_number": "国药准字H20041234",
                "category": "五官眼科",
                "location": "冰箱冷藏层",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {
                        "qty": 1.0,
                        "unit": "支",
                        "expire_offset": 200,
                        "opened_offset": -35,
                        "open_shelf_days": 28,
                        "note": "开封超28天已失效，待过期清理并补货",
                    },
                ],
            },
            {
                "name": "美林布洛芬混悬液",
                "barcode": "6901234560042",
                "approval_number": "国药准字H19991011",
                "category": "儿童常备",
                "location": "儿童药箱",
                "target_group": "儿童专用",
                "min_stock": 1,
                "batches": [
                    {
                        "qty": 1.0,
                        "unit": "瓶",
                        "expire_offset": 280,
                        "opened_offset": -15,
                        "open_shelf_days": 30,
                        "note": "儿童退烧已开封瓶（30天内用完）",
                    },
                    {
                        "qty": 1.0,
                        "unit": "瓶",
                        "expire_offset": 365,
                        "note": "未开封备用瓶",
                    },
                ],
            },
            {
                "name": "蒙脱石散",
                "barcode": "6901234560059",
                "approval_number": "国药准字H20000690",
                "category": "消化肠胃",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 5,
                "batches": [
                    {"qty": 4.0, "unit": "袋", "expire_offset": 25, "note": "零散待优先消耗"},
                    {"qty": 10.0, "unit": "袋", "expire_offset": 300, "note": "整盒补充"},
                ],
            },
            {
                "name": "连花清瘟胶囊",
                "barcode": "6901234560066",
                "approval_number": "国药准字Z20040063",
                "category": "感冒解热",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 12,
                "batches": [
                    {"qty": 12.0, "unit": "粒", "expire_offset": 55, "note": "余半盒临期关注"},
                    {"qty": 24.0, "unit": "粒", "expire_offset": 210, "note": "新盒入库"},
                ],
            },
            {
                "name": "苯磺酸氨氯地平片",
                "barcode": "6901234560073",
                "approval_number": "国药准字H10950224",
                "category": "慢病常备",
                "location": "老人卧室药盒",
                "target_group": "老人慢病",
                "min_stock": 14,
                "batches": [
                    {"qty": 14.0, "unit": "片", "expire_offset": 45, "note": "两周降压药余量"},
                    {"qty": 28.0, "unit": "片", "expire_offset": 320, "note": "常规月度储备"},
                ],
            },
            {
                "name": "碘伏消毒液",
                "barcode": "6901234560080",
                "approval_number": None,
                "category": "外伤消毒",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {
                        "qty": 2.0,
                        "unit": "瓶",
                        "expire_offset": 300,
                        "opened_offset": -10,
                        "open_shelf_days": 90,
                        "note": "开封后90天有效",
                    },
                ],
            },
            {
                "name": "莫匹罗星软膏",
                "barcode": "6901234560097",
                "approval_number": "国药准字H10930064",
                "category": "外伤消毒",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {"qty": 1.0, "unit": "支", "expire_offset": -10, "note": "已过包装效期"},
                ],
            },
            {
                "name": "双歧杆菌三联活菌散",
                "barcode": "6901234560103",
                "approval_number": "国药准字S10970105",
                "category": "消化肠胃",
                "location": "冰箱冷藏层",
                "target_group": "儿童专用",
                "min_stock": 6,
                "batches": [
                    {"qty": 6.0, "unit": "袋", "expire_offset": 150, "note": "冷藏益生菌"},
                ],
            },
            {
                "name": "防水创可贴",
                "barcode": "6901234560110",
                "approval_number": None,
                "category": "外伤消毒",
                "location": "随身急救包",
                "target_group": "成人通用",
                "min_stock": 10,
                "batches": [
                    {"qty": 8.0, "unit": "片", "expire_offset": 400, "note": "外出常备余8片"},
                ],
            },
            {
                "name": "小儿氨酚黄那敏颗粒",
                "barcode": "6901234560127",
                "approval_number": "国药准字H44024056",
                "category": "儿童常备",
                "location": "儿童药箱",
                "target_group": "儿童专用",
                "min_stock": 1,
                "batches": [
                    {"qty": 1.0, "unit": "盒", "expire_offset": 75, "note": "剩余1盒需备货"},
                ],
            },
            {
                "name": "阿司匹林肠溶片",
                "barcode": "6901234560134",
                "approval_number": "国药准字HJ20160685",
                "category": "慢病常备",
                "location": "老人卧室药盒",
                "target_group": "老人慢病",
                "min_stock": 2,
                "batches": [
                    {"qty": 1.0, "unit": "盒", "expire_offset": 180, "note": "低库存触发补货"},
                ],
            },
            {
                "name": "对乙酰氨基酚片",
                "barcode": "6901234560141",
                "approval_number": "国药准字H31021455",
                "category": "感冒解热",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 8,
                "batches": [
                    {"qty": 20.0, "unit": "片", "expire_offset": 270, "note": "常规退热备用"},
                ],
            },
            {
                "name": "氯雷他定片",
                "barcode": "6901234560158",
                "approval_number": "国药准字H20040129",
                "category": "抗过敏",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 6,
                "batches": [
                    {"qty": 12.0, "unit": "片", "expire_offset": 260, "note": "换季抗过敏常备"},
                ],
            },
            {
                "name": "盐酸西替利嗪滴剂",
                "barcode": "6901234560165",
                "approval_number": "国药准字H20140021",
                "category": "抗过敏",
                "location": "儿童药箱",
                "target_group": "儿童专用",
                "min_stock": 1,
                "batches": [
                    {"qty": 2.0, "unit": "瓶", "expire_offset": 70, "note": "儿童抗过敏备药"},
                ],
            },
            {
                "name": "氨溴索口服溶液",
                "barcode": "6901234560172",
                "approval_number": "国药准字H20031314",
                "category": "呼吸止咳",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {"qty": 2.0, "unit": "瓶", "expire_offset": 190, "note": "祛痰止咳常备"},
                ],
            },
            {
                "name": "维生素C泡腾片",
                "barcode": "6901234560189",
                "approval_number": "国药准字H20057198",
                "category": "维生素营养",
                "location": "餐厅营养角",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {"qty": 3.0, "unit": "管", "expire_offset": 120, "note": "日常维C补充"},
                ],
            },
        ]

        created_batches_by_med: dict[str, list[Batch]] = {}
        created_meds_by_name: dict[str, Medicine] = {}
        status_counts = {
            STATUS_SAFE: 0,
            STATUS_WARNING: 0,
            STATUS_URGENT: 0,
            STATUS_EXPIRED: 0,
        }
        low_stock_count = 0
        total_batches = 0

        for idx, spec in enumerate(medicine_specs):
            med = Medicine(
                family_id=family.id,
                name=spec["name"],
                barcode=spec["barcode"],
                approval_number=spec["approval_number"],
                category=spec["category"],
                location=spec["location"],
                target_group=spec["target_group"],
                min_stock=spec["min_stock"],
            )
            db.add(med)
            db.flush()
            created_meds_by_name[spec["name"]] = med

            med_batches: list[Batch] = []
            available_qty = 0.0
            for b_idx, b_spec in enumerate(spec["batches"]):
                expire_date = today + timedelta(days=b_spec["expire_offset"])
                opened_at = (
                    today + timedelta(days=b_spec["opened_offset"])
                    if "opened_offset" in b_spec
                    else None
                )
                open_shelf_days = b_spec.get("open_shelf_days")
                _, _, b_status = compute_expiry_info(
                    expire_date=expire_date,
                    opened_at=opened_at,
                    open_shelf_days=open_shelf_days,
                    today=today,
                )

                batch = Batch(
                    med_id=med.id,
                    qty=b_spec["qty"],
                    unit=b_spec["unit"],
                    expire_date=expire_date,
                    opened_at=opened_at,
                    open_shelf_days=open_shelf_days,
                    status=b_status,
                )
                db.add(batch)
                db.flush()
                med_batches.append(batch)

                total_batches += 1
                status_counts[b_status] += 1
                if b_status != STATUS_EXPIRED:
                    available_qty += b_spec["qty"]

                operator = admin_user if (idx + b_idx) % 2 == 0 else member_user
                db.add(
                    UsageLog(
                        family_id=family.id,
                        batch_id=batch.id,
                        user_id=operator.id,
                        action_type="IN",
                        delta=b_spec["qty"],
                        note=b_spec["note"],
                        created_at=now - timedelta(days=30 - idx, minutes=b_idx * 10),
                    )
                )

                if opened_at is not None and open_shelf_days is not None:
                    db.add(
                        UsageLog(
                            family_id=family.id,
                            batch_id=batch.id,
                            user_id=operator.id,
                            action_type="OPEN",
                            delta=0.0,
                            note=f"标记开封，开封后有效 {open_shelf_days} 天",
                            created_at=datetime.combine(opened_at, datetime.min.time())
                            + timedelta(hours=9),
                        )
                    )

            if available_qty <= spec["min_stock"]:
                low_stock_count += 1
            created_batches_by_med[spec["name"]] = med_batches

        # Add sample OUT_FEFO and DISCARD historical ledger entries so all 4 log types appear.
        db.add_all(
            [
                UsageLog(
                    family_id=family.id,
                    batch_id=created_batches_by_med["布洛芬缓释胶囊"][1].id,
                    user_id=member_user.id,
                    patient_profile_id=member_profile.id,
                    patient_name=member_profile.name,
                    action_type="OUT_FEFO",
                    delta=-2.0,
                    note="夜间发热应急取用",
                    created_at=now - timedelta(days=3),
                ),
                UsageLog(
                    family_id=family.id,
                    batch_id=created_batches_by_med["蒙脱石散"][0].id,
                    user_id=admin_user.id,
                    patient_profile_id=child_profile.id,
                    patient_name=child_profile.name,
                    action_type="OUT_FEFO",
                    delta=-2.0,
                    note="肠胃不适 FEFO 优先消耗近效期批次",
                    created_at=now - timedelta(days=2),
                ),
                UsageLog(
                    family_id=family.id,
                    batch_id=created_batches_by_med["维生素C泡腾片"][0].id,
                    user_id=member_user.id,
                    action_type="DISCARD",
                    delta=-1.0,
                    note="演示台账：早期受潮报废清理 1 管",
                    created_at=now - timedelta(days=1),
                ),
            ]
        )

        # Seed 2 demo daily medication plans and 1 historical check-in for elder streak.
        elder_plan = MedicationPlan(
            family_id=family.id,
            med_id=created_meds_by_name["苯磺酸氨氯地平片"].id,
            patient_profile_id=elder_profile.id,
            patient_name=elder_profile.name,
            title="每日早餐后降压药",
            dose_amount=1.0,
            dose_unit="片",
            time_slot="08:00",
            frequency="每日一次",
            note="早餐后温水送服，按医嘱监测血压",
            is_active=True,
            created_by=admin_user.id,
        )
        child_plan = MedicationPlan(
            family_id=family.id,
            med_id=created_meds_by_name["双歧杆菌三联活菌散"].id,
            patient_profile_id=child_profile.id,
            patient_name=child_profile.name,
            title="午饭后益生菌调理",
            dose_amount=1.0,
            dose_unit="袋",
            time_slot="12:30",
            frequency="每日一次",
            note="温水冲服，避免与热水同服",
            is_active=True,
            created_by=admin_user.id,
        )
        member_plan = MedicationPlan(
            family_id=family.id,
            med_id=created_meds_by_name["氯雷他定片"].id,
            patient_profile_id=member_profile.id,
            patient_name=member_profile.name,
            title="换季抗过敏每日一粒",
            dose_amount=1.0,
            dose_unit="片",
            time_slot="21:00",
            frequency="每日一次",
            note="睡前温水送服",
            is_active=True,
            created_by=member_user.id,
        )
        db.add_all([elder_plan, child_plan, member_plan])
        db.flush()
        db.add(
            MedicationCheckin(
                plan_id=elder_plan.id,
                family_id=family.id,
                user_id=admin_user.id,
                checkin_date=today - timedelta(days=1),
                deducted_amount=1.0,
                note="昨日早餐后按时打卡服药",
                created_at=now - timedelta(days=1),
            )
        )

        db.commit()

        print("=== 箱守（XiangShou）演示数据初始化完成 ===")
        print(f"家庭名称：{family.name} | 邀请码：{family.invite_code}")
        print("测试账号：admin / 123456（管理员），member / 123456（成员）")
        print(f"药品总数：{len(medicine_specs)} 种 | 批次数：{total_batches} 个")
        print(
            "效期分布："
            f"SAFE={status_counts[STATUS_SAFE]}, "
            f"WARNING={status_counts[STATUS_WARNING]}, "
            f"URGENT={status_counts[STATUS_URGENT]}, "
            f"EXPIRED={status_counts[STATUS_EXPIRED]}"
        )
        print(f"待补货药品：{low_stock_count} 种")
        print(f"标准药品库：{catalog_stats['total']} 条（新增 {catalog_stats['inserted']} 条）")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed XiangShou Phase 1 demo dataset.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop and recreate all tables before seeding demo data.",
    )
    args = parser.parse_args()
    seed_demo_data(reset=args.reset)


if __name__ == "__main__":
    main()
