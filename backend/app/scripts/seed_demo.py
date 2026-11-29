import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import shutil

from sqlalchemy import select

from app.database import Base, SessionLocal, engine, init_db
from app.models.auth_security import LoginLog
from app.models.batch import Batch
from app.models.family import Family
from app.models.health_profile import HealthProfile
from app.models.location_photo import LocationPhoto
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
from app.services.media_storage import (
    LOCATION_UPLOADS_DIR,
    MEDICINE_UPLOADS_DIR,
    ensure_upload_dirs,
)

DEMO_ASSETS_DIR = Path(__file__).resolve().parent / "demo_assets"


def _install_demo_photo(kind: str, filename: str) -> str | None:
    """Copy a bundled demo JPEG into backend/uploads/{kind}/ and return its static URL."""
    src = DEMO_ASSETS_DIR / kind / filename
    if not src.exists():
        return None
    ensure_upload_dirs()
    dest_dir = MEDICINE_UPLOADS_DIR if kind == "medicines" else LOCATION_UPLOADS_DIR
    dest_name = f"demo_{filename}"
    shutil.copy2(src, dest_dir / dest_name)
    return f"/uploads/{kind}/{dest_name}"


def seed_demo_data(reset: bool = False) -> None:
    """Populate demo users, shared family, 30 medicines with photos/pins, locations, plans, and logs."""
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
            from app.scripts.seed_large_dataset import seed_large_operational_data

            large_stats = seed_large_operational_data(db=db)
            print("演示数据已存在（admin 账号已存在）。如需重置请传入 --reset。")
            print(
                f"标准药品库（drug_catalog）：总计={large_stats['drug_catalog']} 条 | "
                f"出入库流水={large_stats['usage_logs']} 条 | "
                f"全库核心记录={large_stats['total_core_rows']} 条"
            )
            return

        family = Family(name="箱守演示家庭", invite_code="XS2026", warning_days=90)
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
            birth_date=date(1988, 4, 12),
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
            birth_date=date(1990, 8, 22),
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
            chronic_conditions=json.dumps(["高血压", "冠心病", "2型糖尿病"], ensure_ascii=False),
            special_status="慢病长期规律服药",
            notes="重点关注降压、控糖与心脏急救药品库存及效期",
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

        # 30 typical Chinese household medicines spanning all categories, locations,
        # target groups, expiry buckets, opened shelf-life, photos, and pin annotations.
        medicine_specs = [
            {
                "name": "布洛芬缓释胶囊",
                "barcode": "6901234560011",
                "approval_number": "国药准字H10900089",
                "category": "感冒解热",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 10,
                "photo_file": "fenbide.jpg",
                "pins": [
                    {"id": "p_ib1", "x": 30.0, "y": 42.0, "label": "高烧>38.5℃再吃 · 饭后1粒", "color": "red", "scale": 1.1},
                    {"id": "p_ib2", "x": 74.0, "y": 68.0, "label": "成人止痛退热主力", "color": "teal", "scale": 0.95},
                ],
                "leaflet": {
                    "indications": "用于缓解轻至中度疼痛（头痛、关节痛、牙痛、痛经）及感冒引起的发热。",
                    "dosage": "口服，成人一次 1 粒，一日 2 次（早晚各一次），整粒吞服勿咀嚼。",
                    "contraindications": "对阿司匹林或其他非甾体抗炎药过敏、活动期胃溃疡患者禁用；避免饮酒。",
                    "storage": "遮光、密封，于 25℃ 以下干燥处保存。",
                    "updated_at": today.isoformat(),
                },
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
                "photo_file": "eyedrop_sodium.jpg",
                "pins": [
                    {"id": "p_ey1", "x": 54.0, "y": 32.0, "label": "开封后仅28天有效", "color": "amber", "scale": 1.15},
                    {"id": "p_ey2", "x": 32.0, "y": 72.0, "label": "用完放回冰箱门上层", "color": "blue", "scale": 0.95},
                ],
                "leaflet": {
                    "indications": "缓解干燥综合征、干眼症及长时间用眼引起的眼部干涩、烧灼或异物感。",
                    "dosage": "滴眼，一次 1 滴，一日 5～6 次；滴瓶口勿接触睫毛或眼睑。",
                    "contraindications": "对本品任一成分过敏者禁用；戴软性隐形眼镜滴用前请先摘镜。",
                    "storage": "室温或冷藏避光保存，开封 4 周（28 天）后未用完须丢弃。",
                    "updated_at": today.isoformat(),
                },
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
                "photo_file": "meilin.jpg",
                "pins": [
                    {"id": "p_ml1", "x": 36.0, "y": 48.0, "label": "乐乐专用 · 摇匀后按体重喂", "color": "blue", "scale": 1.1},
                    {"id": "p_ml2", "x": 74.0, "y": 60.0, "label": "开封30天内用完", "color": "amber", "scale": 1.0},
                ],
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
                "photo_file": "mengtuoshi.jpg",
                "pins": [
                    {"id": "p_mt1", "x": 45.0, "y": 52.0, "label": "温水冲服 · 与其他药错开2h", "color": "teal", "scale": 1.05},
                ],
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
                "photo_file": "lianhua.jpg",
                "pins": [
                    {"id": "p_lh1", "x": 46.0, "y": 46.0, "label": "风热感冒初期 · 一次4粒", "color": "teal", "scale": 1.0},
                ],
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
                "photo_file": "anludiping.jpg",
                "pins": [
                    {"id": "p_al1", "x": 38.0, "y": 40.0, "label": "爸爸/爷爷降压 · 早饭后1片", "color": "blue", "scale": 1.15},
                    {"id": "p_al2", "x": 72.0, "y": 64.0, "label": "每日不可漏服", "color": "red", "scale": 1.0},
                ],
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
                "photo_file": "dianfu.jpg",
                "pins": [
                    {"id": "p_df1", "x": 38.0, "y": 54.0, "label": "仅限外用 · 切勿口服", "color": "red", "scale": 1.1},
                ],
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
                "photo_file": "shuangqiganjun.jpg",
                "pins": [
                    {"id": "p_sq1", "x": 50.0, "y": 46.0, "label": "40℃以下温水冲服", "color": "teal", "scale": 1.05},
                    {"id": "p_sq2", "x": 68.0, "y": 72.0, "label": "2~8℃冷藏保存", "color": "blue", "scale": 0.95},
                ],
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
                "photo_file": "asipilin.jpg",
                "pins": [
                    {"id": "p_as1", "x": 42.0, "y": 48.0, "label": "整片吞服勿掰开 · 老人慢病", "color": "red", "scale": 1.05},
                ],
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
                "photo_file": "lvleitading.jpg",
                "pins": [
                    {"id": "p_ll1", "x": 44.0, "y": 45.0, "label": "妈妈鼻炎 · 睡前1片", "color": "blue", "scale": 1.0},
                ],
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
                "photo_file": "vit_c.jpg",
                "pins": [
                    {"id": "p_vc1", "x": 40.0, "y": 48.0, "label": "泡水溶解后再喝 · 勿直接吞", "color": "amber", "scale": 1.0},
                ],
                "batches": [
                    {"qty": 3.0, "unit": "管", "expire_offset": 120, "note": "日常维C补充"},
                ],
            },
            # --- 12 additional household medicines for richer demo density ---
            {
                "name": "999感冒灵颗粒",
                "barcode": "6901234561015",
                "approval_number": "国药准字Z44021940",
                "category": "感冒解热",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 1,
                "photo_file": "999_ganmaoling.jpg",
                "pins": [
                    {"id": "p_999a", "x": 42.0, "y": 48.0, "label": "饭后温开水冲服1袋", "color": "teal", "scale": 1.05},
                    {"id": "p_999b", "x": 70.0, "y": 72.0, "label": "含对乙酰氨基酚勿叠加退烧药", "color": "red", "scale": 0.95},
                ],
                "batches": [
                    {"qty": 1.0, "unit": "盒", "expire_offset": 28, "note": "临期旧盒优先冲服"},
                    {"qty": 2.0, "unit": "盒", "expire_offset": 260, "note": "换季整盒备药"},
                ],
            },
            {
                "name": "云南白药气雾剂",
                "barcode": "6901234560196",
                "approval_number": "国药准字Z53021103",
                "category": "外伤消毒",
                "location": "随身急救包",
                "target_group": "成人通用",
                "min_stock": 1,
                "photo_file": "yunnan_baiyao.jpg",
                "pins": [
                    {"id": "p_yb1", "x": 45.0, "y": 54.0, "label": "外用禁口服 · 远离明火", "color": "red", "scale": 1.05},
                ],
                "batches": [
                    {"qty": 2.0, "unit": "瓶", "expire_offset": 180, "note": "跌打扭伤常备"},
                ],
            },
            {
                "name": "阿莫西林胶囊",
                "barcode": "6905863100949",
                "approval_number": "国药准字H14021902",
                "category": "感冒解热",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 1,
                "photo_file": "amoxicillin.jpg",
                "pins": [
                    {"id": "p_am1", "x": 50.0, "y": 40.0, "label": "处方抗生素 · 青霉素过敏禁用", "color": "red", "scale": 1.1},
                ],
                "batches": [
                    {"qty": 1.0, "unit": "盒", "expire_offset": -8, "note": "上季剩余过期消炎药待清理"},
                    {"qty": 2.0, "unit": "盒", "expire_offset": 210, "note": "医嘱备用"},
                ],
            },
            {
                "name": "星鲨维生素E软胶囊",
                "barcode": "6901234560202",
                "approval_number": "国药准字H35020242",
                "category": "维生素营养",
                "location": "餐厅营养角",
                "target_group": "成人通用",
                "min_stock": 1,
                "photo_file": "vit_e.jpg",
                "pins": [],
                "batches": [
                    {"qty": 2.0, "unit": "瓶", "expire_offset": 290, "note": "日常膳食补充"},
                ],
            },
            {
                "name": "奥美拉唑肠溶胶囊",
                "barcode": "6901234560219",
                "approval_number": "国药准字H20033444",
                "category": "消化肠胃",
                "location": "床头柜",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {"qty": 1.0, "unit": "盒", "expire_offset": 19, "note": "早餐前半小时空腹吞服"},
                    {"qty": 2.0, "unit": "盒", "expire_offset": 310, "note": "胃酸常备整盒"},
                ],
            },
            {
                "name": "藿香正气口服液",
                "barcode": "6901234560226",
                "approval_number": "国药准字Z11020374",
                "category": "消化肠胃",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {"qty": 1.0, "unit": "盒", "expire_offset": -22, "note": "夏季剩余已过期"},
                    {"qty": 2.0, "unit": "盒", "expire_offset": 195, "note": "防暑理气备药"},
                ],
            },
            {
                "name": "健胃消食片",
                "barcode": "6901234560233",
                "approval_number": "国药准字Z36021464",
                "category": "消化肠胃",
                "location": "餐厅营养角",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {"qty": 3.0, "unit": "盒", "expire_offset": 165, "note": "餐后积食嚼服"},
                ],
            },
            {
                "name": "复方甘草片",
                "barcode": "6901234560240",
                "approval_number": "国药准字H21022164",
                "category": "呼吸止咳",
                "location": "床头柜",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {"qty": 1.0, "unit": "瓶", "expire_offset": 52, "note": "含服镇咳，余量需补货"},
                ],
            },
            {
                "name": "盐酸二甲双胍缓释片",
                "barcode": "6901234560257",
                "approval_number": "国药准字H20023370",
                "category": "慢病常备",
                "location": "老人卧室药盒",
                "target_group": "老人慢病",
                "min_stock": 2,
                "batches": [
                    {"qty": 1.0, "unit": "盒", "expire_offset": 38, "note": "随晚餐整片吞服，待补货"},
                    {"qty": 1.0, "unit": "盒", "expire_offset": 240, "note": "老人控糖储备"},
                ],
            },
            {
                "name": "硝苯地平控释片",
                "barcode": "6901234560264",
                "approval_number": "国药准字J20180025",
                "category": "慢病常备",
                "location": "老人卧室药盒",
                "target_group": "老人慢病",
                "min_stock": 1,
                "batches": [
                    {"qty": 2.0, "unit": "盒", "expire_offset": 220, "note": "不可掰开研碎"},
                ],
            },
            {
                "name": "红霉素眼膏",
                "barcode": "6901234560271",
                "approval_number": "国药准字H41020137",
                "category": "五官眼科",
                "location": "冰箱冷藏层",
                "target_group": "成人通用",
                "min_stock": 1,
                "batches": [
                    {
                        "qty": 1.0,
                        "unit": "支",
                        "expire_offset": 260,
                        "opened_offset": -12,
                        "open_shelf_days": 30,
                        "note": "开封后30天内用完",
                    },
                ],
            },
            {
                "name": "小儿退热贴",
                "barcode": "6901234560288",
                "approval_number": None,
                "category": "儿童常备",
                "location": "儿童药箱",
                "target_group": "儿童专用",
                "min_stock": 4,
                "batches": [
                    {"qty": 4.0, "unit": "贴", "expire_offset": 68, "note": "儿童物理降温常备"},
                    {"qty": 8.0, "unit": "贴", "expire_offset": 330, "note": "备用整盒"},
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
        photo_count = 0

        for idx, spec in enumerate(medicine_specs):
            photo_url = (
                _install_demo_photo("medicines", spec["photo_file"])
                if spec.get("photo_file")
                else None
            )
            if photo_url:
                photo_count += 1
            pins_json = (
                json.dumps(spec["pins"], ensure_ascii=False)
                if spec.get("pins")
                else None
            )
            leaflet_json = (
                json.dumps(spec["leaflet"], ensure_ascii=False)
                if spec.get("leaflet")
                else None
            )

            med = Medicine(
                family_id=family.id,
                name=spec["name"],
                barcode=spec["barcode"],
                approval_number=spec["approval_number"],
                category=spec["category"],
                location=spec["location"],
                target_group=spec["target_group"],
                min_stock=spec["min_stock"],
                image_url=photo_url,
                photo_annotations=pins_json,
                leaflet_summary=leaflet_json,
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
                days_ago = max(1, 35 - idx)
                db.add(
                    UsageLog(
                        family_id=family.id,
                        batch_id=batch.id,
                        user_id=operator.id,
                        action_type="IN",
                        delta=b_spec["qty"],
                        note=b_spec["note"],
                        created_at=now - timedelta(days=days_ago, minutes=b_idx * 10),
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

        # Seed 3 storage location scene photos
        location_scene_specs = [
            (
                "客厅药箱",
                "living_cabinet.jpg",
                "电视柜左侧第二层白色双层药箱，常用感冒止痛药在顶层",
            ),
            (
                "冰箱冷藏层",
                "fridge_shelf.jpg",
                "冰箱门上层透明收纳盒，存放滴眼液与活菌益生菌",
            ),
            (
                "儿童药箱",
                "kids_drawer.jpg",
                "儿童房书桌旁浅色收纳箱，存放儿童专用退烧液与退热贴",
            ),
        ]
        location_photo_count = 0
        for loc_name, loc_file, loc_note in location_scene_specs:
            loc_url = _install_demo_photo("locations", loc_file)
            if loc_url:
                location_photo_count += 1
                db.add(
                    LocationPhoto(
                        family_id=family.id,
                        location_name=loc_name,
                        image_url=loc_url,
                        note=loc_note,
                        updated_at=now - timedelta(days=2),
                    )
                )

        # Rich 7-day OUT_FEFO & DISCARD history covering every family member (feeds Logs & Emergency Cards)
        db.add_all(
            [
                UsageLog(
                    family_id=family.id,
                    batch_id=created_batches_by_med["苯磺酸氨氯地平片"][0].id,
                    user_id=admin_user.id,
                    patient_profile_id=elder_profile.id,
                    patient_name=elder_profile.name,
                    action_type="OUT_FEFO",
                    delta=-1.0,
                    note="每日早餐后协助服降压药",
                    created_at=now - timedelta(days=6, hours=1),
                ),
                UsageLog(
                    family_id=family.id,
                    batch_id=created_batches_by_med["苯磺酸氨氯地平片"][0].id,
                    user_id=admin_user.id,
                    patient_profile_id=elder_profile.id,
                    patient_name=elder_profile.name,
                    action_type="OUT_FEFO",
                    delta=-1.0,
                    note="晨起监测血压 128/78 规律服药",
                    created_at=now - timedelta(days=4, hours=2),
                ),
                UsageLog(
                    family_id=family.id,
                    batch_id=created_batches_by_med["盐酸二甲双胍缓释片"][0].id,
                    user_id=admin_user.id,
                    patient_profile_id=elder_profile.id,
                    patient_name=elder_profile.name,
                    action_type="OUT_FEFO",
                    delta=-1.0,
                    note="晚餐随餐控糖服用",
                    created_at=now - timedelta(days=2, hours=5),
                ),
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
                    batch_id=created_batches_by_med["氯雷他定片"][0].id,
                    user_id=member_user.id,
                    patient_profile_id=member_profile.id,
                    patient_name=member_profile.name,
                    action_type="OUT_FEFO",
                    delta=-1.0,
                    note="睡前缓解过敏性鼻炎",
                    created_at=now - timedelta(days=1, hours=3),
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
                    batch_id=created_batches_by_med["双歧杆菌三联活菌散"][0].id,
                    user_id=member_user.id,
                    patient_profile_id=child_profile.id,
                    patient_name=child_profile.name,
                    action_type="OUT_FEFO",
                    delta=-1.0,
                    note="午饭后温水冲服益生菌",
                    created_at=now - timedelta(days=1, hours=6),
                ),
                UsageLog(
                    family_id=family.id,
                    batch_id=created_batches_by_med["999感冒灵颗粒"][0].id,
                    user_id=admin_user.id,
                    patient_profile_id=admin_profile.id,
                    patient_name=admin_profile.name,
                    action_type="OUT_FEFO",
                    delta=-1.0,
                    note="受凉咽痛先用临期袋装冲服",
                    created_at=now - timedelta(days=1, hours=4),
                ),
                UsageLog(
                    family_id=family.id,
                    batch_id=created_batches_by_med["维生素C泡腾片"][0].id,
                    user_id=member_user.id,
                    action_type="DISCARD",
                    delta=-1.0,
                    note="演示台账：早期受潮报废清理 1 管",
                    created_at=now - timedelta(days=5),
                ),
            ]
        )

        # Seed 5 active medication plans (created 10 days ago so 7d analytics charts fill cleanly)
        plan_created_at = now - timedelta(days=10)
        elder_bp_plan = MedicationPlan(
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
            created_at=plan_created_at,
        )
        elder_sugar_plan = MedicationPlan(
            family_id=family.id,
            med_id=created_meds_by_name["盐酸二甲双胍缓释片"].id,
            patient_profile_id=elder_profile.id,
            patient_name=elder_profile.name,
            title="晚间控糖缓释片",
            dose_amount=1.0,
            dose_unit="片",
            time_slot="18:30",
            frequency="每日一次",
            note="随晚餐整片吞服",
            is_active=True,
            created_by=admin_user.id,
            created_at=plan_created_at,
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
            created_at=plan_created_at,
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
            created_at=plan_created_at,
        )
        admin_vitc_plan = MedicationPlan(
            family_id=family.id,
            med_id=created_meds_by_name["维生素C泡腾片"].id,
            patient_profile_id=admin_profile.id,
            patient_name=admin_profile.name,
            title="日常维C泡腾片补充",
            dose_amount=1.0,
            dose_unit="片",
            time_slot="09:30",
            frequency="每日一次",
            note="温凉水泡腾溶解后饮用",
            is_active=True,
            created_by=admin_user.id,
            created_at=plan_created_at,
        )
        all_plans = [elder_bp_plan, elder_sugar_plan, child_plan, member_plan, admin_vitc_plan]
        db.add_all(all_plans)
        db.flush()

        # Seed realistic 6-day historical check-ins (today left open for live demo!)
        daily_completed_counts = {6: 4, 5: 5, 4: 3, 3: 5, 2: 4, 1: 5}
        for days_ago, count in daily_completed_counts.items():
            chk_date = today - timedelta(days=days_ago)
            chk_dt = datetime.combine(chk_date, datetime.min.time()) + timedelta(hours=19)
            for p_idx in range(count):
                plan = all_plans[p_idx]
                db.add(
                    MedicationCheckin(
                        plan_id=plan.id,
                        family_id=family.id,
                        user_id=admin_user.id if p_idx < 3 else member_user.id,
                        checkin_date=chk_date,
                        deducted_amount=plan.dose_amount,
                        note=f"按时打卡：{plan.title}",
                        created_at=chk_dt,
                    )
                )

        db.commit()

        from app.scripts.seed_large_dataset import seed_large_operational_data

        large_stats = seed_large_operational_data(db=db)

        print("=== 箱守（XiangShou）演示数据初始化完成 ===")
        print(f"家庭名称：{family.name} | 邀请码：{family.invite_code}")
        print("测试账号：admin / 123456（管理员），member / 123456（成员）")
        print(
            f"主演示家庭药品：{len(medicine_specs)} 种 | 批次数：{total_batches} 个 | "
            f"实物图：{photo_count} 张 | 位置实景：{location_photo_count} 张"
        )
        print(
            "效期分布："
            f"SAFE={status_counts[STATUS_SAFE]}, "
            f"WARNING={status_counts[STATUS_WARNING]}, "
            f"URGENT={status_counts[STATUS_URGENT]}, "
            f"EXPIRED={status_counts[STATUS_EXPIRED]}"
        )
        print(f"待补货药品：{low_stock_count} 种")
        print(
            f"全库规模：标准药库={large_stats['drug_catalog']} 条 | "
            f"出入库流水={large_stats['usage_logs']} 条 | "
            f"核心表总记录={large_stats['total_core_rows']} 条"
        )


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
