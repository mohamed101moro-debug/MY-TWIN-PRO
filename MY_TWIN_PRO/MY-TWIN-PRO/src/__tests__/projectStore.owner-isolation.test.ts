import { apiGet, apiPost, apiPut, apiDelete } from '../../lib/httpClient';
import { useProjectStore } from '../../store/useProjectStore';

jest.mock('../../lib/httpClient', () => ({
  apiGet: jest.fn(),
  apiPost: jest.fn(),
  apiPut: jest.fn(),
  apiDelete: jest.fn(),
}));

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

function makeProject(id: string, title: string): any {
  return {
    id, type: 'chat', title, preview: '', created_at: '2026-12-20T00:00:00Z',
    updated_at: '2026-12-20T00:00:00Z', data: {}, tags: [], pinned: false,
    state: 'working', progress: 0, aiContext: {},
  };
}

beforeEach(() => {
  jest.clearAllMocks();
  useProjectStore.setState({ projects: [], ownerId: null, loading: false, error: null });
});

it('ignores a late project fetch from the previous account', async () => {
  const first = deferred<any>();
  (apiGet as jest.Mock).mockReturnValueOnce(first.promise).mockResolvedValueOnce({ projects: [makeProject('b-1', 'Account B')] });

  const requestA = useProjectStore.getState().fetchProjects('account-a');
  const requestB = useProjectStore.getState().fetchProjects('account-b');
  await requestB;
  first.resolve({ projects: [makeProject('a-1', 'Account A')] });
  await requestA;

  expect(useProjectStore.getState().ownerId).toBe('account-b');
  expect(useProjectStore.getState().projects.map((item) => item.id)).toEqual(['b-1']);
});

it('does not append a created project after the active account changes', async () => {
  const pending = deferred<any>();
  useProjectStore.setState({ ownerId: 'account-a', projects: [] });
  (apiPost as jest.Mock).mockReturnValueOnce(pending.promise);

  const request = useProjectStore.getState().addProject({
    type: 'chat', title: 'Account A project', preview: '', data: {}, tags: [], pinned: false,
    state: 'working', progress: 0, aiContext: {},
  });
  useProjectStore.setState({ ownerId: 'account-b', projects: [makeProject('b-1', 'Account B')] });
  pending.resolve(makeProject('a-1', 'Account A'));
  await request;

  expect(useProjectStore.getState().projects.map((item) => item.id)).toEqual(['b-1']);
});

it('does not apply a late update or delete to the next account cache', async () => {
  const update = deferred<any>();
  const deletion = deferred<void>();
  useProjectStore.setState({ ownerId: 'account-a', projects: [makeProject('a-1', 'Account A')] });
  (apiPut as jest.Mock).mockReturnValueOnce(update.promise);
  const updateRequest = useProjectStore.getState().updateProject('a-1', { title: 'Updated A' });
  useProjectStore.setState({ ownerId: 'account-b', projects: [makeProject('b-1', 'Account B')] });
  update.resolve(makeProject('a-1', 'Updated A'));
  await updateRequest;
  expect(useProjectStore.getState().projects.map((item) => item.id)).toEqual(['b-1']);

  useProjectStore.setState({ ownerId: 'account-a', projects: [makeProject('a-1', 'Account A')] });
  (apiDelete as jest.Mock).mockReturnValueOnce(deletion.promise);
  const deleteRequest = useProjectStore.getState().deleteProject('a-1');
  useProjectStore.setState({ ownerId: 'account-b', projects: [makeProject('b-1', 'Account B')] });
  deletion.resolve();
  expect(await deleteRequest).toBe(false);
  expect(useProjectStore.getState().projects.map((item) => item.id)).toEqual(['b-1']);
});
