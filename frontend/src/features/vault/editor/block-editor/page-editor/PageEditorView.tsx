import { Suspense } from 'react';
import { AppleReadingPanel } from '../../../../literature';
import { CompactPageHeader } from './CompactPageHeader';
import { PageBody } from './PageBody';
import { PageHero } from './PageHero';
import { ManagedIndexReview } from './ManagedIndexReview';
import { PageLinksPanel } from './PageLinksPanel';
import { PageModals } from './PageModals';
import { PagePropertiesPanel } from './PagePropertiesPanel';
import { PageTitle } from './PageTitle';
import type { PageEditorController } from './usePageEditorController';
import './page-width.css';
import './page-tools.css';
export function PageEditorView({ context }: { context: PageEditorController }) {
  const { isFocusMode, contentRef, metadata, showKnowledgePanels, isPropertiesOpen, isLinksInfoOpen, breadcrumbs, t } = context;
  const plainPage = !metadata.cover && !metadata.icon;
  const trail = !isFocusMode && breadcrumbs && breadcrumbs.length > 0 && (
    <nav
      aria-label={t('shell.breadcrumbs', 'Breadcrumbs')}
      className="vault-page-breadcrumbs flex flex-wrap items-center gap-1 text-xs text-[var(--text-secondary)] mb-1"
    >
      {breadcrumbs.map((crumb, index) => (
        <span key={index} className="inline-flex items-center gap-1 min-w-0">
          {index > 0 && <span className="opacity-40 select-none">/</span>}
          <button
            type="button"
            title={typeof crumb.label === 'string' ? crumb.label : undefined}
            onClick={crumb.onClick}
            className="hover:text-[var(--text-primary)] hover:bg-[var(--bg-secondary)] px-1.5 py-0.5 -mx-1 rounded transition-colors truncate max-w-[200px]"
          >
            {crumb.label}
          </button>
        </span>
      ))}
    </nav>
  );
  return (<div className={`vault-page-editor ${context.isFreeWidth ? 'vault-page-editor--free-width' : ''} ${isFocusMode ? 'vault-page-editor--focus' : ''} w-full min-w-0 flex justify-center bg-[var(--bg-primary)] min-h-full transition-colors duration-300`}>
    <div ref={contentRef} className="vault-page-sheet max-w-7xl w-full flex flex-col min-h-full bg-[var(--bg-primary)] relative transition-colors duration-300">
      <div className={plainPage && !context.isPageHeaderCompact ? 'vault-page-tools' : 'contents'}>
        <CompactPageHeader context={context} />
        {plainPage && trail}
        <PageHero context={context} />
      </div>

      <div className={`vault-page-overview px-16 pb-2 ${metadata.cover ? '' : 'vault-page-overview--bare'} ${metadata.icon ? 'vault-page-overview--with-icon' : 'vault-page-overview--without-icon'}`}>
        <div className="mb-4 space-y-1.5">
          {!plainPage && trail}
          <PageTitle context={context} />
          {!isFocusMode && context.isReferenceRecord && context.currentTableId && typeof metadata.apple_books_source === 'string' && (
            <Suspense fallback={null}><AppleReadingPanel pageId={context.noteFilename} tableId={context.currentTableId}
              library={metadata.apple_books_library} source={metadata.apple_books_source} stored={metadata.apple_books_reading}
              editable={context.isEditable && context.isEditor && !context.isEditLocked}
              onSave={context.handleMetaChange} /></Suspense>
          )}
          {showKnowledgePanels && <div
            className="vault-page-summary-grid items-start px-1 mb-1.5"
            data-expanded={isPropertiesOpen || isLinksInfoOpen}
          >
            <PagePropertiesPanel context={context} />

            <PageLinksPanel context={context} />
          </div>}
        </div>
      </div>
      {!isFocusMode && <ManagedIndexReview key={context.noteFilename} context={context} />}
      <PageBody context={context} />
    </div>
    <PageModals context={context} /></div>);
}
