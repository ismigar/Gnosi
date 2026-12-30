import { lazy } from 'react';
export { prepareGraph } from './page/useGraphServerData';

export const GraphPage = lazy(() => import('./GraphPage'));
