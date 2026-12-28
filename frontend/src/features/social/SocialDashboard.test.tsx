import React, { act, type ReactNode } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import SocialDashboard from './SocialDashboard';


const socialState = vi.hoisted(() => ({
  mutateAsync: vi.fn().mockResolvedValue(undefined),
  refetch: vi.fn().mockResolvedValue(undefined),
  secondStream: 'empty',
}));


vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, fallback?: string) => fallback ?? key,
  }),
}));


vi.mock('../../shared/api/useSocialData', () => ({
  useSocialFeeds: () => [{
    data: [],
    isLoading: false,
    refetch: socialState.refetch,
  }, {
    data: socialState.secondStream === 'populated' ? [{ id: 'one', content: 'A new post' }] : [],
    isLoading: socialState.secondStream === 'loading',
    isError: socialState.secondStream === 'error',
    refetch: socialState.refetch,
  }],
  useSocialStreams: () => ({
    data: [{
      icon: '🐘',
      id: 'mastodon-home',
      network: 'mastodon',
      title: 'Mastodon Home',
    }, {
      id: 'bluesky-home',
      network: 'bluesky',
      title: 'Bluesky Home',
    }],
    isLoading: false,
  }),
  useUpdateSocialStreams: () => ({ mutateAsync: socialState.mutateAsync }),
}));


vi.mock('../../shared/ui/layout/AppHeader', () => ({
  AppHeader: ({ children, title }: {
    readonly children?: ReactNode;
    readonly title: ReactNode;
  }) => <header>{title}{children}</header>,
}));


vi.mock('./publishing/PublishSocialModal', () => ({
  PublishSocialModal: () => null,
}));


vi.mock('./components/AddStreamModal', () => ({ default: () => null }));
vi.mock('./components/PostCard', () => ({
  default: ({ post }: { readonly post: { content: string } }) => <article>{post.content}</article>,
}));
vi.mock('./components/Composer', () => ({ default: () => <div>Composer</div> }));
vi.mock('./ContentCalendar', () => ({ default: () => <div>Calendar content</div> }));
vi.mock('./PostHistory', () => ({ default: () => <div>History content</div> }));


const reactTestGlobal = globalThis as typeof globalThis & {
  IS_REACT_ACT_ENVIRONMENT: boolean;
};
reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;


let container: HTMLDivElement;
let root: Root;


beforeEach(() => {
  socialState.secondStream = 'empty';
  socialState.refetch.mockClear();
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});


afterEach(() => {
  act(() => {
    root.unmount();
  });
  container.remove();
});


function buttonWithText(text: string): HTMLButtonElement {
  const button = [...container.querySelectorAll('button')]
    .find((candidate) => candidate.textContent.includes(text));
  if (!button) throw new Error(`Button not found: ${text}`);
  return button;
}


describe('SocialDashboard', () => {
  it('announces an empty dashboard once, keeping both streams and refresh actions', () => {
    act(() => { root.render(<SocialDashboard />); });
    expect(container.querySelector('[role="status"]')?.textContent).toBe('No recent posts');
    expect(container.textContent.match(/No recent posts/g)).toHaveLength(1);
    const refresh = container.querySelectorAll<HTMLButtonElement>('[aria-label="Refresh"]');
    expect(refresh).toHaveLength(2);
    act(() => { refresh[1]?.click(); });
    expect(socialState.refetch).toHaveBeenCalledOnce();
  });

  it('keeps per-stream notices when another stream is loading, unavailable or populated', () => {
    socialState.secondStream = 'loading';
    act(() => { root.render(<SocialDashboard />); });
    expect(container.querySelector('[role="status"]')?.textContent).toContain('Loading streams');
    socialState.secondStream = 'error';
    act(() => { root.render(<SocialDashboard />); });
    expect(container.textContent).toContain('This stream could not be loaded.');
    socialState.secondStream = 'populated';
    act(() => { root.render(<SocialDashboard />); });
    expect(container.querySelector('[role="status"]')).toBeNull();
    expect(container.textContent.match(/No recent posts/g)).toHaveLength(1);
    expect(container.querySelector('article')?.textContent).toBe('A new post');
  });

  it('renders stream data and switches between calendar and history tabs', () => {
    act(() => {
      root.render(<SocialDashboard />);
    });
    expect(container.textContent).toContain('Mastodon Home');

    act(() => {
      buttonWithText('Calendari').click();
    });
    expect(container.textContent).toContain('Calendar content');

    act(() => {
      buttonWithText('Historial').click();
    });
    expect(container.textContent).toContain('History content');
  });
});
