import { starMailMessage } from '../../shared/api/mail';
import { currentRequestContext } from '../../shared/api/request-context';
import { emitAppEvent } from '../../shared/platform/app-events';
import { mailMessageIdentity, type MailIdentityMessage } from './mailIdentity';


export async function saveMailStar(
  target: MailIdentityMessage,
  email: string,
  starred: boolean,
  messageId = target.id,
): Promise<void> {
  const scope = JSON.stringify(currentRequestContext());
  const identity = mailMessageIdentity(target, email);
  await starMailMessage(messageId, email, starred);
  emitAppEvent('gnosi-mail-star-changed', { scope, identity, starred });
}
