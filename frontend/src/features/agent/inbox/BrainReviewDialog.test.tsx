import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeAll, expect, it, vi } from 'vitest';
import { BrainReviewDialog } from './BrainReviewDialog';

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

let root: ReturnType<typeof createRoot> | undefined;
beforeAll(() => { Reflect.set(globalThis, 'IS_REACT_ACT_ENVIRONMENT', true); });
afterEach(() => { act(() => { root?.unmount(); }); root = undefined; });

it('reports pending index work separately from lint and retries maintenance', () => {
    root = createRoot(document.createElement('div'));
    const retry = vi.fn();
    const render = (pending: number) => {
        act(() => { root?.render(<BrainReviewDialog
            busy={false} semantic={false} error="" onClose={vi.fn()} onRetry={retry}
            lint={{ note_count: 0, counts: {}, index_retry_only: true, index_pending: pending }}
        />); });
        return document.querySelector('[role="dialog"]');
    };
    let dialog = render(1);
    expect(dialog?.textContent).toContain('llm_wiki.tools.indexes_pending');
    expect(dialog?.textContent).not.toContain('llm_wiki_lint_summary');
    act(() => { [...(dialog?.querySelectorAll('button') ?? [])]
        .find(button => button.textContent === 'common.retry')?.click(); });
    expect(retry).toHaveBeenCalledOnce();
    dialog = render(0);
    expect(dialog?.textContent).toContain('llm_wiki.tools.indexes_refreshed');
    expect(dialog?.textContent).not.toContain('common.retry');
});
