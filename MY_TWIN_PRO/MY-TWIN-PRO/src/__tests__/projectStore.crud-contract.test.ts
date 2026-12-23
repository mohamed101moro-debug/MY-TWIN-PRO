import { apiGet, apiPost, apiPut, apiDelete } from '../../lib/httpClient';
import { useProjectStore } from '../../store/useProjectStore';

jest.mock('../../lib/httpClient', () => ({
  apiGet: jest.fn(),
  apiPost: jest.fn(),
  apiPut: jest.fn(),
  apiDelete: jest.fn(),
}));

const serverProject = (id: string, title: string) => ({
  id,
  user_id: 'owner-a',
  type: 'tool',
  title,
  preview: 'preview',
  created_at: '2026-12-20T00:00:00Z',
  updated_at: '2026-12-20T00:00:00Z',
  data: { __mytwin_meta: { state: 'working', progress: 15, aiContext: {} }, note: 'persisted' },
  tags: ['test'],
  pinned: false,
});

beforeEach(() => {
  jest.clearAllMocks();
  useProjectStore.setState({ projects: [], ownerId: 'owner-a', loading: false, error: null });
});

it('completes project create, list, update and delete through the API contract', async () => {
  (apiPost as jest.Mock).mockResolvedValueOnce({ project: serverProject('p-1', 'Created') });
  const created = await useProjectStore.getState().addProject({
    type: 'tool',
    title: 'Created',
    preview: 'preview',
    data: {},
    tags: ['test'],
    pinned: false,
  });

  expect(apiPost).toHaveBeenCalledWith('/api/projects', expect.objectContaining({
    type: 'tool',
    title: 'Created',
    data: expect.objectContaining({
      __mytwin_meta: expect.objectContaining({ state: 'working', progress: 0 }),
    }),
  }));
  expect(created?.id).toBe('p-1');
  expect(useProjectStore.getState().projects[0].id).toBe('p-1');

  (apiGet as jest.Mock).mockResolvedValueOnce({ projects: [serverProject('p-1', 'Created')] });
  await useProjectStore.getState().fetchProjects('owner-a');
  expect(apiGet).toHaveBeenCalledWith('/api/projects');
  expect(useProjectStore.getState().projects[0].title).toBe('Created');

  (apiPut as jest.Mock).mockResolvedValueOnce({ project: serverProject('p-1', 'Updated') });
  await useProjectStore.getState().updateProject('p-1', { title: 'Updated' });
  expect(apiPut).toHaveBeenCalledWith('/api/projects/p-1', expect.objectContaining({
    title: 'Updated',
  }));
  expect(useProjectStore.getState().projects[0].title).toBe('Updated');

  (apiDelete as jest.Mock).mockResolvedValueOnce({ status: 'deleted', id: 'p-1' });
  await expect(useProjectStore.getState().deleteProject('p-1', 'owner-a')).resolves.toBe(true);
  expect(apiDelete).toHaveBeenCalledWith('/api/projects/p-1');
  expect(useProjectStore.getState().projects).toHaveLength(0);
});

it('does not issue CRUD mutations without an active owner', async () => {
  useProjectStore.setState({ ownerId: null, projects: [] });
  await expect(useProjectStore.getState().addProject({
    type: 'tool', title: 'No owner', preview: '', data: {}, tags: [], pinned: false,
  })).resolves.toBeNull();
  await useProjectStore.getState().updateProject('p-1', { title: 'No owner' });
  await expect(useProjectStore.getState().deleteProject('p-1')).resolves.toBe(false);
  expect(apiPost).not.toHaveBeenCalled();
  expect(apiPut).not.toHaveBeenCalled();
  expect(apiDelete).not.toHaveBeenCalled();
});
