from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, Field

from app.models import (
    MerchantScale, SettlementStatus, PolicyType, SettlementCycle
)


class PlatformBase(BaseModel):
    name: str
    description: Optional[str] = ""


class PlatformCreate(PlatformBase):
    pass


class Platform(PlatformBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class MerchantBase(BaseModel):
    name: str
    scale: MerchantScale
    contact: Optional[str] = ""
    phone: Optional[str] = ""


class MerchantCreate(MerchantBase):
    pass


class Merchant(MerchantBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class CooperationProjectBase(BaseModel):
    platform_id: int
    name: str
    platform_profit_ratio: float = Field(ge=0, le=1)
    merchant_profit_ratio: float = Field(ge=0, le=1)
    settlement_cycle: SettlementCycle
    description: Optional[str] = ""
    start_date: date
    end_date: Optional[date] = None


class CooperationProjectCreate(CooperationProjectBase):
    pass


class CooperationProject(CooperationProjectBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class SupportPolicyBase(BaseModel):
    project_id: int
    name: str
    policy_type: PolicyType
    target_scale: Optional[MerchantScale] = None
    commission_discount: float = Field(default=1.0, ge=0, le=1)
    traffic_quota: float = Field(default=0.0, ge=0)
    cash_subsidy_amount: float = Field(default=0.0, ge=0)
    min_transaction_amount: float = Field(default=0.0, ge=0)
    max_transaction_amount: Optional[float] = Field(default=None, ge=0)
    start_date: date
    end_date: Optional[date] = None
    description: Optional[str] = ""


class SupportPolicyCreate(SupportPolicyBase):
    pass


class SupportPolicy(SupportPolicyBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class TransactionBase(BaseModel):
    project_id: int
    merchant_id: int
    order_no: str
    amount: float = Field(gt=0)
    transaction_date: date
    description: Optional[str] = ""


class TransactionCreate(TransactionBase):
    pass


class Transaction(TransactionBase):
    id: int
    is_settled: bool
    settlement_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SettlementPolicyItemBase(BaseModel):
    policy_id: int
    policy_type: PolicyType
    applied_amount: float
    description: Optional[str] = ""


class SettlementPolicyItem(SettlementPolicyItemBase):
    id: int
    settlement_id: int

    class Config:
        from_attributes = True


class SettlementBase(BaseModel):
    project_id: int
    merchant_id: int
    period_start: date
    period_end: date


class Settlement(SettlementBase):
    id: int
    settlement_no: str
    total_transaction_amount: float
    platform_share: float
    merchant_share: float
    commission_amount: float
    policy_discount_amount: float
    cash_subsidy_amount: float
    traffic_quota_amount: float
    subsidy_amount: float
    final_merchant_receivable: float
    final_platform_receivable: float
    platform_cash_receivable: float
    platform_cash_payable: float
    non_cash_benefit_amount: float
    status: SettlementStatus
    version: int
    is_recalculated: bool
    appeal_reason: Optional[str] = ""
    appeal_result: Optional[str] = ""
    confirmed_at: Optional[datetime] = None
    paid_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    policy_items: List[SettlementPolicyItem] = []

    class Config:
        from_attributes = True


class AppealRequest(BaseModel):
    reason: str


class AppealResolveRequest(BaseModel):
    result: str
    adjust_transactions: Optional[List[int]] = None


class SettlementStatistics(BaseModel):
    merchant_scale: MerchantScale
    merchant_count: int
    total_transaction_amount: float
    total_merchant_receivable: float
    total_platform_receivable: float
    total_platform_cash_receivable: float
    total_platform_cash_payable: float
    total_policy_discount: float
    total_cash_subsidy: float
    total_subsidy: float
    total_non_cash_benefit: float
    total_support_amount: float


class PolicyStatistics(BaseModel):
    policy_id: int
    policy_name: str
    policy_type: PolicyType
    target_scale: Optional[MerchantScale]
    merchant_count: int
    total_applied_amount: float
