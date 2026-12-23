"""Authenticated API for private user file uploads and retrieval."""
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from starlette.concurrency import run_in_threadpool

from app.api.dependencies.auth import get_current_user_id
from app.infrastructure.storage.file_storage import (
    MAX_FILE_SIZE_BYTES, FileStorageError, file_storage,
)

router = APIRouter(prefix="/api/files", tags=["files"])


def _raise_file_error(exc: FileStorageError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc


@router.post("", status_code=201)
async def upload_user_file(
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
):
    try:
        content = await file.read(MAX_FILE_SIZE_BYTES + 1)
        if len(content) > MAX_FILE_SIZE_BYTES:
            raise HTTPException(status_code=413, detail="file_too_large")
        return await run_in_threadpool(
            file_storage.upload, user_id, file.filename or "", content, file.content_type,
        )
    except FileStorageError as exc:
        _raise_file_error(exc)
    finally:
        await file.close()


@router.get("")
async def list_user_files(
    user_id: str = Depends(get_current_user_id),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
):
    try:
        return {"files": await run_in_threadpool(file_storage.list_for_user, user_id, limit, offset)}
    except FileStorageError as exc:
        _raise_file_error(exc)


@router.get("/{file_id}/download")
async def create_file_download_url(
    file_id: str,
    user_id: str = Depends(get_current_user_id),
):
    try:
        return await run_in_threadpool(file_storage.signed_download_url, user_id, file_id)
    except FileStorageError as exc:
        _raise_file_error(exc)


@router.delete("/{file_id}", status_code=204)
async def delete_user_file(
    file_id: str,
    user_id: str = Depends(get_current_user_id),
):
    try:
        await run_in_threadpool(file_storage.delete, user_id, file_id)
        return None
    except FileStorageError as exc:
        _raise_file_error(exc)
