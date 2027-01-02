import { useSidebarInbox, type SidebarObserverProps } from './useSidebarInbox';

export default function SidebarCountsObserver(props: SidebarObserverProps) {
    useSidebarInbox(props);
    return null;
}
