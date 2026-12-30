import { Children, createContext, forwardRef, isValidElement, useCallback, useContext, useId, useMemo, useRef, useState, type ComponentPropsWithoutRef, type ReactNode } from 'react';
import ReactMarkdown, { defaultUrlTransform, type Components, type ExtraProps } from 'react-markdown';
import rehypeKatex from 'rehype-katex';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import { ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { AppAudio } from '../speech/AppAudio';
import 'katex/dist/katex.min.css';
import './styles/markdown-containers.css';

import { useModalKeyboard } from '../hooks/useModalKeyboard';
import { openCitation } from '../resources/fileResource';
import { WikilinkInline } from './WikilinkInline';
import { stripManagedBlockMarkers } from './managedMarkdownUtils';
import { projectResourceIndexFolds } from './resourceIndexFolds';
import { remarkHideComments } from './remarkHideComments';
import { remarkVaultLinks } from './remarkVaultLinks';
import { VaultEditorContext } from './VaultEditorContext';
import { EmbeddedVaultSearch } from '../page-search/EmbeddedVaultSearch';
import { VaultTransclusion } from './vault-markdown/VaultTransclusion';
import { embeddedMediaKind, parseTransclusionReference, TRANSCLUSION_HREF_SENTINEL, transclusionKey } from './vault-markdown/transclusionModel';
import {
    parseVaultMarkdownBlocks,
    type VaultMarkdownBlock,
} from './vaultMarkdownBlocks';
import {
    CITE_HREF_SENTINEL,
    STYLE_HREF_SENTINEL,
    WIKILINK_HREF_SENTINEL,
    convertInlineHtmlToMd,
    decodeStyleHighlightToken,
    decodeStylePayload,
    normalizeAssetUrl,
    wikilinkUrlTransform,
} from './vaultMarkdownUtils';
import { CitationEvidencePanel } from './vault-markdown/CitationEvidencePanel';
import { RetryableImage } from './vault-markdown/RetryableImage';
import {
    citationEvidence,
    latexFencesToMath,
    reactNodeText,
    type CitationEvidence,
} from './vault-markdown/vaultMarkdownModel';


interface VaultMarkdownProps {
    readonly allowVaultQueries?: boolean;
    readonly idToTitle?: Readonly<Record<string, string>>;
    readonly imageTitle?: string;
    readonly md: string;
    readonly renderFence?: (language: string, content: string) => ReactNode;
    readonly onActivate?: () => void;
    readonly onOpenInCurrentTab?: (pageId: string) => void;
    readonly onOpenInNewTab?: (pageId: string) => void;
    readonly onOpenParallel?: (pageId: string) => void;
    readonly vaultId?: string | null;
    readonly sourcePageId?: string | null;
    readonly transclusionPath?: readonly string[];
}


const MARKDOWN_PLUGINS = [remarkGfm, remarkMath, remarkHideComments, remarkVaultLinks];
const REHYPE_PLUGINS = [rehypeKatex];
// ReactMarkdown mounts each renderer as a React component. Keep those
// component identities stable across gallery refreshes; a fresh callback or
// title index must not unmount the link and its open preview.
type DynamicMarkdownTag = 'a' | 'img' | 'code' | 'pre';
type MarkdownTagProps<Tag extends DynamicMarkdownTag> = ComponentPropsWithoutRef<Tag> & ExtraProps;
type MarkdownRenderers = { [Tag in DynamicMarkdownTag]: (props: MarkdownTagProps<Tag>) => ReactNode };
const MarkdownRenderersContext = createContext<MarkdownRenderers | null>(null);

function stableMarkdownRenderer<Tag extends DynamicMarkdownTag>(tag: Tag) {
    return function StableMarkdownRenderer(props: MarkdownTagProps<Tag>): ReactNode {
        const renderers = useContext(MarkdownRenderersContext);
        return renderers?.[tag](props) ?? null;
    };
}

const ORDERED_LIST_CLASS = 'my-2 list-decimal pl-10 tabular-nums';

function MarkdownUl({ node: _node, ...props }: ComponentPropsWithoutRef<'ul'> & ExtraProps) {
    return <ul className="my-2 list-disc pl-5" {...props} />;
}

function MarkdownOl({ node: _node, ...props }: ComponentPropsWithoutRef<'ol'> & ExtraProps) {
    return <ol className={ORDERED_LIST_CLASS} {...props} />;
}

function isNestedMarkdownList(child: ReactNode): boolean {
    if (!isValidElement(child)) return false;
    return child.type === MarkdownUl || child.type === MarkdownOl || child.type === 'ul' || child.type === 'ol';
}

function CollapsibleMarkdownListItem({
    children,
    className,
    node: _node,
    ...rest
}: ComponentPropsWithoutRef<'li'> & ExtraProps) {
    const items = Children.toArray(children);
    const firstListIndex = items.findIndex(isNestedMarkdownList);
    if (firstListIndex < 0) {
        return <li className={className} {...rest}>{children}</li>;
    }
    const summaryChildren = items.slice(0, firstListIndex);
    const nestedChildren = items.slice(firstListIndex);
    const itemClass = className
        ? `${className} vault-markdown-list-item--collapsible`
        : 'vault-markdown-list-item--collapsible';
    return (
        <li className={itemClass} {...rest}>
            <details className="vault-markdown-list-toggle">
                <summary className="vault-markdown-list-toggle__summary">
                    <span className="vault-markdown-list-toggle__label">{summaryChildren}</span>
                </summary>
                <div className="vault-markdown-list-toggle__children">
                    {nestedChildren}
                </div>
            </details>
        </li>
    );
}

const MARKDOWN_COMPONENTS: Components = {
    a: stableMarkdownRenderer('a'),
    img: stableMarkdownRenderer('img'),
    code: stableMarkdownRenderer('code'),
    pre: stableMarkdownRenderer('pre'),
    h1: (props) => <h1 className="my-2 text-2xl font-bold text-[var(--text-primary)]" {...props} />,
    h2: (props) => <h2 className="my-2 text-xl font-bold text-[var(--text-primary)]" {...props} />,
    h3: (props) => <h3 className="my-2 text-lg font-semibold text-[var(--text-primary)]" {...props} />,
    ul: MarkdownUl,
    ol: MarkdownOl,
    li: CollapsibleMarkdownListItem,
    blockquote: (props) => <blockquote className="my-2 pl-3 italic text-[var(--text-tertiary)]" {...props} />,
};
const INLINE_MARKDOWN_COMPONENTS: Components = {
    ...MARKDOWN_COMPONENTS,
    p: ({ children }) => <>{children}</>,
};

const HEADING_CLASSES: Readonly<Partial<Record<number, string>>> = {
    1: 'text-2xl font-bold',
    2: 'text-xl font-bold',
    3: 'text-lg font-semibold',
};


type MarkdownRenderer = (
    content: string,
    key: string,
    inline?: boolean,
) => ReactNode;


function ResourceIndexBranch({ label, children }: { label: ReactNode; children: ReactNode }) {
    const { t } = useTranslation();
    const [expanded, setExpanded] = useState(false);
    const childId = useId();
    const toggleLabel = t(expanded ? 'editor.index_hide_subnotes' : 'editor.index_show_subnotes');
    return (
        <div className="gnosi-index-branch">
            <div className="gnosi-index-branch__row">
                <div className="gnosi-index-branch__label">{label}</div>
                <button
                    className="gnosi-index-branch__button"
                    type="button"
                    aria-expanded={expanded}
                    aria-controls={childId}
                    aria-label={toggleLabel}
                    title={toggleLabel}
                    onMouseDown={event => { event.stopPropagation(); }}
                    onClick={event => { event.stopPropagation(); setExpanded(open => !open); }}
                >
                    <ChevronRight size={16} aria-hidden="true" />
                </button>
            </div>
            <div id={childId} className="gnosi-index-branch__children" hidden={!expanded}>
                {children}
            </div>
        </div>
    );
}

function renderVaultBlocks(
    blocks: readonly VaultMarkdownBlock[],
    path: string,
    renderMarkdown: MarkdownRenderer,
    toggleFallback: string,
): ReactNode {
    return blocks.map((block, index) => {
        const key = `${path}-${String(index)}`;
        if (block.type === 'markdown') return renderMarkdown(block.content, key);
        const children = renderVaultBlocks(block.children, `${key}-children`, renderMarkdown, toggleFallback);
        if (block.type === 'callout') return <aside key={key} className="vault-preview-callout" data-tone={block.tone}>{children}</aside>;
        if (block.type === 'column-list') return <div key={key} className="vault-preview-columns">{children}</div>;
        if (block.type === 'column') return <div key={key} className="vault-preview-column" style={{ flexGrow: block.width }}>{children}</div>;
        if (block.initiallyClosed) {
            const numbered = /^(\d+)\\?\. (.+)$/u.exec(block.label);
            const branch = (
                <ResourceIndexBranch key={key}
                    label={renderMarkdown(numbered?.[2] || block.label || toggleFallback, `${key}-label`, true)}>
                    {children}
                </ResourceIndexBranch>
            );
            return numbered ? (
                <ol className={ORDERED_LIST_CLASS} start={Number(numbered[1])} key={key}>
                    <li>{branch}</li>
                </ol>
            ) : branch;
        }
        const headingClass = HEADING_CLASSES[block.level] ?? 'text-base font-semibold';
        return (
            <details className="vault-markdown-toggle" key={key} open>
                <summary>
                    <span
                        aria-level={block.type === 'toggle-heading' ? block.level : undefined}
                        className={`${headingClass} text-[var(--text-primary)]`}
                        role={block.type === 'toggle-heading' ? 'heading' : undefined}
                    >
                        {renderMarkdown(block.label || toggleFallback, `${key}-label`, true)}
                    </span>
                </summary>
                <div className="vault-markdown-toggle__content">
                    {children}
                </div>
            </details>
        );
    });
}


export function VaultMarkdown({
    allowVaultQueries,
    md,
    renderFence,
    idToTitle,
    imageTitle = '',
    onActivate,
    onOpenInCurrentTab,
    onOpenInNewTab,
    onOpenParallel,
    vaultId,
    sourcePageId,
    transclusionPath,
}: VaultMarkdownProps) {
    const { t } = useTranslation();
    const editorContext = useContext(VaultEditorContext);
    const canQueryVault = allowVaultQueries ?? Boolean(editorContext.pageId);
    const openPage = onOpenInCurrentTab ?? editorContext.onOpenInCurrentTab ?? editorContext.onOpenPage ?? undefined;
    const [evidence, setEvidence] = useState<CitationEvidence | null>(null);
    const [evidenceLoading, setEvidenceLoading] = useState(false);
    const evidenceRef = useRef<HTMLElement>(null);
    const citationRequestRef = useRef(0);

    const closeEvidence = useCallback((): void => {
        citationRequestRef.current += 1;
        setEvidence(null);
        setEvidenceLoading(false);
    }, []);
    useModalKeyboard({
        isOpen: evidence !== null || evidenceLoading,
        onClose: closeEvidence,
        containerRef: evidenceRef,
    });

    const handleCitation = useCallback(async (query: URLSearchParams): Promise<void> => {
        const resourceId = query.get('res');
        if (!resourceId) return;
        const requestId = citationRequestRef.current + 1;
        citationRequestRef.current = requestId;
        setEvidence(null);
        setEvidenceLoading(true);
        try {
            const result = await openCitation(resourceId, query.get('page'), {
                citation: Object.fromEntries(query.entries()),
                t,
            });
            if (citationRequestRef.current === requestId) {
                setEvidence(citationEvidence(result));
            }
        } finally {
            if (citationRequestRef.current === requestId) setEvidenceLoading(false);
        }
    }, [t]);

    const markdownRenderers = useMemo<MarkdownRenderers>(() => ({
        img: ({ src = '', alt = '' }) => {
            if (src.startsWith(TRANSCLUSION_HREF_SENTINEL)) {
                let target = src.slice(TRANSCLUSION_HREF_SENTINEL.length);
                try { target = decodeURIComponent(target); } catch { /* Keep malformed references readable. */ }
                const reference = parseTransclusionReference(target, alt);
                const media = embeddedMediaKind(reference.target);
                if (media) {
                    const mediaUrl = defaultUrlTransform(normalizeAssetUrl(target, vaultId));
                    if (!mediaUrl) return null;
                    if (media === 'image') return <RetryableImage onClick={onActivate} src={mediaUrl} title={alt || reference.target} />;
                    if (media === 'audio') return <AppAudio controls preload="metadata" src={mediaUrl} aria-label={alt || reference.target} />;
                    if (media === 'video') return <video className="max-w-full rounded-md" controls preload="metadata" src={mediaUrl} aria-label={alt || reference.target} />;
                    return <a className="text-[var(--gnosi-primary)] hover:underline" href={mediaUrl} target="_blank" rel="noopener noreferrer">{alt || reference.target}</a>;
                }
                return canQueryVault ? <VaultMarkdownTransclusion
                    {...reference}
                    idToTitle={idToTitle}
                    onOpenInCurrentTab={onOpenInCurrentTab}
                    onOpenInNewTab={onOpenInNewTab}
                    onOpenParallel={onOpenParallel}
                    sourcePageId={sourcePageId}
                    transclusionPath={transclusionPath}
                    vaultId={vaultId}
                /> : <span className="text-[var(--text-tertiary)]">{alt || target}</span>;
            }
            const normalized = normalizeAssetUrl(src, vaultId);
            return normalized
                ? <RetryableImage onClick={onActivate} src={normalized} title={alt || imageTitle} />
                : null;
        },
        a: ({ href = '', children, ...rest }) => {
            if (href.startsWith(STYLE_HREF_SENTINEL)) {
                return (
                    <span
                        data-gnosi-highlight={decodeStyleHighlightToken(href)}
                        style={decodeStylePayload(href)}
                    >
                        {children}
                    </span>
                );
            }
            if (href.startsWith(WIKILINK_HREF_SENTINEL)) {
                const encodedTarget = href.slice(WIKILINK_HREF_SENTINEL.length);
                let target = encodedTarget;
                try {
                    target = decodeURIComponent(encodedTarget);
                } catch {
                    // Keep the raw target when a legacy URL contains malformed escapes.
                }
                return (
                    <WikilinkInline
                        idToTitle={idToTitle}
                        onOpenInCurrentTab={onOpenInCurrentTab}
                        onOpenInNewTab={onOpenInNewTab}
                        onOpenParallel={onOpenParallel}
                        target={target}
                        title={reactNodeText(children, target)}
                    />
                );
            }
            if (href.startsWith(CITE_HREF_SENTINEL)) {
                const query = new URLSearchParams(
                    href.slice(CITE_HREF_SENTINEL.length).replace(/^\?/, ''),
                );
                return (
                    <a
                        className="cursor-pointer text-[var(--gnosi-primary)] hover:underline"
                        href="#cite"
                        onClick={(event) => {
                            event.preventDefault();
                            if (query.has('res')) void handleCitation(query);
                        }}
                    >{children}</a>
                );
            }
            const mediaLabel = reactNodeText(children, '');
            if (/^(?:audio|video|file): /u.test(mediaLabel)) {
                const mediaUrl = defaultUrlTransform(normalizeAssetUrl(href, vaultId));
                if (!mediaUrl) return null;
                if (mediaLabel.startsWith('audio: ')) return <AppAudio controls preload="metadata" src={mediaUrl} aria-label={mediaLabel} />;
                if (mediaLabel.startsWith('video: ')) return <video className="max-w-full rounded-md" controls preload="metadata" src={mediaUrl} aria-label={mediaLabel} />;
                return <a className="text-[var(--gnosi-primary)] hover:underline" href={mediaUrl}>{children}</a>;
            }
            return <a className="gnosi-content-link text-[var(--gnosi-primary)] hover:underline" href={href} {...rest}>{children}</a>;
        },
        code: ({ className, children, node: _node, ...props }) => {
            if (canQueryVault && /(?:^|\s)language-(?:query|search)(?:\s|$)/u.test(className ?? '')) {
                return <EmbeddedVaultSearch query={reactNodeText(children, '').trim()} onOpenPage={openPage} vaultId={vaultId} />;
            }
            const isBlock = /language-/.test(className ?? '')
                || reactNodeText(children, '').includes('\n');
            return isBlock ? (
                <code className="block overflow-x-auto rounded bg-[var(--bg-tertiary)] p-2 text-[12px]" {...props}>{children}</code>
            ) : (
                <code className="rounded bg-[var(--bg-tertiary)] px-1 py-0.5 text-[12px]" {...props}>{children}</code>
            );
        },
        pre: ({ children, node, ...props }) => {
            const code = node?.children.find(child => child.type === 'element' && child.tagName === 'code');
            if (renderFence && code?.type === 'element' && Array.isArray(code.properties.className)) {
                const language = code.properties.className.find(value => typeof value === 'string' && value.startsWith('language-'));
                const body = code.children[0];
                if (typeof language === 'string' && body?.type === 'text') {
                    const rendered = renderFence(language.slice('language-'.length), body.value.trim());
                    if (rendered != null) return <>{rendered}</>;
                }
            }
            const isQuery = canQueryVault && node?.children.some(child => child.type === 'element'
                && child.tagName === 'code' && Array.isArray(child.properties.className)
                && child.properties.className.some(value => value === 'language-query' || value === 'language-search'));
            return isQuery ? <div className="my-2">{children}</div> : <pre {...props}>{children}</pre>;
        },
    }), [renderFence, handleCitation, idToTitle, imageTitle, onActivate, onOpenInCurrentTab,
        onOpenInNewTab, onOpenParallel, vaultId, canQueryVault, openPage, sourcePageId, transclusionPath]);

    const renderMarkdown = useCallback((content: string, key: string, inline = false): ReactNode => (
        <ReactMarkdown
            components={inline ? INLINE_MARKDOWN_COMPONENTS : MARKDOWN_COMPONENTS}
            key={key}
            rehypePlugins={REHYPE_PLUGINS}
            remarkPlugins={MARKDOWN_PLUGINS}
            urlTransform={url => url.startsWith(TRANSCLUSION_HREF_SENTINEL) ? url : wikilinkUrlTransform(url)}
        >
            {convertInlineHtmlToMd(latexFencesToMath(content)) ?? ''}
        </ReactMarkdown>
    ), []);

    return (
        <>
            <MarkdownRenderersContext.Provider value={markdownRenderers}>
                {renderVaultBlocks(
                    parseVaultMarkdownBlocks(stripManagedBlockMarkers(projectResourceIndexFolds(md))),
                    'root',
                    renderMarkdown,
                    t('editor.block_type_toggle', 'Toggle'),
                )}
            </MarkdownRenderersContext.Provider>
            {evidence !== null || evidenceLoading ? (
                <CitationEvidencePanel
                    evidence={evidence}
                    loading={evidenceLoading}
                    onClose={closeEvidence}
                    panelRef={evidenceRef}
                />
            ) : null}
        </>
    );
}


interface VaultMarkdownTransclusionProps extends Omit<VaultMarkdownProps, 'md' | 'allowVaultQueries'> {
    readonly target: string;
    readonly alias?: string;
    readonly section?: string;
}

/** The editor and Markdown previews share exactly the same rich embed view. */
export const VaultMarkdownTransclusion = forwardRef<HTMLDivElement, VaultMarkdownTransclusionProps>(({
    target, alias, section, idToTitle, sourcePageId, transclusionPath, vaultId,
    onOpenInCurrentTab, onOpenInNewTab, onOpenParallel,
}, ref) => {
    const context = useContext(VaultEditorContext);
    const currentPageId = sourcePageId ?? context.pageId;
    const index = idToTitle ?? context.idToTitle;
    const ancestry = useMemo(() => transclusionPath ?? (currentPageId ? [transclusionKey(currentPageId)] : []), [currentPageId, transclusionPath]);
    const openCurrent = onOpenInCurrentTab ?? context.onOpenInCurrentTab ?? context.onOpenPage ?? undefined;
    const openNew = onOpenInNewTab ?? context.onOpenInNewTab ?? undefined;
    const openParallel = onOpenParallel ?? context.onOpenParallel ?? undefined;
    return <VaultTransclusion
        containerRef={ref}
        target={target}
        alias={alias}
        section={section}
        idToTitle={index}
        sourcePageId={currentPageId}
        ancestry={ancestry}
        vaultId={vaultId}
        onOpenInCurrentTab={openCurrent}
        onOpenInNewTab={openNew}
        onOpenParallel={openParallel}
        renderContent={({ markdown, pageId, ancestry: path }) => <VaultMarkdown
            allowVaultQueries
            md={markdown}
            idToTitle={index}
            sourcePageId={pageId}
            transclusionPath={path}
            vaultId={vaultId}
            onOpenInCurrentTab={openCurrent}
            onOpenInNewTab={openNew}
            onOpenParallel={openParallel}
        />}
    />;
});
VaultMarkdownTransclusion.displayName = 'VaultMarkdownTransclusion';

export { RetryableImage } from './vault-markdown/RetryableImage';
export default VaultMarkdown;
