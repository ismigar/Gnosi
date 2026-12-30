import { focusMailList, subscribeReaderKeys } from '../readerKeyboard';
import { observeMailRemovals, type ArchiveDecision, type MailRemoval } from '../mailChanges';
import { currentRequestContext } from '../../../shared/api/request-context';
import type { MailNotificationLink } from '../../../shared/notifications/notificationLink';
import { useVisitState } from '../../../shared/routing/visits';
import { createElement, useCallback, useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { readStorage, writeStorage } from '../../../shared/platform/browser-storage';
import { logError } from '../../../shared/notifications/notifyError';
import { toast } from '../../../shared/notifications/toast';
import { useMediaQuery } from '../../../shared/hooks/useMediaQuery';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { emitAppEvent } from '../../../shared/platform/app-events';
import { accountKey, hiddenAccountsKey, mailIntegrations } from './mailboxQueries';
import {
  moveMailMessage,
  type MailCounts,
  type MailView,
} from '../../../shared/api/mail';
import { queryClient } from '../../../shared/api/query-client';
import { subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { MailUndoToast } from './MailUndoToast';
import {
  isSameMailMessage,
  mailMessageIdentity,
  type MailIdentityMessage,
} from '../mailIdentity';
import {
  adjacentMail,
  buildMailAccountCatalog,
  draftComposeData,
  isVaultDraft,
  type MailAccount,
  type MailComposeData,
  type MailPageMessage,
  type MailUndoAction,
  type MailUndoExtra,
} from './mailPageModel';
import { useMailCounts, type MailCountAccountStatus } from './useMailCounts';


interface MailboxSidebarState {
  readonly compact: boolean;
  readonly open: boolean;
}


type BooleanAction = boolean | ((current: boolean) => boolean);


export interface MailPageController {
  readonly accounts: readonly MailAccount[];
  readonly accountsLoading: boolean;
  readonly visibleAccounts: readonly MailAccount[];
  readonly hiddenAccounts: readonly string[];
  readonly toggleAccountVisibility: (account: MailAccount) => void;
  readonly activeCategory: string | null;
  readonly activeFolder: string | null;
  readonly activeTagId: string | null;
  readonly activeView: MailView | null;
  readonly composeData: MailComposeData | null;
  readonly closeComposer: () => void;
  readonly counts: MailCounts;
  readonly countStatuses: readonly MailCountAccountStatus[];
  readonly handleActionDone: (
    mailId?: string,
    actionType?: string,
    email?: string,
    extra?: MailUndoExtra,
    mail?: MailPageMessage,
  ) => void;
  readonly handleCompose: () => void;
  readonly handleMailMoved: (mail: MailIdentityMessage) => void;
  readonly handleMailRead: (mail: MailIdentityMessage) => void;
  readonly handleMailSelected: (mail: MailPageMessage | null) => void;
  readonly handleOpenComposer: (data?: MailComposeData | null) => void;
  readonly handleRecordAction: (
    type: string,
    mailId: string,
    email: string,
    extra?: MailUndoExtra,
    mail?: MailPageMessage,
  ) => void;
  readonly handleSelectCategory: (category: string) => void;
  readonly handleSelectFolder: (folder: string) => void;
  readonly handleSelectTag: (tagId: string | null) => void;
  readonly handleSelectView: (view: MailView | null) => void;
  readonly identities: readonly MailAccount[];
  readonly isCompact: boolean;
  readonly isComposing: boolean;
  readonly listRefreshToken: number;
  readonly messages: readonly MailPageMessage[];
  readonly readMail: MailIdentityMessage | null;
  readonly refreshCounts: () => void;
  readonly removedMail: MailIdentityMessage | null;
  readonly searchQuery: string;
  readonly selectedAccount: MailAccount | null;
  readonly selectedMail: MailPageMessage | null;
  readonly setIsComposing: (isComposing: boolean) => void;
  readonly setListRefreshToken: (update: (current: number) => number) => void;
  readonly setMessages: (messages: readonly MailPageMessage[]) => void;
  readonly setSearchQuery: (query: string) => void;
  readonly setSelectedAccount: (account: MailAccount | null) => void;
  readonly setSelectedMail: (mail: MailPageMessage | null) => void;
  readonly setShowMailboxSidebar: (action: BooleanAction) => void;
  readonly showMailboxSidebar: boolean;
}


export function useMailPageController(notification?: MailNotificationLink): MailPageController {
  const { t } = useTranslation();
  const isCompact = useMediaQuery('(max-width: 768px)');
  const linked = useMemo<MailPageMessage | null>(() => notification ? {
    id: 'imap_' + notification.uid, imap_uid: notification.uid, imap_folder: 'INBOX',
    source: 'imap', account: notification.account, internet_message_id: notification.internetId,
    notificationGeneration: notification.generation, fromNotification: true,
  } : null, [notification]);
  const linkedKey = linked ? mailMessageIdentity(linked) : null;
  const [messageKey, setMessageKey] = useVisitState<string | null>('mail.selection', linkedKey);
  const [openedMail, setOpenedMail] = useState<MailPageMessage | null>(null);
  const pendingSelection = useRef<{ removal: MailRemoval; mail: MailPageMessage } | null>(null);
  const setSelectedMail = useCallback((mail: MailPageMessage | null) => {
    pendingSelection.current = null;
    setMessageKey(mail ? mailMessageIdentity(mail) : null);
    setOpenedMail(mail);
  }, [setMessageKey]);
  const [accountId, setAccountId] = useVisitState<string | null | undefined>('mail.account', notification?.account.toLowerCase());
  const [fallbackAccount, setFallbackAccount] = useState<MailAccount | null>(null);
  const scope = useRequestContext();
  const [accounts, setAccounts] = useState<MailAccount[]>([]);
  const selectedAccount = accountId === undefined ? fallbackAccount
    : accounts.find(account => accountKey(account) === accountId) ?? null;
  const [accountsLoading, setAccountsLoading] = useState(true);
  const [activeFolder, setActiveFolder] = useVisitState<string | null>('mail.activeFolder', 'INBOX');
  const [activeCategory, setActiveCategory] = useVisitState<string | null>('mail.activeCategory', null);
  const [activeView, setActiveView] = useVisitState<MailView | null>('mail.activeView', null);
  const [activeTagId, setActiveTagId] = useVisitState<string | null>('mail.activeTagId', null);
  const [isComposing, setIsComposing] = useState(false);
  const [composeData, setComposeData] = useState<MailComposeData | null>(null);
  const [searchQuery, setSearchQuery] = useVisitState('mail.searchQuery', '');
  const [messages, setMessagesState] = useState<readonly MailPageMessage[]>([]);
  const setSelectedAccount = useCallback((account: MailAccount | null) => {
    const next = account ? accountKey(account) : null;
    if (next !== (selectedAccount ? accountKey(selectedAccount) : null)) {
      setSelectedMail(null);
      setMessagesState([]);
    }
    setAccountId(next);
  }, [selectedAccount, setAccountId, setSelectedMail]);
  const fromLink = linked && messageKey === linkedKey && activeFolder === 'INBOX'
    && selectedAccount && selectedAccount.enabled !== false && accountKey(selectedAccount) === linked.account?.toLowerCase()
    ? linked : null;
  const selectedMail = openedMail ?? fromLink ?? (messageKey ? messages.find(mail => mailMessageIdentity(mail) === messageKey) ?? null : null);
  // Action callbacks run after a server response. Keep their source view but
  // check the current selection and neighbours before changing the reader.
  const viewKey = JSON.stringify([scope, accountId, activeFolder, activeCategory, activeTagId, activeView?.id, searchQuery]);
  const liveView = useRef({ viewKey, messages, selectedMail });
  useLayoutEffect(() => {
    liveView.current = { viewKey, messages, selectedMail };
  }, [viewKey, messages, selectedMail]);
  const advanceIfSelected = useCallback((mail: MailIdentityMessage, moved = false) => {
    const current = liveView.current;
    if (viewKey !== current.viewKey || !isSameMailMessage(mail, current.selectedMail)) return;
    setSelectedMail(moved ? null : adjacentMail(current.messages, mail));
  }, [setSelectedMail, viewKey]);
  // Advance on the initiating click. A refusal may restore that selection
  // only if the user has not navigated elsewhere in the meantime.
  useLayoutEffect(() => {
    const origin = JSON.stringify(currentRequestContext());
    const stop = observeMailRemovals((removal, status) => {
      if (removal.scope !== origin || liveView.current.viewKey !== viewKey) return;
      if (status === 'pending') {
        const { selectedMail: mail, messages: visible } = liveView.current;
        if (!mail || !isSameMailMessage(mail, removal.message)) return;
        setSelectedMail(adjacentMail(visible, mail));
        pendingSelection.current = { removal, mail };
      } else if (pendingSelection.current?.removal === removal) {
        const { mail } = pendingSelection.current;
        pendingSelection.current = null;
        if (status === 'failed') setSelectedMail(mail);
      }
    });
    return () => { pendingSelection.current = null; stop(); };
  }, [setSelectedMail, viewKey]);
  const [hiddenAccounts, setHiddenAccounts] = useState<string[]>(() => readStorage(hiddenAccountsKey) ?? []);
  const visibleAccounts = useMemo(() => accounts.filter(account =>
    !hiddenAccounts.includes(accountKey(account))
    && (!selectedAccount || accountKey(account) === accountKey(selectedAccount)),
  ), [accounts, hiddenAccounts, selectedAccount]);
  const { counts, countStatuses, refreshCounts } = useMailCounts(visibleAccounts, visibleAccounts.length > 0 ? selectedAccount : null, !accountsLoading);
  const toggleAccountVisibility = useCallback((account: MailAccount) => {
    const key = accountKey(account);
    setHiddenAccounts(current => current.includes(key)
      ? current.filter(value => value !== key) : [...current, key]);
    setSelectedMail(null);
    setMessagesState([]);
  }, [setSelectedMail]);
  useEffect(() => {
    writeStorage(hiddenAccountsKey, hiddenAccounts);
    emitAppEvent('mail-visibility-changed');
  }, [hiddenAccounts]);
  const [sidebarState, setSidebarState] = useState<MailboxSidebarState>(() => ({
    compact: isCompact,
    open: !isCompact,
  }));
  const [removedMail, setRemovedMail] = useState<MailIdentityMessage | null>(null);
  const [readMail, setReadMail] = useState<MailIdentityMessage | null>(null);
  const [listRefreshToken, setListRefreshToken] = useState(0);
  const [identities, setIdentities] = useState<MailAccount[]>([]);
  const [defaultAccount, setDefaultAccount] = useState<MailAccount | null>(null);
  const [loadAccountsError] = useState(() => t(
    'mail.load_accounts_error',
    'Could not load mail accounts',
  ));
  const undoRef = useRef<(MailUndoAction & { archive?: ArchiveDecision }) | null>(null);

  const showMailboxSidebar = sidebarState.compact === isCompact
    ? sidebarState.open
    : !isCompact;
  const setShowMailboxSidebar = useCallback((action: BooleanAction) => {
    setSidebarState((currentState) => {
      const current = currentState.compact === isCompact
        ? currentState.open
        : !isCompact;
      return {
        compact: isCompact,
        open: typeof action === 'function' ? action(current) : action,
      };
    });
  }, [isCompact]);

  useEffect(() => {
    let active = true;
    void queryClient.query(mailIntegrations(scope))
      .then(document => {
        if (!active) return;
        const catalog = buildMailAccountCatalog(document);
        setAccounts(catalog.accounts);
        setIdentities(catalog.identities);
        setFallbackAccount(catalog.selectedAccount);
        setDefaultAccount(catalog.defaultAccount);
      })
      .catch((error: unknown) => {
        if (!active) return;
        logError('mail.load-accounts', error);
        toast.error(loadAccountsError);
      })
      .finally(() => {
        if (active) setAccountsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [loadAccountsError, scope]);

  const executeUndo = useCallback(async () => {
    const action = undoRef.current;
    if (!action) return;
    undoRef.current = null;
    toast.dismiss('undo-toast');
    if (action.archive) {
      action.archive.cancel();
      toast.success(t('mail.undo_success', 'Action undone'));
      return;
    }
    try {
      await moveMailMessage(action.mailId, action.email, {
        imap_folder: action.imap_folder,
        imap_uid: action.imap_uid,
        target_folder: 'INBOX',
      });
      setRemovedMail(null);
      setListRefreshToken((current) => current + 1);
      refreshCounts();
      toast.success(t('mail.undo_success', 'Action undone'));
    } catch {
      toast.error(t('mail.undo_error', 'Could not undo'));
    }
  }, [refreshCounts, t]);

  const recordUndo = useCallback((
    type: string,
    mailId: string,
    email: string,
    extra: MailUndoExtra = {},
    mail?: MailPageMessage,
    archive?: ArchiveDecision,
  ) => {
    const identity = mailMessageIdentity(mail ?? {
      account: email,
      id: mailId,
      imap_folder: extra.imap_folder,
      imap_uid: extra.imap_uid,
    });
    undoRef.current?.archive?.commit();
    const action = { email, identity, mailId, type, ...extra, archive };
    undoRef.current = action;
    setTimeout(() => {
      if (undoRef.current !== action) return;
      undoRef.current = null;
      archive?.commit();
      toast.dismiss('undo-toast');
    }, 8000);
    const label = type === 'trash'
      ? t('mail.undo_label_trashed', 'Deleted')
      : t('mail.undo_label_archived', 'Archived');
    toast(createElement(MailUndoToast, {
      label,
      onUndo: () => {
        if (undoRef.current === action) void executeUndo();
      },
      undoLabel: t('common.undo', 'Undo'),
    }), { duration: 8000, id: 'undo-toast' });
  }, [executeUndo, t]);

  const offerArchiveUndo = useEffectEvent((removal: MailRemoval) => {
    const { id, account, imap_uid, imap_folder } = removal.message;
    if (!account) return;
    const archive = removal.holdArchive?.();
    if (archive) recordUndo('archive', id, account, { imap_uid, imap_folder }, undefined, archive);
  });

  useLayoutEffect(() => {
    const origin = JSON.stringify(currentRequestContext());
    const stop = observeMailRemovals((removal, status) => {
      if (status === 'pending' && removal.scope === origin) offerArchiveUndo(removal);
    });
    const finish = () => {
      const action = undoRef.current;
      if (!action) return;
      undoRef.current = null;
      action.archive?.commit();
      toast.dismiss('undo-toast');
    };
    const stopHiding = subscribeWindowEvent('pagehide', finish);
    return () => { stop(); stopHiding(); finish(); };
  }, [scope]);

  useEffect(() => subscribeWindowEvent('keydown', (event) => {
    if (
      (event.metaKey || event.ctrlKey)
      && (event.key === 'z' || event.key === 'Z')
      && !event.shiftKey
    ) {
      const activeElement = document.activeElement;
      if (
        activeElement instanceof HTMLElement
        && (
          ['INPUT', 'TEXTAREA'].includes(activeElement.tagName)
          || activeElement.isContentEditable
        )
      ) return;
      event.preventDefault();
      void executeUndo();
    }
  }), [executeUndo]);

  const restoreListFocus = useRef(false);
  useLayoutEffect(() => {
    if (!restoreListFocus.current || selectedMail) return;
    restoreListFocus.current = false;
    focusMailList();
  }, [selectedMail]);

  useEffect(() => {
    if (isComposing || !selectedMail) return;
    return subscribeReaderKeys(() => {
      restoreListFocus.current = true;
      setSelectedMail(null);
    });
  }, [isComposing, selectedMail, setSelectedMail]);

  const handleMailRead = useCallback((mail: MailIdentityMessage) => {
    setReadMail(mail);
    // A read can finish before or during a move. Keep its confirmation when
    // restoring the reader, or the cached body would trigger a second read.
    setOpenedMail(current => current && isSameMailMessage(current, mail) ? { ...current, is_read: true } : current);
    const saved = pendingSelection.current;
    if (saved && isSameMailMessage(saved.mail, mail)) {
      pendingSelection.current = { ...saved, mail: { ...saved.mail, is_read: true } };
    }
  }, []);
  const handleMailMoved = useCallback((mail: MailIdentityMessage) => {
    setRemovedMail(mail);
    advanceIfSelected(mail, true);
    refreshCounts();
  }, [advanceIfSelected, refreshCounts]);
  const handleActionDone = useCallback((
    mailId?: string,
    actionType?: string,
    email?: string,
    extra: MailUndoExtra = {},
    mail?: MailPageMessage,
  ) => {
    const removed = actionType === 'trash' || actionType === 'archive';
    if (!removed) refreshCounts();
    if (mail && (!removed || (viewKey === liveView.current.viewKey && isSameMailMessage(mail, liveView.current.selectedMail)))) {
      advanceIfSelected(mail);
      setRemovedMail(mail);
    }
    if (
      mailId
      && email
      && (actionType === 'trash' || actionType === 'archive')
    ) recordUndo(actionType, mailId, email, extra, mail);
  }, [advanceIfSelected, refreshCounts, recordUndo, viewKey]);

  const closeSidebarOnCompact = useCallback(() => {
    if (isCompact) setShowMailboxSidebar(false);
  }, [isCompact, setShowMailboxSidebar]);
  const handleSelectFolder = useCallback((folder: string) => {
    setActiveFolder(folder);
    setActiveCategory(null);
    setActiveView(null);
    setActiveTagId(null);
    setSelectedMail(null);
    closeSidebarOnCompact();
  }, [closeSidebarOnCompact, setActiveCategory, setActiveFolder, setActiveTagId, setActiveView, setSelectedMail]);
  const handleSelectTag = useCallback((tagId: string | null) => {
    setActiveTagId(tagId);
    setSelectedMail(null);
    closeSidebarOnCompact();
  }, [closeSidebarOnCompact, setActiveTagId, setSelectedMail]);
  const handleSelectCategory = useCallback((category: string) => {
    setActiveCategory(category);
    setActiveFolder(null);
    setActiveView(null);
    setSelectedMail(null);
    setIsComposing(false);
    closeSidebarOnCompact();
  }, [closeSidebarOnCompact, setActiveCategory, setActiveFolder, setActiveView, setSelectedMail]);
  const handleSelectView = useCallback((view: MailView | null) => {
    setActiveView(view);
    setActiveFolder(view ? null : 'INBOX');
    if (view) setActiveCategory(null);
    setSelectedMail(null);
    setIsComposing(false);
    closeSidebarOnCompact();
  }, [closeSidebarOnCompact, setActiveCategory, setActiveFolder, setActiveView, setSelectedMail]);
  const handleCompose = useCallback(() => {
    setSelectedMail(null);
    const effectiveAccount = selectedAccount ?? defaultAccount;
    const prefix = effectiveAccount?.subject_prefix || '';
    setComposeData(prefix ? { initialSubject: prefix } : null);
    setIsComposing(true);
    closeSidebarOnCompact();
  }, [closeSidebarOnCompact, defaultAccount, selectedAccount, setSelectedMail]);
  const handleOpenComposer = useCallback((data?: MailComposeData | null) => {
    setComposeData(data || null);
    setIsComposing(true);
    closeSidebarOnCompact();
  }, [closeSidebarOnCompact]);
  const closeComposer = useCallback(() => {
    setIsComposing(false);
    setComposeData(null);
  }, []);
  const handleMailSelected = useCallback((mail: MailPageMessage | null) => {
    if (mail && isVaultDraft(mail)) {
      setComposeData(draftComposeData(mail));
      setSelectedMail(null);
      setIsComposing(true);
      return;
    }
    setIsComposing(false);
    setSelectedMail(mail);
  }, [setSelectedMail]);
  const handleRecordAction = useCallback((
    type: string,
    mailId: string,
    email: string,
    extra: MailUndoExtra = {},
    mail?: MailPageMessage,
  ) => {
    recordUndo(type, mailId, email, extra, mail);
    if ((type === 'trash' || type === 'archive') && mail) advanceIfSelected(mail);
  }, [advanceIfSelected, recordUndo]);

  return {
    accounts,
    accountsLoading,
    visibleAccounts,
    hiddenAccounts,
    toggleAccountVisibility,
    activeCategory,
    activeFolder,
    activeTagId,
    activeView,
    composeData,
    closeComposer,
    counts,
    countStatuses,
    handleActionDone,
    handleCompose,
    handleMailMoved,
    handleMailRead,
    handleMailSelected,
    handleOpenComposer,
    handleRecordAction,
    handleSelectCategory,
    handleSelectFolder,
    handleSelectTag,
    handleSelectView,
    identities,
    isCompact,
    isComposing,
    listRefreshToken,
    messages,
    readMail,
    refreshCounts,
    removedMail,
    searchQuery,
    selectedAccount,
    selectedMail,
    setIsComposing,
    setListRefreshToken,
    setMessages: setMessagesState,
    setSearchQuery,
    setSelectedAccount,
    setSelectedMail,
    setShowMailboxSidebar,
    showMailboxSidebar,
  };
}
