"""
CODE LAB ROUTES – مسارات موحدة (Code Lab + Engineering Brain)
==============================================================
- تحليل الأفكار، بدء المشاريع، مراجعة الكود، اتخاذ القرارات
- Startup Mode، DevOps، Performance، Project Health
"""
import logging
from fastapi import APIRouter, HTTPException, Depends
from app.api.errors import capability_failure
from app.api.dependencies.user_scope import enforce_user_scope
from app.api.dependencies.capabilities import require_daily_feature
from pydantic import BaseModel
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/code-lab", tags=["code-lab"], dependencies=[Depends(enforce_user_scope)])

# ============================================================
# نماذج الطلبات
# ============================================================
class IdeaRequest(BaseModel):
    user_id: str
    idea: str
    lang: str = "ar"

class ProjectRequest(BaseModel):
    user_id: str
    idea: str
    frontend: str = "react"
    backend: str = "fastapi"
    database: str = "postgresql"
    lang: str = "ar"

class ReviewRequest(BaseModel):
    user_id: str
    code: str
    lang: str = "Python"

class DecisionRequest(BaseModel):
    user_id: str
    question: str
    options: List[str] = []
    lang: str = "ar"

class HealthRequest(BaseModel):
    user_id: str
    project_id: str
    lang: str = "ar"

class DevOpsRequest(BaseModel):
    user_id: str
    frontend: str = "react"
    backend: str = "fastapi"
    database: str = "postgresql"
    lang: str = "ar"

# ============================================================
# المسارات الفعلية (بدون تكرار)
# ============================================================
@router.post("/analyze-idea", dependencies=[Depends(require_daily_feature("code_lab"))])
async def analyze_idea(req: IdeaRequest):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        return await code_lab.analyze_idea(req.user_id, req.idea, req.lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")

@router.post("/start-project", dependencies=[Depends(require_daily_feature("code_lab"))])
async def start_project(req: ProjectRequest):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        stack = {"frontend": req.frontend, "backend": req.backend, "database": req.database}
        return await code_lab.start_project(req.user_id, req.idea, stack, req.lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")

@router.post("/review-code", dependencies=[Depends(require_daily_feature("code_lab"))])
async def review_code(req: ReviewRequest):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        return await code_lab.review_code(req.user_id, req.code, req.lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")

@router.post("/make-decision", dependencies=[Depends(require_daily_feature("code_lab"))])
async def make_decision(req: DecisionRequest):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        return await code_lab.make_decision(req.question, req.options, {}, req.lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")

@router.get("/dashboard/{user_id}")
async def dashboard(user_id: str, lang: str = "ar"):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        return await code_lab.get_cto_dashboard(user_id, lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")

@router.post("/startup-mode", dependencies=[Depends(require_daily_feature("code_lab"))])
async def startup_mode(req: IdeaRequest):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        return await code_lab.startup_mode(req.user_id, req.idea, req.lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")

@router.post("/project-health", dependencies=[Depends(require_daily_feature("code_lab"))])
async def project_health(req: HealthRequest):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        return await code_lab.get_project_health(req.user_id, req.project_id, req.lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")

@router.post("/generate-devops", dependencies=[Depends(require_daily_feature("code_lab"))])
async def generate_devops(req: DevOpsRequest):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        stack = {"frontend": req.frontend, "backend": req.backend, "database": req.database}
        return await code_lab.devops.generate_docker_files(stack, req.lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")

@router.post("/generate-code", dependencies=[Depends(require_daily_feature("code_lab"))])
async def generate_code(req: ReviewRequest):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        return await code_lab.generate_code(req.user_id, req.code, req.lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")

@router.post("/debug", dependencies=[Depends(require_daily_feature("code_lab"))])
async def debug(req: ReviewRequest):
    try:
        from app.features.code_lab.code_lab_orchestrator import code_lab
        return await code_lab.debug_code(req.user_id, req.code, req.lang)
    except HTTPException:
        raise
    except Exception:
        raise capability_failure(logger, "code_lab")
