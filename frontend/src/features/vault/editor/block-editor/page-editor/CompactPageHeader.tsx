import { BusySpinner } from '../../../../../shared/ui/loading/ActivityIndicator';
import { SavedFeedback } from '../../../../../shared/editor/SavedFeedback';
import { emitAppEvent } from '../../../../../shared/platform/app-events';
import { readablePageTitle } from '../../../../../shared/records/pageReferenceTitle';
import { CheckSquare, FileText, LayoutPanelLeft, Link2, PanelBottomOpen, Settings, Smile, Sparkles, SpellCheck2, X } from 'lucide-react';
import { IconRenderer } from '../../../../../shared/ui/previews/IconRenderer';
import { CollaborationPresence } from '../../CollaborationPresence';
import { PageActionsBar } from '../../PageActionsBar';
import type { PageEditorController } from './usePageEditorController';
import { PageSpellLanguage } from './PageSpellLanguage';

const NARROW_PANE_WIDTH = 560;

export function CompactPageHeader({ context }: { context: PageEditorController }) {
  const { isPageHeaderCompact, setIsIconPickerOpen, t, metadata, showKnowledgePanels, toggleCompactPanel, openCompactPanelPreview, scheduleCompactPanelPreviewClose, compactPanelPreview, isPropertiesOpen, properties, adhocProperties, compactPropertyPreviewItems, isLinksInfoOpen, compactLinkPreviewSections, pageActions, isActivePage, contentWidth, saveStatus, spellEnabled, spellLang, setSpellEnabled, isFloatingDockOpen, setIsFloatingDockOpen, noteFilename } = context;
  const isNarrowPane = contentWidth > 0 && contentWidth < NARROW_PANE_WIDTH;
  const separateActions = !metadata.cover && !isPageHeaderCompact && contentWidth < 960;
  const saveIndicator = saveStatus === 'saving' ? (
    <div className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-[var(--gnosi-primary)]/5 text-[var(--gnosi-primary)]/60 text-[10px] font-bold uppercase tracking-wider shrink-0">
      <BusySpinner size={12} />
      {t('editor.saving')}
    </div>
  ) : saveStatus === 'saved' ? (
    <SavedFeedback className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-[var(--gnosi-blue)]/5 text-[10px] font-bold uppercase tracking-wider shrink-0">
      <CheckSquare size={12} />
      {t('editor.saved')}
    </SavedFeedback>
  ) : saveStatus === 'error' ? (
    <div className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-[var(--status-error)]/5 text-[var(--status-error)]/60 text-[10px] font-bold uppercase tracking-wider shrink-0">
      <X size={12} />
      {t('editor.save_error')}
    </div>
  ) : null;

  return (
    <div className={`vault-page-compact-header ${isPageHeaderCompact ? '' : 'vault-page-compact-header--top'}${separateActions ? ' vault-page-compact-header--stacked' : ''}`}>
      {isPageHeaderCompact && (
        <div className="vault-page-compact-header__identity">
          <button
            type="button"
            className="vault-page-compact-header__icon"
            onClick={() => { setIsIconPickerOpen(true); }}
            title={t('common.icon')}
            aria-label={t('common.icon')}
          >
            {metadata.icon ? <IconRenderer icon={metadata.icon} size={18} /> : <FileText size={18} />}
          </button>
          <span className="vault-page-compact-header__title" title={readablePageTitle(metadata.title || '', context.idToTitle, t('editor.untitled'))}>
            {readablePageTitle(metadata.title || '', context.idToTitle, t('editor.untitled'))}
          </span>
        </div>
      )}
      <div className="vault-page-compact-header__actions">
        {saveIndicator}
        {isPageHeaderCompact && showKnowledgePanels && (
          <>
            <div className="vault-page-compact-header__preview-anchor">
              <button
                type="button"
                className="vault-page-compact-header__action"
                onClick={() => { toggleCompactPanel('properties'); }}
                onMouseEnter={() => { openCompactPanelPreview('properties'); }}
                onMouseLeave={scheduleCompactPanelPreviewClose}
                onFocus={() => { openCompactPanelPreview('properties'); }}
                onBlur={scheduleCompactPanelPreviewClose}
                title={t('editor.toggle_properties')}
                aria-label={t('editor.toggle_properties')}
                aria-describedby={compactPanelPreview === 'properties' ? 'vault-compact-properties-preview' : undefined}
                aria-expanded={isPropertiesOpen}
              >
                <Settings size={16} />
              </button>
              {compactPanelPreview === 'properties' && (
                <div
                  id="vault-compact-properties-preview"
                  role="tooltip"
                  className="vault-page-compact-header__preview"
                  onMouseEnter={() => { openCompactPanelPreview('properties'); }}
                  onMouseLeave={scheduleCompactPanelPreviewClose}
                >
                  <div className="vault-page-compact-header__preview-heading">
                    <Settings size={14} />
                    <span>{t('common.properties')}</span>
                    <span className="vault-page-compact-header__preview-count">{properties.length + adhocProperties.length}</span>
                  </div>
                  {compactPropertyPreviewItems.length > 0 ? (
                    <dl className="vault-page-compact-header__preview-list">
                      {compactPropertyPreviewItems.map(item => (
                        <div key={item.name} className="vault-page-compact-header__preview-row">
                          <dt>{item.name}</dt>
                          <dd title={item.value}>{item.value}</dd>
                        </div>
                      ))}
                    </dl>
                  ) : (
                    <p className="vault-page-compact-header__preview-empty">{t('common.empty')}</p>
                  )}
                </div>
              )}
            </div>
            <div className="vault-page-compact-header__preview-anchor">
              <button
                type="button"
                className="vault-page-compact-header__action"
                onClick={() => { toggleCompactPanel('links'); }}
                onMouseEnter={() => { openCompactPanelPreview('links'); }}
                onMouseLeave={scheduleCompactPanelPreviewClose}
                onFocus={() => { openCompactPanelPreview('links'); }}
                onBlur={scheduleCompactPanelPreviewClose}
                title={t('editor.links_and_mentions')}
                aria-label={t('editor.links_and_mentions')}
                aria-describedby={compactPanelPreview === 'links' ? 'vault-compact-links-preview' : undefined}
                aria-expanded={isLinksInfoOpen}
              >
                <Link2 size={16} />
              </button>
              {compactPanelPreview === 'links' && (
                <div
                  id="vault-compact-links-preview"
                  role="tooltip"
                  className="vault-page-compact-header__preview"
                  onMouseEnter={() => { openCompactPanelPreview('links'); }}
                  onMouseLeave={scheduleCompactPanelPreviewClose}
                >
                  <div className="vault-page-compact-header__preview-heading">
                    <Link2 size={14} />
                    <span>{t('editor.links_and_mentions')}</span>
                  </div>
                  <div className="vault-page-compact-header__preview-link-sections">
                    {compactLinkPreviewSections.map(section => (
                      <div key={section.key} className="vault-page-compact-header__preview-link-section">
                        <div className="vault-page-compact-header__preview-link-label">
                          <span>{section.label}</span>
                          <span className="vault-page-compact-header__preview-count">{section.count}</span>
                        </div>
                        {section.previewItems.length > 0 && (
                          <ul>
                            {section.previewItems.map((item, index) => <li key={`${section.key}-${item}-${String(index)}`} title={item}>{item}</li>)}
                          </ul>
                        )}
                      </div>
                    ))}
                  </div>
                  {compactLinkPreviewSections.every(section => section.count === 0) && (
                    <p className="vault-page-compact-header__preview-empty">{t('editor.links_graph_empty')}</p>
                  )}
                </div>
              )}
            </div>
          </>
        )}
        {!isNarrowPane && (
          <button
            type="button"
            onClick={() => { setSpellEnabled((v) => !v); }}
            title={spellEnabled ? t('editor.spellcheck_active', { lang: spellLang.toUpperCase() }) : t('editor.spellcheck_disabled')}
            aria-label={spellEnabled ? t('editor.spellcheck_active', { lang: spellLang.toUpperCase() }) : t('editor.spellcheck_disabled')}
            aria-pressed={spellEnabled}
            className={`vault-page-spell-action flex items-center gap-1 px-2 py-1 rounded-md text-[10px] font-bold uppercase tracking-wider transition-colors ${spellEnabled ? 'bg-[var(--gnosi-primary)]/10 text-blue-700 dark:text-blue-400' : 'text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]'}`}
          >
            <SpellCheck2 size={12} /> {spellLang.toUpperCase()}
          </button>
        )}
        <PageSpellLanguage context={context} />
        {!isNarrowPane && (
          <button
            type="button"
            onClick={() => emitAppEvent('gnosi:ai-correct-page')}
            title={t('editor.ai_correct_page')}
            aria-label={t('editor.ai_correct_page')}
            className="vault-page-ai-action flex items-center gap-1 px-2 py-1 rounded-md text-[10px] font-bold uppercase tracking-wider text-[var(--text-tertiary)] hover:bg-[var(--bg-secondary)] hover:text-[var(--gnosi-primary)] transition-colors"
          >
            <Sparkles size={12} /> IA
          </button>
        )}
        <PageActionsBar
          compactHeader={isNarrowPane}
          pageActions={isActivePage ? pageActions : null}
          containerWidth={contentWidth}
          compactOverflowItems={isActivePage ? [{
            key: 'icon',
            Icon: Smile,
            label: metadata.icon ? t('common.icon') : t('editor.add_icon'),
            onClick: () => { setIsIconPickerOpen(true); },
          }, {
            key: 'cover',
            Icon: LayoutPanelLeft,
            label: metadata.cover ? t('editor.change_cover') : t('editor.add_cover'),
            onClick: () => { context.setIsCoverPickerOpen(true); },
          }, {
            key: 'spellcheck',
            Icon: SpellCheck2,
            active: spellEnabled,
            label: spellEnabled
              ? t('editor.spellcheck_active', { lang: spellLang.toUpperCase() })
              : t('editor.spellcheck_disabled'),
            onClick: () => { setSpellEnabled((value) => !value); },
          }, {
            key: 'ai-correct',
            Icon: Sparkles,
            label: t('editor.ai_correct_page'),
            onClick: () => emitAppEvent('gnosi:ai-correct-page'),
          }, {
            key: 'quick-actions',
            Icon: PanelBottomOpen,
            active: isFloatingDockOpen,
            label: isFloatingDockOpen
              ? t('shell.close_quick_actions', 'Close quick actions')
              : t('shell.open_quick_actions', 'Open quick actions'),
            onClick: () => { setIsFloatingDockOpen((value) => !value); },
          }] : []}
        />
        <CollaborationPresence pageId={noteFilename} />
      </div>
    </div>
  );
}
