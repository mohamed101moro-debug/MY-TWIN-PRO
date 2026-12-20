import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { apiPost, apiGet, apiPut, apiDelete } from '../lib/httpClient';

export type ProjectType = 'chat' | 'study' | 'code_lab' | 'business' | 'life_coach' | 'dream' | 'content' | 'image_lab' | 'smart_home' | 'task' | 'tool' | 'image';
export type ProjectState = 'planning' | 'working' | 'completed' | 'archived' | 'cancelled';

export interface ProjectItem {
  id: string;
  type: ProjectType;
  title: string;
  preview: string;
  created_at: string;
  updated_at: string;
  data: Record<string, any>;
  tags: string[];
  pinned: boolean;
  state: ProjectState;
  progress: number;
  aiContext: Record<string, any>;
}

interface ProjectStore {
  projects: ProjectItem[];
  ownerId: string | null;
  loading: boolean;
  error: string | null;
  fetchProjects: (userId: string) => Promise<void>;
  addProject: (project: Omit<ProjectItem, 'id' | 'created_at' | 'updated_at' | 'state' | 'progress' | 'aiContext'> & { user_id?: string }) => Promise<ProjectItem | null>;
  updateProject: (id: string, updates: Partial<ProjectItem>) => Promise<void>;
  deleteProject: (id: string, userId?: string) => Promise<boolean>;
  getProjectsByType: (type: ProjectType) => ProjectItem[];
  getProjectsByState: (state: ProjectState) => ProjectItem[];
  searchProjects: (query: string) => ProjectItem[];
  updateProjectState: (id: string, state: ProjectState) => void;
  updateProjectProgress: (id: string, progress: number) => void;
  updateProjectAiContext: (id: string, context: Record<string, any>) => void;
  clearProjects: () => void;
}

const META_KEY = '__mytwin_meta';

function toApiProject(project: ProjectItem) {
  return {
    type: project.type,
    title: project.title,
    preview: project.preview,
    data: {
      ...(project.data || {}),
      [META_KEY]: {
        state: project.state,
        progress: project.progress,
        aiContext: project.aiContext || {},
      },
    },
    tags: project.tags || [],
    pinned: !!project.pinned,
  };
}

function fromApiProject(row: any): ProjectItem {
  const rawData = row?.data && typeof row.data === 'object' && !Array.isArray(row.data)
    ? { ...row.data }
    : {};
  const meta = rawData[META_KEY] && typeof rawData[META_KEY] === 'object' ? rawData[META_KEY] : {};
  delete rawData[META_KEY];
  return {
    ...row,
    data: rawData,
    state: meta.state || 'working',
    progress: Number.isFinite(Number(meta.progress)) ? Math.min(100, Math.max(0, Number(meta.progress))) : 0,
    aiContext: meta.aiContext && typeof meta.aiContext === 'object' ? meta.aiContext : {},
    tags: Array.isArray(row?.tags) ? row.tags : [],
    pinned: row?.pinned === true,
  } as ProjectItem;
}

export const useProjectStore = create<ProjectStore>()(
  persist(
    (set, get) => ({
      projects: [],
      ownerId: null,
      loading: false,
      error: null,

      fetchProjects: async (userId: string) => {
        if (!userId) {
          set({ projects: [], ownerId: null, loading: false, error: null });
          return;
        }
        if (get().ownerId !== userId) {
          set({ projects: [], ownerId: userId, loading: true, error: null });
        } else {
          set({ loading: true, error: null });
        }
        try {
          const res = await apiGet('/api/projects');
          // A late response must never repopulate a cache after the active account changes.
          if (get().ownerId !== userId) return;
          const rows = res?.projects || res?.data?.projects || [];
          const projects = Array.isArray(rows) ? rows.map(fromApiProject) : [];
          set({ projects, ownerId: userId, loading: false, error: null });
        } catch {
          if (get().ownerId === userId) {
            set({ error: 'Failed to fetch projects', loading: false });
          }
        }
      },

      addProject: async (project) => {
        const ownerId = get().ownerId;
        if (!ownerId) { set({ error: 'Authentication required' }); return null; }
        const now = new Date().toISOString();
        const draft: ProjectItem = {
          ...project,
          id: '',
          created_at: now,
          updated_at: now,
          state: 'working',
          progress: 0,
          aiContext: {},
        };
        try {
          const response = await apiPost('/api/projects', toApiProject(draft));
          if (get().ownerId !== ownerId) return null;
          const saved = fromApiProject(response?.project || response?.data?.project || response);
          if (!saved.id) throw new Error('PROJECT_CREATE_NOT_CONFIRMED');
          set((state) => ({ projects: [saved, ...state.projects.filter((item) => item.id !== saved.id)], error: null }));
          return saved;
        } catch {
          if (get().ownerId === ownerId) set({ error: 'Failed to save project' });
          return null;
        }
      },

      updateProject: async (id, updates) => {
        const ownerId = get().ownerId;
        if (!ownerId) return;
        const current = get().projects.find((item) => item.id === id);
        if (!current) return;
        const next: ProjectItem = { ...current, ...updates, id, updated_at: new Date().toISOString() };
        try {
          const response = await apiPut(`/api/projects/${encodeURIComponent(id)}`, toApiProject(next));
          if (get().ownerId !== ownerId) return;
          const saved = fromApiProject(response?.project || response);
          if (!saved.id) throw new Error('PROJECT_UPDATE_NOT_CONFIRMED');
          set((state) => ({
            projects: state.projects.map((item) => item.id === id ? saved : item),
            error: null,
          }));
        } catch {
          if (get().ownerId === ownerId) set({ error: 'Failed to update project' });
        }
      },

      deleteProject: async (id, _userId) => {
        const ownerId = get().ownerId;
        if (!ownerId) return false;
        try {
          await apiDelete(`/api/projects/${encodeURIComponent(id)}`);
          if (get().ownerId !== ownerId) return false;
          set((state) => ({ projects: state.projects.filter((item) => item.id !== id), error: null }));
          return true;
        } catch {
          if (get().ownerId === ownerId) set({ error: 'Failed to delete project' });
          return false;
        }
      },

      getProjectsByType: (type) => get().projects.filter((project) => project.type === type),
      getProjectsByState: (state) => get().projects.filter((project) => project.state === state),

      searchProjects: (query) => {
        const q = query.toLowerCase();
        return get().projects.filter((project) =>
          project.title.toLowerCase().includes(q) ||
          project.preview.toLowerCase().includes(q) ||
          project.tags.some((tag) => tag.toLowerCase().includes(q))
        );
      },

      updateProjectState: (id, state) => {
        void get().updateProject(id, { state });
      },
      updateProjectProgress: (id, progress) => {
        void get().updateProject(id, { progress: Math.min(100, Math.max(0, progress)) });
      },
      updateProjectAiContext: (id, context) => {
        const current = get().projects.find((project) => project.id === id);
        if (!current) return;
        void get().updateProject(id, { aiContext: { ...current.aiContext, ...context } });
      },
      clearProjects: () => set({ projects: [], ownerId: null, loading: false, error: null }),
    }),
    {
      name: 'mytwin-projects-v3',
      version: 3,
      storage: createJSONStorage(() => AsyncStorage),
      partialize: (state) => ({ projects: state.projects.slice(0, 100), ownerId: state.ownerId }),
    }
  )
);
