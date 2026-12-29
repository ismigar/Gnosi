import { BookOpenCheck, Store, LibraryBig, Search } from 'lucide-react';
import { lazy, Suspense, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import { AppHeader } from '../../shared/ui/layout/AppHeader';
import { PrincipalAgentReference } from '../../shared/ui/settings/PrincipalAgentReference';
import { useKeyboardScroll } from '../../shared/hooks/useKeyboardScroll';
import { usePlugins } from '../../shared/plugins/usePlugins';
import { ReviewWorkspace } from './workspace/ReviewWorkspace';
import { SearchWorkspace } from './workspace/SearchWorkspace';
import { useLiteratureSearch } from './workspace/useLiteratureSearch';
import './LiteraturePage.css';

const Bookshop = lazy(() => import('./bookshop/Bookshop'));

function translationLanguage(value: unknown): string {
  if (!value || typeof value !== 'object' || !('language' in value)) return 'en';
  return typeof value.language === 'string' ? value.language : 'en';
}

export default function LiteraturePage() {
  const { i18n, t } = useTranslation();
  const { isEnabled } = usePlugins();
  const controller = useLiteratureSearch({ t });
  const { openSearch } = controller.actions;
  const linkedSearch = useRef(new URLSearchParams(window.location.search).get('search'));
  useEffect(() => {
    const id = linkedSearch.current;
    if (!id || !/^[a-f0-9]{32}$/u.test(id)) return;
    linkedSearch.current = null;
    void openSearch(id);
  }, [openSearch]);

  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const { setters, state } = controller;
  useKeyboardScroll(scrollContainerRef, {
    modalOpen: Boolean(state.preview || state.aiProposal),
  });

  if (!isEnabled('resources')) {
    return (
      <main className="literature-page">
        <div className="literature-empty">
          <LibraryBig size={36} />
          <h1>{t('literature.disabled.title')}</h1>
          <p>{t('literature.disabled.help')}</p>
        </div>
      </main>
    );
  }

  return (
    <main className="literature-page">
      <AppHeader icon={LibraryBig} title={t('literature.title')}>
        <nav aria-label={t('literature.tabs_label')} className="literature-page__tabs">
          <button
            className={state.tab === 'search' ? 'is-active' : ''}
            onClick={() => { setters.setTab('search'); }}
            type="button"
          >
            <Search size={15} /> {t('literature.tabs.search')}
          </button>
          <button
            className={state.tab === 'reviews' ? 'is-active' : ''}
            onClick={() => { setters.setTab('reviews'); }}
            type="button"
          >
            <BookOpenCheck size={15} /> {t('literature.tabs.reviews')}
          </button>
          <button className={state.tab === 'bookshop' ? 'is-active' : ''} type="button"
            onClick={() => { setters.setTab('bookshop'); }}>
            <Store size={15} /> {t('bookshop.title')}
          </button>
        </nav>
        <PrincipalAgentReference operation="literature" compact />
      </AppHeader>
      <div className="literature-page__scroll" ref={scrollContainerRef}>
        <div className="literature-page__content has-[[data-selection-actions]]:!pb-40 md:has-[[data-selection-actions]]:!pb-28">
          {state.tab === 'bookshop' ? (
            <Suspense fallback={<p>{t('common.loading')}</p>}><Bookshop /></Suspense>
          ) : state.tab === 'reviews' ? (
            <ReviewWorkspace
              onClearSearchSelection={controller.actions.clearSelection}
              currentSearch={state.searchResult}
              selectedWorks={state.selectedWorks}
              t={t}
            />
          ) : (
            <SearchWorkspace
              controller={controller}
              language={translationLanguage(i18n)}
              t={t}
            />
          )}
        </div>
      </div>
    </main>
  );
}
