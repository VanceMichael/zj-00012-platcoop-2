import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import date
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    Merchant, CooperationProject, Settlement, Transaction,
    MerchantScale, SettlementStatus, PolicyType
)
from app.services import settlement_service, settlement_workflow, statistics_service


def print_header(title):
    line = "=" * 70
    print(f"\n{line}")
    print(f"  {title}")
    print(f"{line}")


def print_subheader(title):
    print(f"\n  --- {title} ---")


def money(v):
    return f"¥{v:>12,.2f}"


def scale_label(s):
    return {"large": "大型", "medium": "中型", "small": "小型", "micro": "微型"}.get(s.value, s.value)


def status_label(s):
    return {
        "pending_reconciliation": "待对账",
        "confirmed": "已确认",
        "paid": "已支付",
        "appealed": "申诉中",
        "suspended": "已作废"
    }.get(s.value, s.value)


def demo_normal_settlement(db: Session):
    print_header("第一部分：正常结算流程演示")

    project = db.query(CooperationProject).first()
    print(f"\n  合作项目: {project.name}")
    print(f"  分润规则: 平台 {project.platform_profit_ratio*100:.0f}% / 商家 {project.merchant_profit_ratio*100:.0f}%")
    print(f"  结算周期: 月度结算")

    print_subheader("1. 参与商家及其本期交易流水")
    merchants = db.query(Merchant).order_by(Merchant.scale, Merchant.id).all()
    for m in merchants:
        txs = db.query(Transaction).filter(
            Transaction.merchant_id == m.id,
            Transaction.project_id == project.id
        ).all()
        total = sum(t.amount for t in txs)
        print(f"    [{scale_label(m.scale):4s}] {m.name:20s}  流水{len(txs):2d}笔  合计 {money(total)}")

    print_subheader("2. 批量生成月度结算单（自动防止重复结算）")
    settlements = settlement_service.generate_settlements_for_project(db, project.id, date.today())
    print(f"    成功生成 {len(settlements)} 张结算单")

    print_subheader("3. 验证重复结算防护")
    dup_result = settlement_service.generate_settlements_for_project(db, project.id, date.today())
    print(f"    再次触发生成，返回 {len(dup_result)} 张（应为0，已防重复）")

    print_subheader("4. 各商家结算明细（含扶持政策应用）")
    scale_names = {MerchantScale.MICRO: "【小微重点扶持】", MerchantScale.SMALL: "【小型扶持】"}
    for s in settlements:
        merchant = db.query(Merchant).filter(Merchant.id == s.merchant_id).first()
        prefix = scale_names.get(merchant.scale, "")
        print(f"\n    {prefix}{merchant.name} ({scale_label(merchant.scale)})")
        print(f"      结算单号: {s.settlement_no}  状态: {status_label(s.status)}")
        print(f"      账期: {s.period_start} ~ {s.period_end}")
        print(f"      交易总额:           {money(s.total_transaction_amount)}")
        print(f"      平台应分(10%):      {money(s.platform_share)}")
        print(f"      商家应得(90%):      {money(s.merchant_share)}")
        print(f"      佣金:               {money(s.commission_amount)}")
        if s.policy_items:
            print(f"      ┌── 命中扶持政策 ──────────────────────────────┐")
            for pi in s.policy_items:
                print(f"      │  {pi.description}")
            print(f"      └─────────────────────────────────────────────┘")
        print(f"      政策减免合计:       {money(s.policy_discount_amount)}")
        print(f"      现金补贴:           {money(s.cash_subsidy_amount)}")
        print(f"      流量扶持(非现金):   {money(s.traffic_quota_amount)}")
        print(f"      补贴合计(现金):     {money(s.subsidy_amount)}")
        print(f"      非现金权益合计:     {money(s.non_cash_benefit_amount)}")
        print(f"      ──────────────────────────────────────────")
        print(f"      商家最终应收:       {money(s.final_merchant_receivable)}")
        print(f"      平台最终应收(账面): {money(s.final_platform_receivable)}")
        print(f"      平台现金应收:       {money(s.platform_cash_receivable)}  (负数应收不计入收款口径)")
        print(f"      平台现金应付:       {money(s.platform_cash_payable)}  (补贴大于佣金时的倒付部分)")

    print_subheader("5. 账期状态流转：待对账 → 已确认 → 已支付")
    sample_settlement = settlements[0]
    sample_merchant = db.query(Merchant).filter(Merchant.id == sample_settlement.merchant_id).first()
    print(f"    以 [{scale_label(sample_merchant.scale)}] {sample_merchant.name} 为例:")
    print(f"      当前状态: {status_label(sample_settlement.status)}")

    confirmed = settlement_workflow.confirm_settlement(db, sample_settlement.id)
    print(f"      → 商家确认对账: {status_label(confirmed.status)}")

    paid = settlement_workflow.pay_settlement(db, confirmed.id)
    print(f"      → 平台完成支付: {status_label(paid.status)} (支付时间: {paid.paid_at.strftime('%Y-%m-%d %H:%M')})")

    print_subheader("6. 其余商家批量确认（保留1个小微商家不支付，用于申诉演示）")
    paid_count = 0
    appeal_target_id = None
    for s in settlements[1:]:
        m = db.query(Merchant).filter(Merchant.id == s.merchant_id).first()
        c = settlement_workflow.confirm_settlement(db, s.id)
        if c:
            if m.scale == MerchantScale.MICRO and appeal_target_id is None:
                appeal_target_id = s.id
                print(f"      [{scale_label(m.scale)}] {m.name}: 确认但暂不支付（留作申诉演示）")
            else:
                p = settlement_workflow.pay_settlement(db, c.id)
                if p:
                    paid_count += 1
    print(f"    已完成 {paid_count + 1} 张结算单全流程，1 张留作申诉演示")

    return settlements, appeal_target_id


