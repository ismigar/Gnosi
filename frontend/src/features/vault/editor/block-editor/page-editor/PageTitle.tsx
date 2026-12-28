import type { PageEditorController } from './usePageEditorController';

export function PageTitle({ context }: { context: PageEditorController }) {
  const { titleInputRef, metadata, handleTitleChange, openPropertiesNav, propertiesHeaderRef, linksHeaderRef, focusBody, t } = context;
  return (<div className="group/title mb-1">
    <textarea
      ref={titleInputRef}
      rows={1}
      value={metadata.title || ""}
      onChange={handleTitleChange}
      onKeyDown={(e) => {
        if (e.key === 'Enter') { e.preventDefault(); return; }
        if (e.metaKey || e.ctrlKey || e.shiftKey) return;
        // ⌥↑: zone shortcut — jump to the properties panel.
        if (e.altKey && e.key === 'ArrowUp') { e.preventDefault(); openPropertiesNav(); return; }
        // ⌥↓: move down a zone.
        if (e.altKey && e.key === 'ArrowDown') {
          e.preventDefault();
          if (propertiesHeaderRef.current) propertiesHeaderRef.current.focus();
          else if (linksHeaderRef.current) linksHeaderRef.current.focus();
          else focusBody();
          return;
        }
        if (e.altKey) return;
        // ↓ on the last line of the title → moves down to properties or to the body.
        if (e.key === 'ArrowDown') {
          const el = e.currentTarget;
          const collapsed = el.selectionStart === el.selectionEnd;
          const after = (el.value || '').slice(el.selectionEnd);
          if (collapsed && !after.includes('\n')) {
            e.preventDefault();
            if (propertiesHeaderRef.current) propertiesHeaderRef.current.focus();
            else if (linksHeaderRef.current) linksHeaderRef.current.focus();
            else focusBody();
          }
        }
      }}
      placeholder={t('editor.untitled')}
      className="vault-page-title w-full min-w-0 border-none outline-none placeholder:[var(--text-tertiary)]/20 text-[var(--text-primary)] bg-transparent resize-none overflow-hidden break-words"
    />
  </div>);
}
