"""Authenticated, owner-scoped project persistence API.

The projects table stores project metadata in its native columns and UI-only
state/progress/AI context inside the existing JSONB `data` column.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.dependencies.auth import get_current_user_id

router = APIRouter(prefix="/api", tags=["projects"])


class ProjectCreate(BaseModel):
    type: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=180)
    preview: str = Field("", max_length=2000)
    data: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    pinned: bool = False


class ProjectUpdate(BaseModel):
    type: Optional[str] = Field(None, min_length=1, max_length=64)
    title: Optional[str] = Field(None, min_length=1, max_length=180)
    preview: Optional[str] = Field(None, max_length=2000)
    data: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    pinned: Optional[bool] = None


def _database():
    from app.infrastructure.database.supabase_client import get_supabase_client
    client = get_supabase_client()
    if client is None:
        raise HTTPException(status_code=503, detail="PROJECT_STORE_UNAVAILABLE")
    return client


@router.get("/projects")
async def get_projects(
    project_type: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    user_id: str = Depends(get_current_user_id),
):
    try:
        query = _database().table("projects").select("*").eq("user_id", user_id)
        if project_type:
            query = query.eq("type", project_type)
        response = query.order("created_at", desc=True).limit(limit).execute()
        return {"projects": response.data or []}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="PROJECT_LIST_FAILED") from exc


@router.post("/projects", status_code=201)
async def create_project(
    request: ProjectCreate,
    user_id: str = Depends(get_current_user_id),
):
    try:
        payload = request.dict()
        payload["user_id"] = user_id
        response = _database().table("projects").insert(payload).select("*").execute()
        rows = response.data or []
        if not rows:
            raise HTTPException(status_code=503, detail="PROJECT_CREATE_NOT_CONFIRMED")
        return {"project": rows[0]}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="PROJECT_CREATE_FAILED") from exc


@router.get("/projects/{project_id}")
async def get_project(
    project_id: str,
    user_id: str = Depends(get_current_user_id),
):
    try:
        response = (
            _database().table("projects").select("*")
            .eq("id", project_id).eq("user_id", user_id).limit(1).execute()
        )
        rows = response.data or []
        if not rows:
            raise HTTPException(status_code=404, detail="PROJECT_NOT_FOUND")
        return {"project": rows[0]}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="PROJECT_READ_FAILED") from exc


@router.put("/projects/{project_id}")
async def update_project(
    project_id: str,
    request: ProjectUpdate,
    user_id: str = Depends(get_current_user_id),
):
    updates = request.dict(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="PROJECT_UPDATE_EMPTY")
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    try:
        response = (
            _database().table("projects").update(updates)
            .eq("id", project_id).eq("user_id", user_id).select("*").limit(1).execute()
        )
        rows = response.data or []
        if not rows:
            raise HTTPException(status_code=404, detail="PROJECT_NOT_FOUND")
        return {"project": rows[0]}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="PROJECT_UPDATE_FAILED") from exc


@router.delete("/projects/{project_id}")
async def delete_project(
    project_id: str,
    user_id: str = Depends(get_current_user_id),
):
    try:
        client = _database()
        existing = (
            client.table("projects").select("id")
            .eq("id", project_id).eq("user_id", user_id).limit(1).execute()
        )
        if not (existing.data or []):
            raise HTTPException(status_code=404, detail="PROJECT_NOT_FOUND")
        client.table("projects").delete().eq("id", project_id).eq("user_id", user_id).execute()
        return {"status": "deleted", "id": project_id}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="PROJECT_DELETE_FAILED") from exc


@router.get("/projects/stats/{requested_user_id}")
async def get_project_stats(
    requested_user_id: str,
    user_id: str = Depends(get_current_user_id),
):
    if requested_user_id != user_id:
        raise HTTPException(status_code=403, detail="user_scope_mismatch")
    try:
        response = _database().table("projects").select("type").eq("user_id", user_id).execute()
        rows = response.data or []
        by_type: Dict[str, int] = {}
        for project in rows:
            project_type = project.get("type", "other")
            by_type[project_type] = by_type.get(project_type, 0) + 1
        return {"total": len(rows), "by_type": by_type}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="PROJECT_STATS_FAILED") from exc
