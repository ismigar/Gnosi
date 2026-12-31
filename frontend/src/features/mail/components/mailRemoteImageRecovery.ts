import { subscribeElementEvent } from '../../../shared/platform/browser-events';
import type { RemoteMailImageFailureReason } from '../../../shared/api/mail-specialized';


interface RemoteMailImageRecoveryOptions {
  readonly loadAll?: boolean;
  readonly waitingForThread?: boolean;
  readonly subscribeAccess?: (update: () => void) => () => void;
  readonly canRestore?: (token: string) => boolean;
  readonly fallbackLabel: string;
  readonly fallbackDetail: string;
  readonly failureDetail?: (reason: RemoteMailImageFailureReason) => string;
  readonly openOriginalLabel: string;
  readonly onStateChange?: () => void;
  readonly openOriginalSource?: (token: string) => void;
  readonly recoveryPromptLabel: string;
  readonly recoveryActionLabel: string;
  readonly recoveringLabel: string;
  readonly retryLabel: string;
  readonly recoverSource?: (token: string) => Promise<RemoteImageRecoveryResult>;
  readonly releaseRecoveredSource?: (source: string) => void;
  readonly timeoutMs?: number;
  readonly maxRetries?: number;
}


export type RemoteImageRecoveryResult =
  | { readonly source: string; readonly onLoaded?: () => void }
  | { readonly error: RemoteMailImageFailureReason };


