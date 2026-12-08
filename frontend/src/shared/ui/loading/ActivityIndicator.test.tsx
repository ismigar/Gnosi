import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { LoadingIndicator, ProgressBar } from './ActivityIndicator';

const parse = (element: Parameters<typeof renderToStaticMarkup>[0]) => {
  const container = document.createElement('div');
  container.innerHTML = renderToStaticMarkup(element);
  return container;
};

describe('activity feedback', () => {
  it('uses a single localized status and a decorative ring with one ellipsis', () => {
    const ui = parse(<LoadingIndicator>Carregant...</LoadingIndicator>);
    expect(ui.querySelector('[role="status"]')?.textContent).toBe('Carregant…');
    expect(ui.querySelector('.gnosi-busy-spinner')?.getAttribute('aria-hidden')).toBe('true');
    expect(ui.querySelector('[role="progressbar"]')).toBeNull();
  });

  it('announces actual progress with a named and bounded bar', () => {
    const ui = parse(<ProgressBar value={123} label="Download" />);
    const bar = ui.querySelector('[role="progressbar"]');
    expect(bar?.getAttribute('aria-label')).toBe('Download');
    expect(bar?.getAttribute('aria-valuenow')).toBe('100');
    expect(bar?.querySelector<HTMLElement>('.gnosi-progress-bar__fill')?.style.width).toBe('100%');
    expect(ui.querySelector('.gnosi-busy-spinner')).toBeNull();
  });

  it('does not turn a missing measurement into fictional progress', () => {
    const ui = parse(<ProgressBar value={Number.NaN} label="Indexing" />);
    expect(ui.querySelector('[role="status"]')?.textContent).toBe('Indexing…');
    expect(ui.querySelector('[role="progressbar"]')).toBeNull();
  });
});
