import { VaultMarkdown } from '../../../../shared/editor/VaultMarkdown';

/** The outline is interactive; its Markdown is edited in the page code view. */
export function ResourceIndexBlock({ markdown }: { markdown: string }) {
    return (
        <div className="gnosi-resource-index" contentEditable={false}>
            <VaultMarkdown md={markdown} />
        </div>
    );
}