export function installRemoteMailImageRecovery(
  document: Document,
  options: RemoteMailImageRecoveryOptions,
): () => void {
  const timeoutMs = options.timeoutMs ?? 8000;
  const maxRetries = options.maxRetries ?? 3;
  const cleanups: Array<() => void> = [];

  const monitor = (image: HTMLImageElement): void => {
    if (image.dataset.gnosiRecoveryInstalled === 'true') return;
    const originalState = image.dataset.gnosiRemoteImage;
    image.dataset.gnosiRecoveryInstalled = 'true';
    let active = true;
    let phase: 'pending' | 'offered' | 'recovering' | 'recovered' | 'failed' | 'loaded'
      = 'pending';
    let recoveredSource: string | null = null;
    let remember: (() => void) | undefined;
    let activeFallback: HTMLElement | null = null;
    let timeoutTimer: ReturnType<typeof setTimeout> | undefined;
    let recoveryAttempts = 0;
    let failureReason: RemoteMailImageFailureReason = 'unavailable';
    const alt = image.alt.trim();
    const localImage = image.dataset.gnosiLocalImage === 'pending';

    const clearTimers = (): void => {
      if (timeoutTimer !== undefined) {
        clearTimeout(timeoutTimer);
        timeoutTimer = undefined;
      }
    };
    const releaseRecoveredSource = (): void => {
      if (!recoveredSource) return;
      options.releaseRecoveredSource?.(recoveredSource);
      recoveredSource = null;
    };
    const renderCopy = (fallback: HTMLElement, label: string, detail?: string): void => {
      const description = alt ? `${alt} — ${label}` : label;
      fallback.setAttribute('aria-label', description);
      fallback.title = detail ? `${description}. ${detail}` : description;
      const icon = document.createElement('span');
      icon.className = 'gnosi-remote-image-icon';
      icon.setAttribute('aria-hidden', 'true');
      icon.textContent = '▧';
      fallback.replaceChildren(icon);
    };
    const renderFinalCopy = (fallback: HTMLElement): void => {
      fallback.dataset.gnosiRemoteImage = 'unavailable';
      fallback.dataset.gnosiRemoteImageReason = failureReason;
      renderCopy(
        fallback,
        options.fallbackLabel,
        options.failureDetail?.(failureReason) ?? options.fallbackDetail,
      );
    };
    const startRecovery = (fallback: HTMLElement, token: string): void => {
      if (!active || !options.recoverSource
        || recoveryAttempts >= maxRetries
        || (phase !== 'offered' && phase !== 'failed')) return;
      recoveryAttempts += 1;
      phase = 'recovering';
      fallback.dataset.gnosiRemoteImage = 'recovering';
      fallback.setAttribute('aria-live', 'polite');
      const button = fallback.querySelector<HTMLButtonElement>('.gnosi-remote-image-recover');
      if (button) {
        button.disabled = true;
        button.textContent = options.recoveringLabel;
      }
      void options.recoverSource(token).then((result) => {
        if (!active || phase !== 'recovering' || !fallback.isConnected) {
          if ('source' in result) options.releaseRecoveredSource?.(result.source);
          return;
        }
        if ('error' in result) {
          failureReason = result.error;
          renderFailure(fallback, token);
          return;
        }
        recoveredSource = result.source;
        remember = result.onLoaded;
        phase = 'recovered';
        image.dataset.gnosiRemoteImage = 'recovered';
        timeoutTimer = setTimeout(showFailedImage, timeoutMs);
        image.src = result.source;
        options.onStateChange?.();
      }).catch(() => {
        if (!active || phase !== 'recovering') return;
        renderFailure(fallback, token);
      });
    };
    const appendAction = (
      fallback: HTMLElement,
      token: string,
      label: string,
      action: () => void,
      className: string,
    ): void => {
      const button = document.createElement('button');
      button.className = className;
      button.type = 'button';
      button.textContent = label;
      const unsubscribeClick = subscribeElementEvent(button, 'click', event => {
        event.preventDefault();
        event.stopPropagation();
        action();
      });
      cleanups.push(unsubscribeClick);
      fallback.append(button);
    };
    const appendActions = (fallback: HTMLElement, token: string, label: string): void => {
      const actions = document.createElement('span');
      actions.className = 'gnosi-remote-image-actions';
      if (options.recoverSource && recoveryAttempts < maxRetries) {
        appendAction(
          actions,
          token,
          label,
          () => { startRecovery(fallback, token); },
          'gnosi-remote-image-action gnosi-remote-image-recover',
        );
      }
      if (options.openOriginalSource) {
        appendAction(
          actions,
          token,
          options.openOriginalLabel,
          () => { options.openOriginalSource?.(token); },
          'gnosi-remote-image-action gnosi-remote-image-open-original',
        );
      }
      if (!actions.childElementCount) return;
      actions.hidden = true;
      const toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'gnosi-remote-image-icon';
      toggle.textContent = '▧';
      toggle.setAttribute('aria-label', fallback.title);
      toggle.setAttribute('aria-expanded', 'false');
      cleanups.push(subscribeElementEvent(toggle, 'click', event => {
        // A missing image may itself be wrapped in a newsletter link.
        event.preventDefault();
        event.stopPropagation();
        actions.hidden = !actions.hidden;
        toggle.setAttribute('aria-expanded', String(!actions.hidden));
        options.onStateChange?.();
      }));
      fallback.replaceChildren(toggle, actions);
    };
    const renderFailure = (fallback: HTMLElement, token: string): void => {
      clearTimers();
      releaseRecoveredSource();
      phase = 'failed';
      activeFallback = fallback;
      fallback.setAttribute('role', 'group');
      renderFinalCopy(fallback);
      appendActions(fallback, token, options.retryLabel);
      options.onStateChange?.();
    };
    const showFailedImage = (): void => {
      if (!active || phase === 'loaded') return;
      const token = image.dataset.gnosiRemoteToken?.trim() || '';
      const fallback = activeFallback?.isConnected
        ? activeFallback
        : document.createElement('span');
      fallback.className = 'gnosi-remote-image-fallback';
      if (token) renderFailure(fallback, token);
      else {
        phase = 'failed';
        activeFallback = fallback;
        fallback.setAttribute('role', 'img');
        renderFinalCopy(fallback);
      }
      if (image.isConnected) image.replaceWith(fallback);
      options.onStateChange?.();
    };
    const offerRecovery = (): void => {
      if (!active || phase !== 'pending') return;
      const token = image.dataset.gnosiRemoteToken?.trim() || '';
      if (!token || !options.recoverSource) {
        showFailedImage();
        return;
      }
      phase = 'offered';
      const fallback = document.createElement('span');
      activeFallback = fallback;
      fallback.className = 'gnosi-remote-image-fallback';
      fallback.dataset.gnosiRemoteImage = 'recovery-offered';
      fallback.setAttribute('role', 'group');
      renderCopy(fallback, options.recoveryPromptLabel);
      image.replaceWith(fallback);
      const update = () => {
        if (!active || phase !== 'offered') return;
        if (!options.waitingForThread && !fallback.querySelector('.gnosi-remote-image-actions')) {
          appendActions(fallback, token, options.recoveryActionLabel);
        }
        if (options.loadAll || options.canRestore?.(token)) startRecovery(fallback, token);
      };
      if (options.subscribeAccess) cleanups.push(options.subscribeAccess(update));
      update();
      options.onStateChange?.();
    };
    const markLoaded = (): void => {
      if (localImage && phase === 'pending') {
        phase = 'loaded';
        clearTimers();
        image.dataset.gnosiLocalImage = 'loaded';
        options.onStateChange?.();
        return;
      }
      if (phase !== 'recovered' || !activeFallback?.isConnected) return;
      phase = 'loaded';
      clearTimers();
      remember?.();
      remember = undefined;
      image.dataset.gnosiRemoteImage = 'loaded';
      activeFallback.replaceWith(image);
      activeFallback = null;
      options.onStateChange?.();
    };
    const unsubscribeLoad = subscribeElementEvent(image, 'load', markLoaded);
    const unsubscribeError = subscribeElementEvent(image, 'error', () => {
      if (phase === 'recovered' || (localImage && phase === 'pending')) {
        showFailedImage();
      }
    });
    cleanups.push(() => {
      active = false;
      clearTimers();
      releaseRecoveredSource();
      unsubscribeLoad();
      unsubscribeError();
      // A revoked permission or late junk warning must remove the old blob
      // before paint. Restore only the sanitized image, never its remote URL.
      if (originalState === 'pending') {
        image.removeAttribute('src');
        image.dataset.gnosiRemoteImage = originalState;
        activeFallback?.replaceWith(image);
        delete image.dataset.gnosiRecoveryInstalled;
      } else if (localImage && phase === 'pending') {
        delete image.dataset.gnosiRecoveryInstalled;
      }
    });

    if (image.dataset.gnosiRemoteImage === 'blocked') {
      showFailedImage();
      return;
    }
    if (localImage) {
      if (image.complete) {
        if (image.naturalWidth > 0) markLoaded();
        else showFailedImage();
        return;
      }
      timeoutTimer = setTimeout(showFailedImage, timeoutMs);
      return;
    }
    offerRecovery();
  };

  document
    .querySelectorAll<HTMLImageElement>(
      'img[data-gnosi-remote-image], img[data-gnosi-local-image]',
    )
    .forEach((image) => {
      monitor(image);
    });
  return () => { cleanups.forEach((cleanup) => { cleanup(); }); };
}
