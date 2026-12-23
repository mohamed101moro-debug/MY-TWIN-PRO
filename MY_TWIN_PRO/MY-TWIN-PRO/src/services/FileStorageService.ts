import * as DocumentPicker from 'expo-document-picker';
import { apiDelete, apiGet, apiUpload } from '../../lib/httpClient';

const MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024;

export interface LocalFileAsset {
  uri: string;
  name: string;
  mimeType?: string | null;
  size?: number | null;
}

export interface StoredUserFile {
  id: string;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
}

export interface StoredFileList {
  files: StoredUserFile[];
}

export interface SignedFileDownload {
  id: string;
  url: string;
  expires_in: number;
}

/**
 * MyTwin-owned file persistence.
 * The backend validates the authenticated owner and stores bytes in a private
 * Supabase Storage bucket; the client never receives service-role credentials.
 */
class FileStorageService {
  async pickAndUpload(): Promise<StoredUserFile | null> {
    const selection = await DocumentPicker.getDocumentAsync({
      type: '*/*',
      copyToCacheDirectory: true,
      multiple: false,
    });
    if (selection.canceled) return null;
    const asset = selection.assets?.[0];
    if (!asset?.uri || !asset.name) {
      throw new Error('FILE_SELECTION_INVALID');
    }
    return this.upload({
      uri: asset.uri,
      name: asset.name,
      mimeType: asset.mimeType,
      size: asset.size,
    });
  }

  async upload(asset: LocalFileAsset): Promise<StoredUserFile> {
    if (!asset?.uri || !asset.name?.trim()) {
      throw new Error('FILE_ASSET_INVALID');
    }
    if (typeof asset.size === 'number' && asset.size > MAX_FILE_SIZE_BYTES) {
      throw new Error('FILE_TOO_LARGE');
    }
    const result = await apiUpload('/api/files', {
      uri: asset.uri,
      name: asset.name,
      type: asset.mimeType || 'application/octet-stream',
    });
    if (!result?.id || !result?.file_name) {
      throw new Error('FILE_UPLOAD_RESPONSE_INVALID');
    }
    return result as StoredUserFile;
  }

  async list(limit = 50, offset = 0): Promise<StoredFileList> {
    if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
      throw new Error('FILE_LIST_LIMIT_INVALID');
    }
    if (!Number.isInteger(offset) || offset < 0 || offset > 10000) {
      throw new Error('FILE_LIST_OFFSET_INVALID');
    }
    return apiGet(`/api/files?limit=${limit}&offset=${offset}`);
  }

  async getDownload(id: string): Promise<SignedFileDownload> {
    if (!id?.trim()) throw new Error('FILE_ID_REQUIRED');
    return apiGet(`/api/files/${encodeURIComponent(id)}/download`);
  }

  async delete(id: string): Promise<void> {
    if (!id?.trim()) throw new Error('FILE_ID_REQUIRED');
    await apiDelete(`/api/files/${encodeURIComponent(id)}`);
  }
}

export const fileStorageService = new FileStorageService();
