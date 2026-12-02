from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from apscheduler.schedulers.background import BackgroundScheduler
from app.config import settings
from app.database import Base, engine, get_db, SessionLocal
from app.models import User, Company, LegalDocument, BankruptcyCase, AuditReport, SyncLog
from app.schemas import LoginIn, DocumentIn, CaseIn, ReportIn, InviteUserIn
from app.security import hash_password, verify_password, make_token, current_user, admin_user
from app.search import search_documents
from app.sync import run_sync

scheduler = BackgroundScheduler()

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.email == settings.admin_email).first():
            company = Company(name="Демонстрационная организация", plan="demo")
            db.add(company); db.flush()
            db.add(User(email=settings.admin_email, full_name="Системный администратор",
                        password_hash=hash_password(settings.admin_password), role="admin", company_id=company.id))
            db.commit()
    finally:
        db.close()
    scheduler.add_job(run_sync, "interval", hours=max(1, settings.sync_interval_hours), id="legal_sync", replace_existing=True)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/")
def home():
    return FileResponse(static_dir / "index.html")

@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(static_dir / "manifest.webmanifest", media_type="application/manifest+json")

@app.get("/sw.js")
def service_worker():
    return FileResponse(static_dir / "sw.js", media_type="application/javascript")

@app.get("/api/health")
def health():
    return {"status": "ok", "product": settings.app_name, "version": "0.1.0"}

@app.post("/api/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.username.lower()).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    return {"access_token": make_token(user), "token_type": "bearer",
            "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role}}

@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role,
            "company_id": user.company_id}

@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {
        "documents": db.query(LegalDocument).count(),
        "cases": db.query(BankruptcyCase).filter(BankruptcyCase.company_id == user.company_id).count(),
        "reports": db.query(AuditReport).join(
            BankruptcyCase, AuditReport.case_id == BankruptcyCase.id
        ).filter(BankruptcyCase.company_id == user.company_id).count(),
        "sync": db.query(SyncLog).order_by(SyncLog.created_at.desc()).first().message
                if db.query(SyncLog).count() else "Проверка ещё не выполнялась"
    }

