import { act } from 'react';
import { createInstance } from 'i18next';
import { expect, it, vi } from 'vitest';
import { mountTestComponent } from '../../../../../../tests/mount-react';
import { fetchPluginLlmWikiConfig, runPluginLlmWikiMaintenance } from '../../../../../shared/api/plugins';
import { useNoteBrainConnections } from './useNoteBrainConnections';

vi.mock('../../../../../shared/api/plugins', () => ({
  fetchPluginLlmWikiConfig: vi.fn(),
  runPluginLlmWikiMaintenance: vi.fn(),
}));

const config = { brain: { table_id: 'brain' }, validation: { valid: true } } as Awaited<ReturnType<typeof fetchPluginLlmWikiConfig>>;
const response = { lint: { counts: {}, note_count: 1 }, suggestions_pending: 0, suggestions_queued: 0 };
const t = createInstance().t;
function Probe({ noteId }: { noteId: string }) {
  const result = useNoteBrainConnections({ noteId, rawTableId: 'brain', brainTableId: 'brain',
    isEditor: true, isPluginEnabled: () => true, t });
  return <button onClick={result.suggestNoteConnections}>
    {result.noteConnectionsBusy ? 'pending' : result.noteConnectionsOpen ? 'result' : 'idle'}
  </button>;
}

function pendingResponse() {
  let finish: (value: typeof response) => void = () => { throw new Error('Uninitialized promise'); };
  const promise = new Promise<typeof response>(resolve => { finish = resolve; });
  return { promise, resolve: finish };
}

it('aborts the previous note request without clearing a newer request', async () => {
  const old = pendingResponse();
  const current = pendingResponse();
  vi.mocked(fetchPluginLlmWikiConfig).mockResolvedValue(config);
  const run = vi.mocked(runPluginLlmWikiMaintenance);
  run.mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise);
  const view = mountTestComponent(<Probe noteId="old" />);
  const click = async () => {
    await act(async () => { view.container.querySelector('button')?.click(); await Promise.resolve(); });
  };
  await click();
  expect(view.container.textContent).toBe('pending');
  const firstSignal = run.mock.calls[0]?.[1];
  view.render(<Probe noteId="current" />);
  expect(firstSignal?.aborted).toBe(true);
  expect(view.container.textContent).toBe('idle');
  await click();
  await act(async () => { old.resolve(response); await old.promise; });
  expect(view.container.textContent).toBe('pending');
  await click();
  expect(run).toHaveBeenCalledTimes(2);
  await act(async () => { current.resolve(response); await current.promise; });
  expect(run.mock.calls[1]?.[2]).toEqual(['current']);
  expect(view.container.textContent).toBe('result');
});
