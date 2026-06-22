from typing import List, Optional
from datetime import date

from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db, engine, Base
from app import models, schemas
from app.services import settlement_service, settlement_workflow, statistics_service

Base.metadata.create_all(bind=engine)

app = FastAPI(title="平台经济协同共赢结算系统", version="1.0.0")


@app.get("/")
def root():
    return {"message": "平台经济协同共赢结算系统 API 服务已启动", "version": "1.0.0"}


@app.post("/platforms/", response_model=schemas.Platform)
def create_platform(platform: schemas.PlatformCreate, db: Session = Depends(get_db)):
    db_platform = models.Platform(**platform.model_dump())
    db.add(db_platform)
    db.commit()
    db.refresh(db_platform)
    return db_platform


@app.get("/platforms/", response_model=List[schemas.Platform])
def list_platforms(db: Session = Depends(get_db)):
    return db.query(models.Platform).all()


@app.post("/merchants/", response_model=schemas.Merchant)
def create_merchant(merchant: schemas.MerchantCreate, db: Session = Depends(get_db)):
    db_merchant = models.Merchant(**merchant.model_dump())
    db.add(db_merchant)
    db.commit()
    db.refresh(db_merchant)
    return db_merchant


@app.get("/merchants/", response_model=List[schemas.Merchant])
def list_merchants(scale: Optional[models.MerchantScale] = None, db: Session = Depends(get_db)):
    query = db.query(models.Merchant)
    if scale:
        query = query.filter(models.Merchant.scale == scale)
    return query.all()


@app.post("/projects/", response_model=schemas.CooperationProject)
def create_project(project: schemas.CooperationProjectCreate, db: Session = Depends(get_db)):
    if project.platform_profit_ratio + project.merchant_profit_ratio != 1.0:
        raise HTTPException(status_code=400, detail="平台和商家分润比例之和必须等于1.0")
    db_project = models.CooperationProject(**project.model_dump())
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    return db_project


@app.get("/projects/", response_model=List[schemas.CooperationProject])
def list_projects(platform_id: Optional[int] = None, db: Session = Depends(get_db)):
    query = db.query(models.CooperationProject)
    if platform_id:
        query = query.filter(models.CooperationProject.platform_id == platform_id)
    return query.all()


@app.post("/projects/{project_id}/merchants/{merchant_id}")
def join_project(project_id: int, merchant_id: int, db: Session = Depends(get_db)):
    project = db.query(models.CooperationProject).filter(models.CooperationProject.id == project_id).first()
    merchant = db.query(models.Merchant).filter(models.Merchant.id == merchant_id).first()
    if not project or not merchant:
        raise HTTPException(status_code=404, detail="项目或商家不存在")
    membership = models.ProjectMerchant(project_id=project_id, merchant_id=merchant_id)
    db.add(membership)
    db.commit()
    return {"status": "success", "message": "商家已加入项目"}


@app.post("/policies/", response_model=schemas.SupportPolicy)
def create_policy(policy: schemas.SupportPolicyCreate, db: Session = Depends(get_db)):
    db_policy = models.SupportPolicy(**policy.model_dump())
    db.add(db_policy)
    db.commit()
    db.refresh(db_policy)
    return db_policy


@app.get("/policies/", response_model=List[schemas.SupportPolicy])
def list_policies(project_id: Optional[int] = None, db: Session = Depends(get_db)):
    query = db.query(models.SupportPolicy)
    if project_id:
        query = query.filter(models.SupportPolicy.project_id == project_id)
    return query.all()


@app.post("/transactions/", response_model=schemas.Transaction)
def create_transaction(tx: schemas.TransactionCreate, db: Session = Depends(get_db)):
    existing = db.query(models.Transaction).filter(models.Transaction.order_no == tx.order_no).first()
    if existing:
        raise HTTPException(status_code=400, detail="订单号已存在")
    db_tx = models.Transaction(**tx.model_dump())
    db.add(db_tx)
    db.commit()
    db.refresh(db_tx)
    return db_tx


