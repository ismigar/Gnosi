import { monitorPending } from '../bookshop/pending';
import { watchArrivals } from './appleArrivals';
import { useEffect } from 'react';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { watchAppleReading } from './appleReadingSync';

export default function AppleReadingMonitor() {
    const scope = useRequestContext();
    useEffect(() => watchAppleReading(scope), [scope]);
    useEffect(() => watchArrivals(scope), [scope]);
    useEffect(() => monitorPending(scope), [scope]);
    return null;
}