def demo_appeal_recalculation(db: Session, appeal_target_id: int):
    print_header("第二部分：申诉与重算流程演示")

    appeal_settlement = db.query(Settlement).filter(Settlement.id == appeal_target_id).first()
    if not appeal_settlement:
        print("  未找到申诉目标结算单，跳过申诉演示")
        return
    appeal_merchant = db.query(Merchant).filter(Merchant.id == appeal_settlement.merchant_id).first()

    print(f"\n  场景：{appeal_merchant.name} 对本期结算金额有异议，发起申诉")

    print_subheader("1. 商家发起申诉（结算单挂起）")
    print(f"    结算单号: {appeal_settlement.settlement_no}")
    print(f"    申诉前状态: {status_label(appeal_settlement.status)}")
    appealed = settlement_workflow.appeal_settlement(
        db, appeal_settlement.id,
        reason="6月15日订单金额有误，少计了500元团购收入，且补贴500元未足额发放"
    )
    print(f"    申诉后状态: {status_label(appealed.status)}")
    print(f"    申诉理由: {appealed.appeal_reason}")

    print_subheader("2. 平台核实：确有遗漏的500元流水，需补录并重算")
    new_tx = Transaction(
        project_id=appeal_settlement.project_id,
        merchant_id=appeal_merchant.id,
        order_no="ORD20260620APPEAL",
        amount=500.00,
        transaction_date=date.today().replace(day=20),
        description="[申诉补录] 6月社区团购漏记订单"
    )
    db.add(new_tx)
    db.commit()
    print(f"    已补录流水: {new_tx.order_no} | {money(new_tx.amount)}")

    print_subheader("3. 申诉处理：触发重算，原结算单作废，生成新结算单")
    resolved = settlement_workflow.resolve_appeal(
        db, appeal_settlement.id,
        result="申诉成立，补录遗漏订单500元并重新计算结算金额",
        need_recalculate=True
    )

    print_subheader("4. 重算前后对比")
    old = db.query(Settlement).filter(Settlement.id == appeal_settlement.id).first()
    new = db.query(Settlement).filter(Settlement.id == resolved.id).first()
    print(f"    {'项目':<22s} {'重算前':>15s} {'重算后':>15s} {'变化':>15s}")
    print(f"    {'─'*67}")
    print(f"    {'状态':<22s} {status_label(old.status):>15s} {status_label(new.status):>15s} {'─':>15s}")
    print(f"    {'版本号':<22s} {'v'+str(old.version):>15s} {'v'+str(new.version):>15s} {'+1':>15s}")
    print(f"    {'交易总额':<22s} {money(old.total_transaction_amount):>15s} {money(new.total_transaction_amount):>15s} {money(new.total_transaction_amount-old.total_transaction_amount):>15s}")
    print(f"    {'商家应得(90%)':<22s} {money(old.merchant_share):>15s} {money(new.merchant_share):>15s} {money(new.merchant_share-old.merchant_share):>15s}")
    print(f"    {'政策减免':<22s} {money(old.policy_discount_amount):>15s} {money(new.policy_discount_amount):>15s} {money(new.policy_discount_amount-old.policy_discount_amount):>15s}")
    print(f"    {'现金补贴':<22s} {money(old.cash_subsidy_amount):>15s} {money(new.cash_subsidy_amount):>15s} {money(new.cash_subsidy_amount-old.cash_subsidy_amount):>15s}")
    print(f"    {'流量扶持(非现金)':<22s} {money(old.traffic_quota_amount):>15s} {money(new.traffic_quota_amount):>15s} {money(new.traffic_quota_amount-old.traffic_quota_amount):>15s}")
    print(f"    {'商家最终应收':<22s} {money(old.final_merchant_receivable):>15s} {money(new.final_merchant_receivable):>15s} {money(new.final_merchant_receivable-old.final_merchant_receivable):>15s}")
    print(f"    {'平台现金应收':<22s} {money(old.platform_cash_receivable):>15s} {money(new.platform_cash_receivable):>15s} {money(new.platform_cash_receivable-old.platform_cash_receivable):>15s}")
    print(f"    {'平台现金应付':<22s} {money(old.platform_cash_payable):>15s} {money(new.platform_cash_payable):>15s} {money(new.platform_cash_payable-old.platform_cash_payable):>15s}")

    print_subheader("5. 新结算单命中的扶持政策")
    for pi in new.policy_items:
        print(f"    {pi.description}")

    print_subheader("6. 完成申诉后结算单流程：确认 → 支付")
    confirmed = settlement_workflow.confirm_settlement(db, new.id)
    paid = settlement_workflow.pay_settlement(db, confirmed.id)
    print(f"    新结算单最终状态: {status_label(paid.status)}")
    print(f"    原结算单状态: {status_label(old.status)}（已作废，不参与统计）")


