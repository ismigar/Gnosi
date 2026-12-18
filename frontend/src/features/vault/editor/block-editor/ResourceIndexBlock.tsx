import { VaultMarkdown } from '../../../../shared/editor/VaultMarkdown';

/** The outline is interactive; its Markdown is edited in the page code view. */
export function ResourceIndexBlock({ markdown, nativeOutline = false }: { markdown: string; nativeOutline?: boolean }) {
    if (nativeOutline) return <span data-resource-index-boundary="" aria-hidden="true" />;
    return (
        <div className="gnosi-resource-index" contentEditable={false}>
            <VaultMarkdown md={markdown} />
        </div>
    );
}
