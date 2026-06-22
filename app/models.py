from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, Text, Boolean, Enum, Date
)
from sqlalchemy.orm import relationship

from app.database import Base


class MerchantScale(PyEnum):
    LARGE = "large"
    MEDIUM = "medium"
    SMALL = "small"
    MICRO = "micro"


class SettlementStatus(PyEnum):
    PENDING_RECONCILIATION = "pending_reconciliation"
    CONFIRMED = "confirmed"
    PAID = "paid"
    APPEALED = "appealed"
    SUSPENDED = "suspended"


class PolicyType(PyEnum):
    COMMISSION_REDUCTION = "commission_reduction"
    TRAFFIC_SUBSIDY = "traffic_subsidy"
    CASH_SUBSIDY = "cash_subsidy"


class SettlementCycle(PyEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class Platform(Base):
    __tablename__ = "platforms"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    projects = relationship("CooperationProject", back_populates="platform")


class Merchant(Base):
    __tablename__ = "merchants"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    scale = Column(Enum(MerchantScale), nullable=False)
    contact = Column(String(100), default="")
    phone = Column(String(50), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    project_memberships = relationship("ProjectMerchant", back_populates="merchant")
    transactions = relationship("Transaction", back_populates="merchant")
    settlements = relationship("Settlement", back_populates="merchant")


class CooperationProject(Base):
    __tablename__ = "cooperation_projects"

    id = Column(Integer, primary_key=True, index=True)
    platform_id = Column(Integer, ForeignKey("platforms.id"), nullable=False)
    name = Column(String(200), nullable=False)
    platform_profit_ratio = Column(Float, nullable=False)
    merchant_profit_ratio = Column(Float, nullable=False)
    settlement_cycle = Column(Enum(SettlementCycle), nullable=False)
    description = Column(Text, default="")
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    platform = relationship("Platform", back_populates="projects")
    merchant_memberships = relationship("ProjectMerchant", back_populates="project")
    policies = relationship("SupportPolicy", back_populates="project")
    transactions = relationship("Transaction", back_populates="project")
    settlements = relationship("Settlement", back_populates="project")


class ProjectMerchant(Base):
    __tablename__ = "project_merchants"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("cooperation_projects.id"), nullable=False)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False)
    joined_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)

    project = relationship("CooperationProject", back_populates="merchant_memberships")
    merchant = relationship("Merchant", back_populates="project_memberships")


class SupportPolicy(Base):
    __tablename__ = "support_policies"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("cooperation_projects.id"), nullable=False)
    name = Column(String(200), nullable=False)
    policy_type = Column(Enum(PolicyType), nullable=False)
    target_scale = Column(Enum(MerchantScale), nullable=True)
    commission_discount = Column(Float, default=1.0)
    traffic_quota = Column(Float, default=0.0)
    cash_subsidy_amount = Column(Float, default=0.0)
    min_transaction_amount = Column(Float, default=0.0)
    max_transaction_amount = Column(Float, nullable=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True)
    description = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("CooperationProject", back_populates="policies")
    settlement_items = relationship("SettlementPolicyItem", back_populates="policy")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("cooperation_projects.id"), nullable=False)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False)
    order_no = Column(String(100), unique=True, nullable=False)
    amount = Column(Float, nullable=False)
    transaction_date = Column(Date, nullable=False)
    description = Column(Text, default="")
    is_settled = Column(Boolean, default=False)
    settlement_id = Column(Integer, ForeignKey("settlements.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("CooperationProject", back_populates="transactions")
    merchant = relationship("Merchant", back_populates="transactions")
    settlement = relationship("Settlement", back_populates="transactions")


class Settlement(Base):
    __tablename__ = "settlements"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("cooperation_projects.id"), nullable=False)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False)
    settlement_no = Column(String(100), unique=True, nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    total_transaction_amount = Column(Float, default=0.0)
    platform_share = Column(Float, default=0.0)
    merchant_share = Column(Float, default=0.0)
    commission_amount = Column(Float, default=0.0)
    policy_discount_amount = Column(Float, default=0.0)
    cash_subsidy_amount = Column(Float, default=0.0)
    traffic_quota_amount = Column(Float, default=0.0)
    subsidy_amount = Column(Float, default=0.0)
    final_merchant_receivable = Column(Float, default=0.0)
    final_platform_receivable = Column(Float, default=0.0)
    platform_cash_receivable = Column(Float, default=0.0)
    platform_cash_payable = Column(Float, default=0.0)
    non_cash_benefit_amount = Column(Float, default=0.0)
    status = Column(Enum(SettlementStatus), default=SettlementStatus.PENDING_RECONCILIATION)
    version = Column(Integer, default=1)
    is_recalculated = Column(Boolean, default=False)
    appeal_reason = Column(Text, default="")
    appeal_result = Column(Text, default="")
    confirmed_at = Column(DateTime, nullable=True)
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    project = relationship("CooperationProject", back_populates="settlements")
    merchant = relationship("Merchant", back_populates="settlements")
    transactions = relationship("Transaction", back_populates="settlement")
    policy_items = relationship("SettlementPolicyItem", back_populates="settlement")


class SettlementPolicyItem(Base):
    __tablename__ = "settlement_policy_items"

    id = Column(Integer, primary_key=True, index=True)
    settlement_id = Column(Integer, ForeignKey("settlements.id"), nullable=False)
    policy_id = Column(Integer, ForeignKey("support_policies.id"), nullable=False)
    policy_type = Column(Enum(PolicyType), nullable=False)
    applied_amount = Column(Float, default=0.0)
    description = Column(Text, default="")

    settlement = relationship("Settlement", back_populates="policy_items")
    policy = relationship("SupportPolicy", back_populates="settlement_items")
