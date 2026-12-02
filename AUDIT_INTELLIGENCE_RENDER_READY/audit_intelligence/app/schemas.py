from pydantic import BaseModel, ConfigDict
from typing import Optional

class LoginIn(BaseModel):
    username: str
    password: str

class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    model_config = ConfigDict(from_attributes=True)

class DocumentIn(BaseModel):
    title: str
    category: str = "Нормативный документ"
    number: str = ""
    adopted_date: str = ""
    authority: str = ""
    status: str = "Требует проверки"
    source_url: str = ""
    source_name: str = ""
    text: str = ""

class CaseIn(BaseModel):
    case_number: str
    debtor: str
    court: str = ""
    procedure: str = "Наблюдение"
    status: str = "Открыто"
    notes: str = ""

class ReportIn(BaseModel):
    case_id: int
    title: str
    findings: str
    conclusion: str = ""

class InviteUserIn(BaseModel):
    email: str
    full_name: str = ""
    password: str
    role: str = "auditor"
    company_id: Optional[int] = None
