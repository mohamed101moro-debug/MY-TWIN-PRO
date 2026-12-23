import { apiPost, apiPut, apiDelete } from '../../lib/httpClient';

describe('HTTP retry safety', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    jest.clearAllMocks();
    global.fetch = jest.fn().mockRejectedValue(new Error('Network request failed')) as any;
  });

  afterEach(() => {
    global.fetch = originalFetch;
  });

  it('does not replay POST writes after an ambiguous network failure', async () => {
    await expect(apiPost('/api/projects', { title: 'one-time write' }))
      .rejects.toThrow('لا يوجد اتصال بالإنترنت');
    expect(global.fetch).toHaveBeenCalledTimes(1);
  });

  it('does not replay PUT updates after an ambiguous network failure', async () => {
    await expect(apiPut('/api/projects/project-1', { title: 'updated' }))
      .rejects.toThrow('لا يوجد اتصال بالإنترنت');
    expect(global.fetch).toHaveBeenCalledTimes(1);
  });

  it('does not replay DELETE operations after an ambiguous network failure', async () => {
    await expect(apiDelete('/api/projects/project-1'))
      .rejects.toThrow('لا يوجد اتصال بالإنترنت');
    expect(global.fetch).toHaveBeenCalledTimes(1);
  });
});
