import { lazy } from 'react';
export { prepareCalendar } from './page/startupCalendar';

export const CalendarPage = lazy(() => import('./CalendarPage'));
