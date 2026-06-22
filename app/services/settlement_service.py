import uuid
from datetime import date, datetime
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.models import (
    Merchant, CooperationProject, SupportPolicy, Transaction, Settlement,
    SettlementPolicyItem, SettlementStatus, PolicyType, MerchantScale,
    SettlementCycle, ProjectMerchant
)


def _generate_settlement_no() -> str:
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    uid = uuid.uuid4().hex[:6].upper()
    return f"STL{timestamp}{uid}"


def _get_cycle_period(cycle: SettlementCycle, ref_date: date) -> Tuple[date, date]:
    if cycle == SettlementCycle.DAILY:
        return ref_date, ref_date
    elif cycle == SettlementCycle.WEEKLY:
        start = date.fromordinal(ref_date.toordinal() - ref_date.weekday())
        end = date.fromordinal(start.toordinal() + 6)
        return start, end
    elif cycle == SettlementCycle.MONTHLY:
        start = ref_date.replace(day=1)
        if ref_date.month == 12:
            end = date(ref_date.year, 12, 31)
        else:
            end = date(ref_date.year, ref_date.month + 1, 1)
            end = date.fromordinal(end.toordinal() - 1)
        return start, end
    else:
        return ref_date, ref_date


def check_duplicate_settlement(
    db: Session, project_id: int, merchant_id: int,
    period_start: date, period_end: date, exclude_settlement_id: Optional[int] = None
) -> bool:
    query = db.query(Settlement).filter(
        Settlement.project_id == project_id,
        Settlement.merchant_id == merchant_id,
        Settlement.period_start == period_start,
        Settlement.period_end == period_end,
        Settlement.status != SettlementStatus.SUSPENDED
    )
    if exclude_settlement_id:
        query = query.filter(Settlement.id != exclude_settlement_id)
    return query.first() is not None


def find_applicable_policies(
    db: Session, project: CooperationProject, merchant: Merchant,
    total_amount: float, period_start: date, period_end: date
) -> List[SupportPolicy]:
    policies = db.query(SupportPolicy).filter(
        SupportPolicy.project_id == project.id,
        or_(SupportPolicy.target_scale == merchant.scale, SupportPolicy.target_scale.is_(None)),
        SupportPolicy.start_date <= period_end,
        or_(SupportPolicy.end_date >= period_start, SupportPolicy.end_date.is_(None))
    ).all()

    applicable = []
    for policy in policies:
        if total_amount >= policy.min_transaction_amount:
            if policy.max_transaction_amount is None or total_amount <= policy.max_transaction_amount:
                applicable.append(policy)
    return applicable


def calculate_profit_split(
    project: CooperationProject, total_amount: float
) -> Tuple[float, float, float]:
    platform_share = round(total_amount * project.platform_profit_ratio, 2)
    merchant_share = round(total_amount * project.merchant_profit_ratio, 2)
    commission = round(total_amount * project.platform_profit_ratio, 2)
    return platform_share, merchant_share, commission


def apply_policies(
    policies: List[SupportPolicy], commission_amount: float, total_amount: float
) -> Tuple[float, float, float, List[Dict[str, Any]]]:
    policy_discount = 0.0
    cash_subsidy = 0.0
    traffic_quota_total = 0.0
    applied_items = []

    for policy in policies:
        if policy.policy_type == PolicyType.COMMISSION_REDUCTION:
            original_commission = commission_amount
            discounted_commission = round(commission_amount * policy.commission_discount, 2)
            discount = round(original_commission - discounted_commission, 2)
            policy_discount += discount
            applied_items.append({
                "policy_id": policy.id,
                "policy_type": policy.policy_type,
                "applied_amount": discount,
                "description": f"佣金减免: 原佣金{original_commission} × 折扣{policy.commission_discount} = 减免{discount}"
            })

        elif policy.policy_type == PolicyType.CASH_SUBSIDY:
            cash_subsidy += policy.cash_subsidy_amount
            applied_items.append({
                "policy_id": policy.id,
                "policy_type": policy.policy_type,
                "applied_amount": policy.cash_subsidy_amount,
                "description": f"现金补贴: {policy.cash_subsidy_amount}"
            })

        elif policy.policy_type == PolicyType.TRAFFIC_SUBSIDY:
            traffic_quota_total += policy.traffic_quota
            applied_items.append({
                "policy_id": policy.id,
                "policy_type": policy.policy_type,
                "applied_amount": policy.traffic_quota,
                "description": f"流量扶持额度: {policy.traffic_quota}"
            })

    return policy_discount, cash_subsidy, traffic_quota_total, applied_items