@app.get("/transactions/", response_model=List[schemas.Transaction])
def list_transactions(
    merchant_id: Optional[int] = None,
    project_id: Optional[int] = None,
    is_settled: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    query = db.query(models.Transaction)
    if merchant_id:
        query = query.filter(models.Transaction.merchant_id == merchant_id)
    if project_id:
        query = query.filter(models.Transaction.project_id == project_id)
    if is_settled is not None:
        query = query.filter(models.Transaction.is_settled == is_settled)
    return query.all()


@app.post("/settlements/generate")
def generate_settlements(project_id: int, ref_date: Optional[date] = None, db: Session = Depends(get_db)):
    settlements = settlement_service.generate_settlements_for_project(db, project_id, ref_date)
    return {"generated": len(settlements), "settlements": [s.settlement_no for s in settlements]}


@app.post("/settlements/manual", response_model=schemas.Settlement)
def create_settlement_manually(
    project_id: int, merchant_id: int,
    period_start: date, period_end: date,
    db: Session = Depends(get_db)
):
    settlement = settlement_service.create_settlement(db, project_id, merchant_id, period_start, period_end)
    if not settlement:
        raise HTTPException(status_code=400, detail="无法生成结算单（可能重复或无未结算流水）")
    return settlement


@app.get("/settlements/", response_model=List[schemas.Settlement])
def list_settlements(
    merchant_id: Optional[int] = None,
    project_id: Optional[int] = None,
    status: Optional[models.SettlementStatus] = None,
    db: Session = Depends(get_db)
):
    query = db.query(models.Settlement)
    if merchant_id:
        query = query.filter(models.Settlement.merchant_id == merchant_id)
    if project_id:
        query = query.filter(models.Settlement.project_id == project_id)
    if status:
        query = query.filter(models.Settlement.status == status)
    return query.order_by(models.Settlement.created_at.desc()).all()


@app.get("/settlements/{settlement_id}", response_model=schemas.Settlement)
def get_settlement(settlement_id: int, db: Session = Depends(get_db)):
    settlement = settlement_workflow.get_settlement_by_id(db, settlement_id)
    if not settlement:
        raise HTTPException(status_code=404, detail="结算单不存在")
    return settlement


@app.post("/settlements/{settlement_id}/confirm", response_model=schemas.Settlement)
def confirm_settlement(settlement_id: int, db: Session = Depends(get_db)):
    settlement = settlement_workflow.confirm_settlement(db, settlement_id)
    if not settlement:
        raise HTTPException(status_code=400, detail="无法确认结算单")
    return settlement


@app.post("/settlements/{settlement_id}/pay", response_model=schemas.Settlement)
def pay_settlement(settlement_id: int, db: Session = Depends(get_db)):
    settlement = settlement_workflow.pay_settlement(db, settlement_id)
    if not settlement:
        raise HTTPException(status_code=400, detail="无法支付结算单")
    return settlement


@app.post("/settlements/{settlement_id}/appeal", response_model=schemas.Settlement)
def appeal_settlement(settlement_id: int, request: schemas.AppealRequest, db: Session = Depends(get_db)):
    settlement = settlement_workflow.appeal_settlement(db, settlement_id, request.reason)
    if not settlement:
        raise HTTPException(status_code=400, detail="无法发起申诉")
    return settlement


@app.post("/settlements/{settlement_id}/resolve")
def resolve_appeal(
    settlement_id: int,
    request: schemas.AppealResolveRequest,
    db: Session = Depends(get_db)
):
    need_recalc = request.adjust_transactions is not None and len(request.adjust_transactions) > 0
    result = settlement_workflow.resolve_appeal(db, settlement_id, request.result, need_recalc)
    if not result:
        raise HTTPException(status_code=400, detail="无法处理申诉")
    return {"status": "success", "settlement_id": result.id, "is_recalculated": need_recalc}


@app.get("/statistics/by-scale", response_model=List[schemas.SettlementStatistics])
def get_stats_by_scale(
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
    db: Session = Depends(get_db)
):
    return statistics_service.statistics_by_merchant_scale(db, period_start, period_end)


@app.get("/statistics/by-policy", response_model=List[schemas.PolicyStatistics])
def get_stats_by_policy(
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
    db: Session = Depends(get_db)
):
    return statistics_service.statistics_by_policy(db, period_start, period_end)


@app.get("/statistics/micro-benefit")
def get_micro_benefit_summary(db: Session = Depends(get_db)):
    return statistics_service.micro_merchant_benefit_summary(db)
