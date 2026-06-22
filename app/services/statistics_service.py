from datetime import date
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func, and_

from app.models import (
    Merchant, MerchantScale, Settlement, SettlementStatus,
    SupportPolicy, PolicyType, SettlementPolicyItem
)
from app.schemas import SettlementStatistics, PolicyStatistics


def statistics_by_merchant_scale(
    db: Session,
    period_start: Optional[date] = None,
    period_end: Optional[date] = None
) -> List[SettlementStatistics]:
    query = db.query(
        Merchant.scale,
        func.count(func.distinct(Settlement.merchant_id)).label("merchant_count"),
        func.coalesce(func.sum(Settlement.total_transaction_amount), 0.0).label("total_amount"),
        func.coalesce(func.sum(Settlement.final_merchant_receivable), 0.0).label("total_merchant_receivable"),
        func.coalesce(func.sum(Settlement.final_platform_receivable), 0.0).label("total_platform_receivable"),
        func.coalesce(func.sum(Settlement.platform_cash_receivable), 0.0).label("total_platform_cash_recv"),
        func.coalesce(func.sum(Settlement.platform_cash_payable), 0.0).label("total_platform_cash_pay"),
        func.coalesce(func.sum(Settlement.policy_discount_amount), 0.0).label("total_discount"),
        func.coalesce(func.sum(Settlement.cash_subsidy_amount), 0.0).label("total_cash_subsidy"),
        func.coalesce(func.sum(Settlement.subsidy_amount), 0.0).label("total_subsidy"),
        func.coalesce(func.sum(Settlement.non_cash_benefit_amount), 0.0).label("total_non_cash_benefit")
    ).join(
        Settlement, Merchant.id == Settlement.merchant_id
    ).filter(
        Settlement.status != SettlementStatus.SUSPENDED
    )

    if period_start:
        query = query.filter(Settlement.period_start >= period_start)
    if period_end:
        query = query.filter(Settlement.period_end <= period_end)

    query = query.group_by(Merchant.scale)
    results = query.all()

    stats = []
    for row in results:
        total_support = round(row.total_discount + row.total_cash_subsidy + row.total_non_cash_benefit, 2)
        stats.append(SettlementStatistics(
            merchant_scale=row.scale,
            merchant_count=row.merchant_count,
            total_transaction_amount=round(row.total_amount, 2),
            total_merchant_receivable=round(row.total_merchant_receivable, 2),
            total_platform_receivable=round(row.total_platform_receivable, 2),
            total_platform_cash_receivable=round(row.total_platform_cash_recv, 2),
            total_platform_cash_payable=round(row.total_platform_cash_pay, 2),
            total_policy_discount=round(row.total_discount, 2),
            total_cash_subsidy=round(row.total_cash_subsidy, 2),
            total_subsidy=round(row.total_subsidy, 2),
            total_non_cash_benefit=round(row.total_non_cash_benefit, 2),
            total_support_amount=total_support
        ))
    return stats


def statistics_by_policy(
    db: Session,
    period_start: Optional[date] = None,
    period_end: Optional[date] = None
) -> List[PolicyStatistics]:
    query = db.query(
        SupportPolicy.id,
        SupportPolicy.name,
        SupportPolicy.policy_type,
        SupportPolicy.target_scale,
        func.count(func.distinct(Settlement.merchant_id)).label("merchant_count"),
        func.coalesce(func.sum(SettlementPolicyItem.applied_amount), 0.0).label("total_applied")
    ).join(
        SettlementPolicyItem, SettlementPolicyItem.policy_id == SupportPolicy.id
    ).join(
        Settlement, Settlement.id == SettlementPolicyItem.settlement_id
    ).filter(
        Settlement.status != SettlementStatus.SUSPENDED
    )

    if period_start:
        query = query.filter(Settlement.period_start >= period_start)
    if period_end:
        query = query.filter(Settlement.period_end <= period_end)

    query = query.group_by(
        SupportPolicy.id, SupportPolicy.name,
        SupportPolicy.policy_type, SupportPolicy.target_scale
    )

    results = query.all()

    stats = []
    for row in results:
        stats.append(PolicyStatistics(
            policy_id=row.id,
            policy_name=row.name,
            policy_type=row.policy_type,
            target_scale=row.target_scale,
            merchant_count=row.merchant_count,
            total_applied_amount=round(row.total_applied, 2)
        ))
    return stats


