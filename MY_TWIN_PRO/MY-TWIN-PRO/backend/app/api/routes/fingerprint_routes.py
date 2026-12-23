from fastapi import APIRouter, Query, Depends
from app.api.dependencies.user_scope import enforce_user_scope

router = APIRouter(prefix="/api/fingerprint", tags=["fingerprint"], dependencies=[Depends(enforce_user_scope)])

@router.post("/generate")
async def generate(user_id: str = Query(...), lang: str = "ar"):
    from app.features.digital_fingerprint import fingerprint_engine
    return await fingerprint_engine.generate_fingerprint(user_id, lang)

@router.get("/get")
async def get(user_id: str = Query(...)):
    from app.features.digital_fingerprint import fingerprint_engine
    return await fingerprint_engine.get_fingerprint(user_id) or {"fingerprint": None}
