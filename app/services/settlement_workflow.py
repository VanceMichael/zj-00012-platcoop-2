from datetime import datetime, date
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import (
    Settlement, SettlementStatus, Merchant, CooperationProject,
    MerchantScale, PolicyType, SupportPolicy, SettlementPolicyItem,
    Transaction
)
from app.services.settlement_service import create_settlement


def confirm_settlement(db: Session, settlement_id: int) -> Optional[Settlement]:
    settlement = db.query(Settlement).filter(Settlement.id == settlement_id).first()
    if not settlement:
        return None
    if settlement.status != SettlementStatus.PENDING_RECONCILIATION:
        return None
    settlement.status = SettlementStatus.CONFIRMED
    settlement.confirmed_at = datetime.utcnow()
    db.commit()
    db.refresh(settlement)
    return settlement


def pay_settlement(db: Session, settlement_id: int) -> Optional[Settlement]:
    settlement = db.query(Settlement).filter(Settlement.id == settlement_id).first()
    if not settlement:
        return None
    if settlement.status != SettlementStatus.CONFIRMED:
        return None
    settlement.status = SettlementStatus.PAID
    settlement.paid_at = datetime.utcnow()
    db.commit()
    db.refresh(settlement)
    return settlement


def appeal_settlement(db: Session, settlement_id: int, reason: str) -> Optional[Settlement]:
    settlement = db.query(Settlement).filter(Settlement.id == settlement_id).first()
    if not settlement:
        return None
    if settlement.status in (SettlementStatus.PAID, SettlementStatus.SUSPENDED):
        return None
    settlement.status = SettlementStatus.APPEALED
    settlement.appeal_reason = reason
    db.commit()
    db.refresh(settlement)
    return settlement


def resolve_appeal(
    db: Session, settlement_id: int, result: str,
    need_recalculate: bool = False
) -> Optional[Settlement]:
    settlement = db.query(Settlement).filter(Settlement.id == settlement_id).first()
    if not settlement:
        return None
    if settlement.status != SettlementStatus.APPEALED:
        return None

    settlement.appeal_result = result

    if need_recalculate:
        new_settlement = create_settlement(
            db,
            project_id=settlement.project_id,
            merchant_id=settlement.merchant_id,
            period_start=settlement.period_start,
            period_end=settlement.period_end,
            recalculate_from=settlement.id
        )
        settlement.status = SettlementStatus.SUSPENDED
        db.commit()
        return new_settlement
    else:
        settlement.status = SettlementStatus.CONFIRMED
        settlement.confirmed_at = datetime.utcnow()
        db.commit()
        db.refresh(settlement)
        return settlement


def get_settlement_by_id(db: Session, settlement_id: int) -> Optional[Settlement]:
    return db.query(Settlement).filter(Settlement.id == settlement_id).first()


def get_settlements_by_merchant(db: Session, merchant_id: int) -> List[Settlement]:
    return db.query(Settlement).filter(
        Settlement.merchant_id == merchant_id
    ).order_by(Settlement.created_at.desc()).all()


def get_settlements_by_project(db: Session, project_id: int) -> List[Settlement]:
    return db.query(Settlement).filter(
        Settlement.project_id == project_id
    ).order_by(Settlement.created_at.desc()).all()


def get_settlements_by_status(db: Session, status: SettlementStatus) -> List[Settlement]:
    return db.query(Settlement).filter(
        Settlement.status == status
    ).order_by(Settlement.created_at.desc()).all()
