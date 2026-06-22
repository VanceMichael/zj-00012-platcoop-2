import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import date, timedelta
from sqlalchemy.orm import Session

from app.database import engine, Base, SessionLocal
from app.models import (
    Platform, Merchant, CooperationProject, ProjectMerchant,
    SupportPolicy, Transaction, MerchantScale, PolicyType, SettlementCycle
)


def init_data():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()

    try:
        print("=" * 60)
        print("开始初始化数据...")
        print("=" * 60)

        platform = Platform(
            name="协同共赢电商平台",
            description="工信部七部门联合指导下的平台经济示范平台，致力于大中小企业协同共赢"
        )
        db.add(platform)
        db.flush()
        print(f"[平台] 创建: {platform.name} (ID={platform.id})")

        merchants_data = [
            {"name": "华北大宗商贸有限公司", "scale": MerchantScale.LARGE, "contact": "张总", "phone": "13800000001"},
            {"name": "华东品牌连锁集团", "scale": MerchantScale.LARGE, "contact": "李总", "phone": "13800000002"},
            {"name": "中原特色食品有限公司", "scale": MerchantScale.MEDIUM, "contact": "王经理", "phone": "13800000003"},
            {"name": "南方家居用品公司", "scale": MerchantScale.MEDIUM, "contact": "赵经理", "phone": "13800000004"},
            {"name": "小城手工艺品店", "scale": MerchantScale.SMALL, "contact": "孙老板", "phone": "13800000005"},
            {"name": "老街农副产品经营部", "scale": MerchantScale.SMALL, "contact": "周老板", "phone": "13800000006"},
            {"name": "张阿姨手工面食坊", "scale": MerchantScale.MICRO, "contact": "张阿姨", "phone": "13800000007"},
            {"name": "小李便民水果摊", "scale": MerchantScale.MICRO, "contact": "小李", "phone": "13800000008"},
            {"name": "王姐社区裁缝铺", "scale": MerchantScale.MICRO, "contact": "王姐", "phone": "13800000009"},
        ]

        merchants = {}
        for m_data in merchants_data:
            m = Merchant(**m_data)
            db.add(m)
            db.flush()
            scale_label = {"large": "大型", "medium": "中型", "small": "小型", "micro": "微型"}
            print(f"[商家] 创建: {m.name} [{scale_label[m.scale.value]}] (ID={m.id})")
            merchants[m.scale.value] = merchants.get(m.scale.value, []) + [m]

        today = date.today()
        project = CooperationProject(
            platform_id=platform.id,
            name="2026年度平台商家协同共赢计划",
            platform_profit_ratio=0.10,
            merchant_profit_ratio=0.90,
            settlement_cycle=SettlementCycle.MONTHLY,
            description="落实七部门文件精神，平台让利，扶持中小微商家发展",
            start_date=today.replace(day=1),
            end_date=None
        )
        db.add(project)
        db.flush()
        print(f"[项目] 创建: {project.name} (ID={project.id}, 平台分润10%, 商家分润90%, 月结)")

        all_merchants = [m for scale_list in merchants.values() for m in scale_list]
        for m in all_merchants:
            pm = ProjectMerchant(project_id=project.id, merchant_id=m.id, is_active=True)
            db.add(pm)
        db.flush()
        print(f"[项目] {len(all_merchants)} 家商家已加入项目")

        policies_data = [
            {
                "name": "小微商家佣金减免政策",
                "policy_type": PolicyType.COMMISSION_REDUCTION,
                "target_scale": MerchantScale.MICRO,
                "commission_discount": 0.0,
                "traffic_quota": 0.0,
                "cash_subsidy_amount": 0.0,
                "min_transaction_amount": 0.0,
                "max_transaction_amount": None,
                "start_date": today.replace(day=1),
                "end_date": None,
                "description": "对微型商家实行100%佣金减免（0佣金）"
            },
            {
                "name": "小微商家月度现金补贴",
                "policy_type": PolicyType.CASH_SUBSIDY,
                "target_scale": MerchantScale.MICRO,
                "commission_discount": 1.0,
                "traffic_quota": 0.0,
                "cash_subsidy_amount": 500.0,
                "min_transaction_amount": 1000.0,
                "max_transaction_amount": None,
                "start_date": today.replace(day=1),
                "end_date": None,
                "description": "月流水超过1000元的微型商家，额外补贴500元"
            },
            {
                "name": "小型商家佣金减半政策",
                "policy_type": PolicyType.COMMISSION_REDUCTION,
                "target_scale": MerchantScale.SMALL,
                "commission_discount": 0.5,
                "traffic_quota": 0.0,
                "cash_subsidy_amount": 0.0,
                "min_transaction_amount": 0.0,
                "max_transaction_amount": None,
                "start_date": today.replace(day=1),
                "end_date": None,
                "description": "对小型商家佣金减半（5%）"
            },
            {
                "name": "中小商家流量扶持计划",
                "policy_type": PolicyType.TRAFFIC_SUBSIDY,
                "target_scale": None,
                "commission_discount": 1.0,
                "traffic_quota": 2000.0,
                "cash_subsidy_amount": 0.0,
                "min_transaction_amount": 5000.0,
                "max_transaction_amount": 50000.0,
                "start_date": today.replace(day=1),
                "end_date": None,
                "description": "月流水5000-50000元的商家，给予2000元流量扶持额度"
            },
        ]

        policies = []
        for p_data in policies_data:
            p = SupportPolicy(project_id=project.id, **p_data)
            db.add(p)
            db.flush()
            print(f"[政策] 创建: {p.name} [类型:{p.policy_type.value}] (ID={p.id})")
            policies.append(p)

        transactions_data = [
            {"merchant": merchants["large"][0], "order_no": "ORD20260601001", "amount": 125000.00, "day_offset": 1, "desc": "华北大宗6月批发订单1"},
            {"merchant": merchants["large"][0], "order_no": "ORD20260605002", "amount": 98000.00, "day_offset": 5, "desc": "华北大宗6月批发订单2"},
            {"merchant": merchants["large"][1], "order_no": "ORD20260603003", "amount": 156000.00, "day_offset": 3, "desc": "华东连锁6月零售订单"},
            {"merchant": merchants["medium"][0], "order_no": "ORD20260602004", "amount": 28000.00, "day_offset": 2, "desc": "中原食品6月特色食品订单"},
            {"merchant": merchants["medium"][0], "order_no": "ORD20260610005", "amount": 15000.00, "day_offset": 10, "desc": "中原食品6月补货订单"},
            {"merchant": merchants["medium"][1], "order_no": "ORD20260608006", "amount": 32000.00, "day_offset": 8, "desc": "南方家居618促销订单"},
            {"merchant": merchants["small"][0], "order_no": "ORD20260604007", "amount": 8500.00, "day_offset": 4, "desc": "小城手工艺品端午礼盒订单"},
            {"merchant": merchants["small"][0], "order_no": "ORD20260612008", "amount": 3200.00, "day_offset": 12, "desc": "小城手工艺品散客订单"},
            {"merchant": merchants["small"][1], "order_no": "ORD20260606009", "amount": 12000.00, "day_offset": 6, "desc": "老街农副产品社区团购"},
            {"merchant": merchants["micro"][0], "order_no": "ORD20260601010", "amount": 2800.00, "day_offset": 1, "desc": "张阿姨面食坊6月第一周订单（踩扶持门槛）"},
            {"merchant": merchants["micro"][0], "order_no": "ORD20260608011", "amount": 1800.00, "day_offset": 8, "desc": "张阿姨面食坊6月第二周订单"},
            {"merchant": merchants["micro"][0], "order_no": "ORD20260615012", "amount": 1200.00, "day_offset": 15, "desc": "张阿姨面食坊6月第三周订单"},
            {"merchant": merchants["micro"][1], "order_no": "ORD20260603013", "amount": 800.00, "day_offset": 3, "desc": "小李水果摊零售订单（未达补贴门槛）"},
            {"merchant": merchants["micro"][1], "order_no": "ORD20260610014", "amount": 600.00, "day_offset": 10, "desc": "小李水果摊零售订单"},
            {"merchant": merchants["micro"][2], "order_no": "ORD20260605015", "amount": 2200.00, "day_offset": 5, "desc": "王姐裁缝铺社区团体定制（踩扶持门槛）"},
            {"merchant": merchants["micro"][2], "order_no": "ORD20260612016", "amount": 1500.00, "day_offset": 12, "desc": "王姐裁缝铺散客改衣订单"},
        ]

        for t_data in transactions_data:
            tx_date = today.replace(day=1) + timedelta(days=t_data["day_offset"])
            tx = Transaction(
                project_id=project.id,
                merchant_id=t_data["merchant"].id,
                order_no=t_data["order_no"],
                amount=t_data["amount"],
                transaction_date=tx_date,
                description=t_data["desc"]
            )
            db.add(tx)
            db.flush()
            print(f"[流水] {tx.order_no} | {t_data['merchant'].name[:10]:12s} | ¥{tx.amount:>10,.2f} | {tx_date}")

        db.commit()

        print("=" * 60)
        print(f"初始化完成！")
        print(f"  - 平台: 1 个")
        print(f"  - 商家: {len(all_merchants)} 家 (大型{len(merchants['large'])} 中型{len(merchants['medium'])} 小型{len(merchants['small'])} 微型{len(merchants['micro'])})")
        print(f"  - 合作项目: 1 个")
        print(f"  - 扶持政策: {len(policies)} 条")
        print(f"  - 交易流水: {len(transactions_data)} 条")
        print("=" * 60)

    except Exception as e:
        db.rollback()
        print(f"初始化失败: {e}")
        import traceback
        traceback.print_exc()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    init_data()