def demo_statistics(db: Session):
    print_header("第三部分：扶持政策效果统计分析")

    print_subheader("1. 按商家规模统计扶持力度")
    stats = statistics_service.statistics_by_merchant_scale(db)
    print(f"    {'规模':<8s} {'商家数':>6s} {'交易总额':>14s} {'商家应收':>14s} {'平台现金收':>14s} {'平台现金付':>14s} {'现金补贴':>12s} {'非现金权益':>12s} {'扶持合计':>14s}")
    print(f"    {'─'*110}")
    for s in stats:
        print(f"    {scale_label(s.merchant_scale):<8s} {s.merchant_count:>6d} {money(s.total_transaction_amount):>14s} {money(s.total_merchant_receivable):>14s} {money(s.total_platform_cash_receivable):>14s} {money(s.total_platform_cash_payable):>14s} {money(s.total_cash_subsidy):>12s} {money(s.total_non_cash_benefit):>12s} {money(s.total_support_amount):>14s}")
    print(f"\n    注：平台现金收 = max(平台应收, 0)，负数应收不计入收款口径；平台现金付 = 补贴倒付部分")

    print_subheader("2. 按扶持政策类型统计")
    pstats = statistics_service.statistics_by_policy(db)
    print(f"    {'政策名称':<25s} {'类型':<12s} {'目标规模':<10s} {'惠及商家':>10s} {'累计扶持金额':>15s}")
    print(f"    {'─'*72}")
    type_label = {"commission_reduction": "佣金减免", "traffic_subsidy": "流量扶持", "cash_subsidy": "现金补贴"}
    for ps in pstats:
        target = scale_label(ps.target_scale) if ps.target_scale else "全部中小"
        print(f"    {ps.policy_name:<25s} {type_label.get(ps.policy_type.value, ps.policy_type.value):<12s} {target:<10s} {ps.merchant_count:>10d} {money(ps.total_applied_amount):>15s}")

    print_subheader("3. 小微商家受益情况（政策落实重点监控）")
    micro = statistics_service.micro_merchant_benefit_summary(db)
    print(f"    微型商家总数: {micro['total_micro_merchants']} 家")
    print(f"    已受益商家:   {micro['benefited_micro_merchants']} 家")
    print(f"    政策覆盖率:   {micro['benefit_rate']}%")
    print(f"    累计佣金减免: {money(micro['total_policy_discount'])}")
    print(f"    累计现金补贴: {money(micro['total_cash_subsidy'])}")
    print(f"    累计非现金权益: {money(micro['total_non_cash_benefit'])}")
    print(f"    扶持总金额:   {money(micro['total_support'])}")
    print(f"    ───────────────────────────────")
    print(f"    平台现金应收: {money(micro['platform_cash_receivable'])}  (负数应收已排除)")
    print(f"    平台现金应付: {money(micro['platform_cash_payable'])}  (补贴倒付)")
    print(f"    平台净现金:   {money(micro['net_platform_cash'])}")
    print(f"\n    ✓ 七部门文件要求：重点惠及小微商家，政策覆盖率已达 {micro['benefit_rate']}%")
    print(f"    ✓ 现金与非现金权益已分离，负数应收不再计入收款口径")


def main():
    print("\n" + "█" * 70)
    print("█" + " " * 68 + "█")
    print("█     平台经济大中小企业协同共赢结算系统 演示 v1.0                █")
    print("█     落实工信部等七部门《关于促进平台经济规范健康持续发展的意见》 █")
    print("█" + " " * 68 + "█")
    print("█" * 70)

    db = SessionLocal()
    try:
        settlements, appeal_target_id = demo_normal_settlement(db)
        if appeal_target_id:
            demo_appeal_recalculation(db, appeal_target_id)
        demo_statistics(db)

        print_header("演示完成")
        print("""
  核心能力总结：
  ✔ 平台/商家/项目/政策/流水 全链路数据模型
  ✔ 按约定比例自动分润计算（平台10% / 商家90%）
  ✔ 扶持政策自动匹配与应用：佣金减免、现金补贴、流量扶持
  ✔ 防重复结算：同周期同商家仅生成一张有效结算单
  ✔ 账期状态流转：待对账 → 已确认 → 已支付
  ✔ 申诉挂起 → 核实 → 调整重算（旧单作废保留版本号）
  ✔ 多维度统计：按商家规模、按政策类型、小微受益覆盖率
        """)
    finally:
        db.close()


if __name__ == "__main__":
    main()
