import { lazy } from 'react';

export { ResourceEditorialPreview } from './records/process-resource/ResourceEditorialPreview';

export const LiteraturePage = lazy(() => import('./LiteraturePage'));

export const ResourceProcessingMonitor = lazy(async () => ({
    default: (await import('./records/process-resource/ResourceProcessingMonitor')).ResourceProcessingMonitor,
}));
export { getResourceProcessingTasks, subscribeResourceProcessingTasks, restoreResourceProcessingTask, resetResourceProcessingTasks } from './records/process-resource/resourceProcessingTasks';
