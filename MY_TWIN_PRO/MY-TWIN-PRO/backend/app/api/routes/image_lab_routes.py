"""
Image Lab API Routes v2.0 — توليد وتحليل وتعديل الصور
"""
from fastapi import APIRouter, HTTPException, Depends
from app.api.dependencies.auth import get_current_user_id
from app.api.dependencies.capabilities import require_daily_feature
from app.api.dependencies.user_scope import enforce_user_scope
from app.api.dependencies.capabilities import require_feature_flag
from pydantic import BaseModel
from typing import Optional

router = APIRouter(prefix="/api/image-lab", tags=["image-lab"], dependencies=[Depends(enforce_user_scope), Depends(require_feature_flag("vision_enabled"))])

class ImageRequest(BaseModel):
    user_id: Optional[str] = None
    prompt: str
    style: str = "realistic"
    lighting: str = ""
    camera: str = ""
    negative: str = ""
    language: str = "ar"

class EnhanceRequest(BaseModel):
    user_id: Optional[str] = None
    prompt: str
    language: str = "ar"

class AnalyzeRequest(BaseModel):
    user_id: str
    image_base64: str
    language: str = "ar"

class EditRequest(BaseModel):
    user_id: str
    operation: str
    image_base64: str

@router.post("/generate", dependencies=[Depends(require_daily_feature("image_lab"))])
async def generate(req: ImageRequest, user_id: str = Depends(get_current_user_id)):
    try:
        from app.features.image_lab.image_orchestrator import image_lab
        return await image_lab.generate(user_id, req.prompt, req.style, req.lighting, req.camera, req.negative, req.language)
    except Exception as e:
        raise HTTPException(500, str(e))

@router.post("/enhance-prompt", dependencies=[Depends(require_daily_feature("image_lab"))])
async def enhance_prompt(req: EnhanceRequest, user_id: str = Depends(get_current_user_id)):
    try:
        from app.features.image_lab.image_orchestrator import image_lab
        return await image_lab.enhance_prompt(user_id, req.prompt)
    except Exception as e:
        raise HTTPException(500, str(e))

@router.post("/analyze", dependencies=[Depends(require_daily_feature("image_lab"))])
async def analyze(req: AnalyzeRequest):
    try:
        from app.features.image_lab.image_orchestrator import image_lab
        return await image_lab.analyze_image(req.image_base64, req.language)
    except Exception as e:
        raise HTTPException(500, str(e))

@router.post("/edit", dependencies=[Depends(require_daily_feature("image_lab"))])
async def edit(req: EditRequest):
    try:
        from app.features.image_lab.image_orchestrator import image_lab
        return await image_lab.edit_image(req.operation, req.image_base64)
    except Exception as e:
        raise HTTPException(500, str(e))

@router.get("/dashboard/{user_id}")
async def dashboard(user_id: str, lang: str = "ar"):
    try:
        from app.features.image_lab.image_orchestrator import image_lab
        return await image_lab.get_dashboard(user_id, lang)
    except Exception as e:
        raise HTTPException(500, str(e))
