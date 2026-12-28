import { emitAppEvent } from '../platform/app-events';
import {
  defineStorageKey,
  readStorage,
  removeStorage,
  stringStorageCodec,
  writeStorage,
} from '../platform/browser-storage';


export type MailBodyTheme = 'auto' | 'light' | 'dark';
export const MAIL_DARK_BODY_EVENT = 'gnosi-mail-dark-body-changed';
export const MAIL_DARK_BODY_KEY = defineStorageKey('gnosi_mail_dark_body', stringStorageCodec);


// The old checkbox only wrote 0 or 1 after an explicit choice.
export function readMailBodyTheme(): MailBodyTheme {
  const value = readStorage(MAIL_DARK_BODY_KEY);
  if (value === '1') return 'dark';
  if (value === '0') return 'light';
  return 'auto';
}


export function writeMailBodyTheme(theme: MailBodyTheme): boolean {
  const saved = theme === 'auto'
    ? removeStorage(MAIL_DARK_BODY_KEY)
    : writeStorage(MAIL_DARK_BODY_KEY, theme === 'dark' ? '1' : '0');
  if (saved) emitAppEvent(MAIL_DARK_BODY_EVENT);
  return saved;
}
