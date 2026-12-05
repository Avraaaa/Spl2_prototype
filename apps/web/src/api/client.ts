/** The client itself now lives in @datasoft/shared-api (used by web and mobile). */
export { createApiClient, readCookie, configureApiClient, getApiClient } from '@datasoft/shared-api';
export type { ApiClient, ClientOptions } from '@datasoft/shared-api';

import { getApiClient } from '@datasoft/shared-api';

export const api = getApiClient();