@app.get("/api/documents")
def list_documents(q: str = "", db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = db.query(LegalDocument)
    if q:
        query = query.filter(LegalDocument.title.ilike(f"%{q}%") | LegalDocument.text.ilike(f"%{q}%"))
    rows = query.order_by(LegalDocument.updated_at.desc()).limit(300).all()
    return [doc_dict(x) for x in rows]

def doc_dict(x):
    return {"id":x.id,"title":x.title,"category":x.category,"number":x.number,"adopted_date":x.adopted_date,
            "authority":x.authority,"status":x.status,"source_url":x.source_url,"source_name":x.source_name,
            "text":x.text,"last_checked":x.last_checked.isoformat() if x.last_checked else None}

@app.post("/api/documents")
def create_document(data: DocumentIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    row = LegalDocument(**data.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return doc_dict(row)

@app.post("/api/documents/import")
async def import_document(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(admin_user)):
    if not file.filename.lower().endswith(".txt"):
        raise HTTPException(400, "В MVP импорт поддерживает TXT UTF-8. Для PDF/DOCX предусмотрен следующий этап.")
    content = (await file.read()).decode("utf-8", errors="replace")
    row = LegalDocument(title=Path(file.filename).stem, text=content, category="Импортированный документ",
                        status="Требует проверки", source_name="Загрузка пользователем")
    db.add(row); db.commit(); db.refresh(row)
    return doc_dict(row)

@app.get("/api/cases")
def list_cases(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(BankruptcyCase).filter(BankruptcyCase.company_id == user.company_id).order_by(BankruptcyCase.created_at.desc()).all()
    return [case_dict(x) for x in rows]

def case_dict(x):
    return {"id":x.id,"case_number":x.case_number,"debtor":x.debtor,"court":x.court,"procedure":x.procedure,
            "status":x.status,"notes":x.notes}

@app.post("/api/cases")
def create_case(data: CaseIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = BankruptcyCase(**data.model_dump(), company_id=user.company_id)
    db.add(row); db.commit(); db.refresh(row)
    return case_dict(row)

@app.get("/api/reports")
def list_reports(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(AuditReport).join(BankruptcyCase, AuditReport.case_id == BankruptcyCase.id).filter(BankruptcyCase.company_id == user.company_id).all()
    return [{"id":x.id,"case_id":x.case_id,"title":x.title,"findings":x.findings,"conclusion":x.conclusion,
             "created_at":x.created_at.isoformat()} for x in rows]

@app.post("/api/reports")
def create_report(data: ReportIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    case = db.get(BankruptcyCase, data.case_id)
    if not case or case.company_id != user.company_id:
        raise HTTPException(404, "Дело не найдено")
    row = AuditReport(**data.model_dump(), author_id=user.id)
    db.add(row); db.commit(); db.refresh(row)
    return {"id":row.id,"title":row.title}

@app.get("/api/reports/{report_id}/docx")
def export_report(report_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from docx import Document
    row = db.get(AuditReport, report_id)
    if not row:
        raise HTTPException(404, "Отчёт не найден")
    case = db.get(BankruptcyCase, row.case_id)
    if not case or case.company_id != user.company_id:
        raise HTTPException(403, "Нет доступа")
    doc = Document()
    doc.add_heading(row.title, 0)
    doc.add_paragraph(f"Дело: {case.case_number} · Должник: {case.debtor}")
    doc.add_heading("Результаты проверки", level=1); doc.add_paragraph(row.findings)
    doc.add_heading("Заключение", level=1); doc.add_paragraph(row.conclusion)
    out = Path("/tmp") / f"audit_report_{row.id}.docx"
    doc.save(out)
    return FileResponse(out, filename=f"audit_report_{row.id}.docx")

@app.post("/api/assistant")
def assistant(payload: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    question = str(payload.get("question", "")).strip()
    if len(question) < 4:
        raise HTTPException(400, "Введите вопрос подробнее")
    docs = db.query(LegalDocument).filter(LegalDocument.status == "Действует").all()
    matches = search_documents(question, docs)
    if not matches:
        return {"answer":"В проверенной базе не найдено достаточно релевантного материала. Уточните вопрос или попросите администратора пополнить базу.",
                "sources":[],"disclaimer":"Это поисковая подсказка, а не юридическое заключение."}
    sources = [{"id":m["document"].id,"title":m["document"].title,"category":m["document"].category,
                "number":m["document"].number,"source_url":m["document"].source_url,
                "score":round(m["score"]*100,1)} for m in matches]
    return {"answer":"Найдены следующие материалы базы знаний. Проверьте применимость норм к обстоятельствам конкретного дела:",
            "sources":sources,"disclaimer":"Результат основан на поисковом сходстве TF-IDF, не является ответом генеративной языковой модели и требует проверки специалистом."}

@app.get("/api/admin/sync")
def sync_status(db: Session = Depends(get_db), user: User = Depends(admin_user)):
    rows = db.query(SyncLog).order_by(SyncLog.created_at.desc()).limit(20).all()
    return [{"source":x.source,"status":x.status,"message":x.message,"created_at":x.created_at.isoformat()} for x in rows]

@app.post("/api/admin/sync")
def sync_now(user: User = Depends(admin_user)):
    run_sync()
    return {"ok":True,"message":"Проверка источников поставлена на выполнение. Для реальной синхронизации настройте официальные адаптеры."}

@app.post("/api/admin/users")
def invite_user(data: InviteUserIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    if db.query(User).filter(User.email == data.email.lower()).first():
        raise HTTPException(409, "Пользователь уже существует")
    if data.role not in ("admin","auditor"):
        raise HTTPException(400, "Недопустимая роль")
    row = User(email=data.email.lower(), full_name=data.full_name, password_hash=hash_password(data.password),
               role=data.role, company_id=data.company_id or user.company_id)
    db.add(row); db.commit(); db.refresh(row)
    return {"id":row.id,"email":row.email,"role":row.role}