def micro_merchant_benefit_summary(db: Session) -> Dict[str, Any]:
    micro_count = db.query(func.count(func.distinct(Settlement.merchant_id))).join(
        Merchant, Merchant.id == Settlement.merchant_id
    ).filter(
        Merchant.scale == MerchantScale.MICRO,
        Settlement.status != SettlementStatus.SUSPENDED,
        (Settlement.policy_discount_amount > 0) | (Settlement.cash_subsidy_amount > 0) | (Settlement.non_cash_benefit_amount > 0)
    ).scalar() or 0

    total_micro = db.query(func.count(Merchant.id)).filter(
        Merchant.scale == MerchantScale.MICRO
    ).scalar() or 0

    total_discount = db.query(func.coalesce(func.sum(Settlement.policy_discount_amount), 0.0)).join(
        Merchant, Merchant.id == Settlement.merchant_id
    ).filter(
        Merchant.scale == MerchantScale.MICRO,
        Settlement.status != SettlementStatus.SUSPENDED
    ).scalar()

    total_cash_subsidy = db.query(func.coalesce(func.sum(Settlement.cash_subsidy_amount), 0.0)).join(
        Merchant, Merchant.id == Settlement.merchant_id
    ).filter(
        Merchant.scale == MerchantScale.MICRO,
        Settlement.status != SettlementStatus.SUSPENDED
    ).scalar()

    total_subsidy = db.query(func.coalesce(func.sum(Settlement.subsidy_amount), 0.0)).join(
        Merchant, Merchant.id == Settlement.merchant_id
    ).filter(
        Merchant.scale == MerchantScale.MICRO,
        Settlement.status != SettlementStatus.SUSPENDED
    ).scalar()

    total_non_cash_benefit = db.query(func.coalesce(func.sum(Settlement.non_cash_benefit_amount), 0.0)).join(
        Merchant, Merchant.id == Settlement.merchant_id
    ).filter(
        Merchant.scale == MerchantScale.MICRO,
        Settlement.status != SettlementStatus.SUSPENDED
    ).scalar()

    total_platform_cash_recv = db.query(func.coalesce(func.sum(Settlement.platform_cash_receivable), 0.0)).join(
        Merchant, Merchant.id == Settlement.merchant_id
    ).filter(
        Merchant.scale == MerchantScale.MICRO,
        Settlement.status != SettlementStatus.SUSPENDED
    ).scalar()

    total_platform_cash_pay = db.query(func.coalesce(func.sum(Settlement.platform_cash_payable), 0.0)).join(
        Merchant, Merchant.id == Settlement.merchant_id
    ).filter(
        Merchant.scale == MerchantScale.MICRO,
        Settlement.status != SettlementStatus.SUSPENDED
    ).scalar()

    return {
        "total_micro_merchants": total_micro,
        "benefited_micro_merchants": micro_count,
        "benefit_rate": round((micro_count / total_micro * 100), 2) if total_micro > 0 else 0,
        "total_policy_discount": round(total_discount, 2),
        "total_cash_subsidy": round(total_cash_subsidy, 2),
        "total_subsidy": round(total_subsidy, 2),
        "total_non_cash_benefit": round(total_non_cash_benefit, 2),
        "total_support": round(total_discount + total_cash_subsidy + total_non_cash_benefit, 2),
        "platform_cash_receivable": round(total_platform_cash_recv, 2),
        "platform_cash_payable": round(total_platform_cash_pay, 2),
        "net_platform_cash": round(total_platform_cash_recv - total_platform_cash_pay, 2)
    }
