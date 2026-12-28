import {
  Database,
  FileText,
  FolderClosed,
  Hash,
} from 'lucide-react';
import { useLayoutEffect, useRef } from 'react';

import { IconRenderer } from '../../ui/previews/IconRenderer';


export interface GlobalSearchResultItem {
  readonly folder: string;
  readonly icon: string;
  readonly id: string;
  readonly sourceDb: string | null;
  readonly tags: readonly string[];
  readonly title: string;
  readonly excerpt?: string;
}


interface GlobalSearchResultsProps {
  readonly items: readonly GlobalSearchResultItem[];
  readonly onHover: (index: number) => void;
  readonly onOpen: (index: number) => void;
  readonly selectedIndex: number;
}


function FolderIcon({ folder }: { readonly folder: string }): React.JSX.Element {
  const iconClassName = 'text-[var(--text-secondary)]';
  if (folder === 'Tasques') {
    return <Hash size={16} className={iconClassName} />;
  }
  if (folder === 'Notes') {
    return <FileText size={16} className={iconClassName} />;
  }
  return <FolderClosed size={16} className={iconClassName} />;
}


export function GlobalSearchResults({
  items,
  onHover,
  onOpen,
  selectedIndex,
}: GlobalSearchResultsProps): React.JSX.Element {
  const selectedButton = useRef<HTMLButtonElement>(null);
  const hoveredIndex = useRef<number | null>(null);

  useLayoutEffect(() => {
    if (hoveredIndex.current !== selectedIndex) {
      selectedButton.current?.scrollIntoView({ block: 'nearest' });
    }
    hoveredIndex.current = null;
  }, [selectedIndex]);

  return (
    <div className="p-2 space-y-1">
      {items.map((item, index) => {
        const isSelected = index === selectedIndex;
        return (
          <button
            key={item.id}
            ref={isSelected ? selectedButton : null}
            onClick={() => {
              onOpen(index);
            }}
            onMouseMove={() => {
              if (isSelected) return;
              hoveredIndex.current = index;
              onHover(index);
            }}
            className={`w-full flex items-center justify-between p-3 rounded-lg text-left transition-colors ${isSelected ? 'bg-[var(--sidebar-item-active)]' : 'hover:bg-[var(--bg-secondary)]'}`}
          >
            <div className="flex min-w-0 items-center gap-3 [overflow-wrap:anywhere]">
              {item.icon ? (
                <IconRenderer
                  icon={item.icon}
                  size={16}
                  className="shrink-0"
                />
              ) : (
                <FolderIcon folder={item.folder} />
              )}
              <div className="min-w-0">
                <h3 className={`text-sm font-medium ${isSelected ? 'text-[var(--gnosi-link)]' : 'text-[var(--text-primary)]'}`}>
                  {item.title}
                </h3>
                {item.excerpt ? <p className="mt-1 whitespace-pre-wrap text-xs text-[var(--text-secondary)]">{item.excerpt}</p> : null}
                <div className="flex flex-wrap items-center gap-2 mt-0.5">
                  {item.sourceDb ? (
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium px-1.5 py-0.5 rounded bg-[var(--bg-tertiary)] text-[var(--text-secondary)]">
                      <Database size={10} className="shrink-0" />
                      {item.sourceDb}
                    </span>
                  ) : (
                    <span className="text-[11px] font-medium px-1.5 py-0.5 rounded bg-[var(--bg-tertiary)] text-[var(--text-secondary)]">
                      {item.folder}
                    </span>
                  )}
                  {item.tags.map((tag) => (
                    <span
                      key={tag}
                      className="text-[11px] text-[var(--text-secondary)]"
                    >
                      #{tag}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </button>
        );
      })}
    </div>
  );
}
