import { lazy } from 'react';

export const loadNewsReaderWindow = () => import('./page/NewsReaderWindow');
export const ReaderDashboard = lazy(() => import('./ReaderDashboard'));