def _build_final_amounts(
    platform_share: float, merchant_share: float, commission_amount: float,
    policy_discount: float, cash_subsidy: float, traffic_quota: float
) -> Tuple[float, float, float, float, float]:
    final_merchant = round(merchant_share + policy_discount + cash_subsidy, 2)
    final_platform = round(platform_share - policy_discount - cash_subsidy, 2)
    platform_cash_receivable = round(max(final_platform, 0.0), 2)
    platform_cash_payable = round(max(-final_platform, 0.0), 2)
    non_cash_benefit = round(traffic_quota, 2)
    return final_merchant, final_platform, platform_cash_receivable, platform_cash_payable, non_cash_benefit


def get_unsettled_transactions(
    db: Session, project_id: int, merchant_id: int,
    period_start: date, period_end: date
) -> List[Transaction]:
    return db.query(Transaction).filter(
        Transaction.project_id == project_id,
        Transaction.merchant_id == merchant_id,
        Transaction.transaction_date >= period_start,
        Transaction.transaction_date <= period_end,
        Transaction.is_settled == False
    ).all()


def create_settlement(
    db: Session, project_id: int, merchant_id: int,
    period_start: date, period_end: date, recalculate_from: Optional[int] = None
) -> Optional[Settlement]:
    project = db.query(CooperationProject).filter(CooperationProject.id == project_id).first()
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    if not project or not merchant:
        return None

    membership = db.query(ProjectMerchant).filter(
        ProjectMerchant.project_id == project_id,
        ProjectMerchant.merchant_id == merchant_id,
        ProjectMerchant.is_active == True
    ).first()
    if not membership:
        return None

    if recalculate_from:
        old_settlement = db.query(Settlement).filter(Settlement.id == recalculate_from).first()
        if old_settlement:
            for tx in old_settlement.transactions:
                tx.is_settled = False
                tx.settlement_id = None
            db.commit()
    else:
        if check_duplicate_settlement(db, project_id, merchant_id, period_start, period_end):
            return None

    transactions = get_unsettled_transactions(db, project_id, merchant_id, period_start, period_end)
    if not transactions:
        return None

    total_amount = round(sum(tx.amount for tx in transactions), 2)

    applicable_policies = find_applicable_policies(
        db, project, merchant, total_amount, period_start, period_end
    )

    platform_share, merchant_share, commission = calculate_profit_split(project, total_amount)
    policy_discount, cash_subsidy, traffic_quota, policy_items_data = apply_policies(
        applicable_policies, commission, total_amount
    )
    final_merchant, final_platform, platform_cash_recv, platform_cash_pay, non_cash_benefit = _build_final_amounts(
        platform_share, merchant_share, commission, policy_discount, cash_subsidy, traffic_quota
    )

    settlement = Settlement(
        project_id=project_id,
        merchant_id=merchant_id,
        settlement_no=_generate_settlement_no(),
        period_start=period_start,
        period_end=period_end,
        total_transaction_amount=total_amount,
        platform_share=platform_share,
        merchant_share=merchant_share,
        commission_amount=commission,
        policy_discount_amount=policy_discount,
        cash_subsidy_amount=cash_subsidy,
        traffic_quota_amount=traffic_quota,
        subsidy_amount=cash_subsidy,
        final_merchant_receivable=final_merchant,
        final_platform_receivable=final_platform,
        platform_cash_receivable=platform_cash_recv,
        platform_cash_payable=platform_cash_pay,
        non_cash_benefit_amount=non_cash_benefit,
        status=SettlementStatus.PENDING_RECONCILIATION,
        version=1 if not recalculate_from else (db.query(Settlement).filter(Settlement.id == recalculate_from).first().version + 1),
        is_recalculated=recalculate_from is not None
    )

    db.add(settlement)
    db.flush()

    for tx in transactions:
        tx.is_settled = True
        tx.settlement_id = settlement.id

    for item_data in policy_items_data:
        item = SettlementPolicyItem(
            settlement_id=settlement.id,
            policy_id=item_data["policy_id"],
            policy_type=item_data["policy_type"],
            applied_amount=item_data["applied_amount"],
            description=item_data["description"]
        )
        db.add(item)

    if recalculate_from:
        old = db.query(Settlement).filter(Settlement.id == recalculate_from).first()
        if old:
            old.status = SettlementStatus.SUSPENDED

    db.commit()
    db.refresh(settlement)
    return settlement


def generate_settlements_for_project(
    db: Session, project_id: int, ref_date: Optional[date] = None
) -> List[Settlement]:
    project = db.query(CooperationProject).filter(CooperationProject.id == project_id).first()
    if not project:
        return []

    if not ref_date:
        ref_date = date.today()

    period_start, period_end = _get_cycle_period(project.settlement_cycle, ref_date)

    active_memberships = db.query(ProjectMerchant).filter(
        ProjectMerchant.project_id == project_id,
        ProjectMerchant.is_active == True
    ).all()

    settlements = []
    for membership in active_memberships:
        settlement = create_settlement(
            db, project_id, membership.merchant_id, period_start, period_end
        )
        if settlement:
            settlements.append(settlement)

    return settlements
