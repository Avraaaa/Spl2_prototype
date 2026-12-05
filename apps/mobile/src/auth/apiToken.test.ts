import { getApiClient } from '@datasoft/shared-api';
import { initApiClient, setActiveToken } from './apiToken';

describe('apiToken', () => {
  it('sends the active bearer token on requests once configured', async () => {
    const fetch = jest.fn<Promise<Response>, [Request]>(async () =>
      new Response(JSON.stringify({}), { status: 200, headers: { 'Content-Type': 'application/json' } }),
    );
    initApiClient({ fetch });
    setActiveToken('a-real-token');

    await getApiClient().GET('/api/auth/me/');

    const request = fetch.mock.calls[0]![0];
    expect(request.headers.get('Authorization')).toBe('Bearer a-real-token');
  });

  it('sends no Authorization header once the token is cleared', async () => {
    const fetch = jest.fn<Promise<Response>, [Request]>(async () =>
      new Response(JSON.stringify({}), { status: 200, headers: { 'Content-Type': 'application/json' } }),
    );
    initApiClient({ fetch });
    setActiveToken(null);

    await getApiClient().GET('/api/auth/me/');

    const request = fetch.mock.calls[0]![0];
    expect(request.headers.get('Authorization')).toBeNull();
  });
});
