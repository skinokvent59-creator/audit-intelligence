"""Расширяемый каркас синхронизации. Реальные источники подключаются адаптерами.
Не выполняет несанкционированный сбор платных правовых баз.
"""
from datetime import datetime, timezone
from app.database import SessionLocal
from app.models import SyncLog, LegalDocument

def run_sync():
    db = SessionLocal()
    try:
        # В MVP фиксируем запуск проверки. Для промышленного контура здесь
        # подключаются официальные API/RSS/выгрузки с разрешёнными условиями.
        # Документы со статусом "Требует проверки" не считаются подтверждённо актуальными.
        count = db.query(LegalDocument).count()
        db.add(SyncLog(
            source="Реестр подключённых официальных источников",
            status="NEEDS_CONNECTOR",
            message=f"Проверка запущена {datetime.now(timezone.utc).isoformat()}. Документов в базе: {count}. Источники требуют настройки."
        ))
        db.commit()
    finally:
        db.close()
