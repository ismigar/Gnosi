import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import type { SidebarNavItem } from './appSidebarModel';
import { useStartupData } from './useStartupData';

export default function StartupData({ items }: { readonly items: readonly SidebarNavItem[] }) {
  const scope = useRequestContext();
  useStartupData(items, scope);
  return null;
}
