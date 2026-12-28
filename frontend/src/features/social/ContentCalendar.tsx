import { LoadingIndicator } from '../../shared/ui/loading/ActivityIndicator';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ChevronLeft, ChevronRight, Clock, Trash2 } from 'lucide-react';

import ConfirmModal from '../../shared/ui/dialogs/ConfirmModal';
import i18n from '../../shared/i18n/i18n';
import { logError } from '../../shared/notifications/notifyError';
import { toast } from '../../shared/notifications/toast';
import {
  useCancelScheduledSocialPost,
  useScheduledSocialPosts,
} from '../../shared/api/useSocialData';
import {
  formatScheduledTime,
  isLocalToday,
  postsForLocalDay,
  weekDaysFor,
} from './contentCalendarUtils';


/** Render scheduled social posts in a local-time weekly calendar. */
export default function ContentCalendar() {
  const [currentWeek, setCurrentWeek] = useState(() => new Date());
  const [confirmTarget, setConfirmTarget] = useState<string | null>(null);
  const { t } = useTranslation();
  const { data: scheduledPosts = [], isLoading } = useScheduledSocialPosts();
  const cancelScheduledPost = useCancelScheduledSocialPost();
  const weekDays = weekDaysFor(currentWeek);

  const doCancelPost = async (): Promise<void> => {
    const postId = confirmTarget;
    if (!postId) return;
    setConfirmTarget(null);
    try {
      await cancelScheduledPost.mutateAsync(postId);
      toast.success(t('content_calendar.post_cancelled', 'Post canceled'));
    } catch (error: unknown) {
      logError('content-calendar-cancel', error);
      toast.error(t(
        'content_calendar.cancel_post_error',
        'Error cancelling post',
      ));
    }
  };

  const navigateWeek = (direction: -1 | 1): void => {
    setCurrentWeek((current) => {
      const next = new Date(current);
      next.setDate(next.getDate() + direction * 7);
      return next;
    });
  };

  return (
    <div className="h-full flex flex-col p-3 sm:p-6 overflow-hidden">
      <div className="flex items-center gap-4 mb-4 shrink-0">
        <div className="flex w-full sm:w-auto justify-between items-center gap-2 bg-[var(--bg-secondary)] rounded-lg p-1 border border-[var(--border-primary)]">
          <button
            type="button"
            aria-label={t('content_calendar.previous_week', 'Previous week')}
            onClick={() => {
              navigateWeek(-1);
            }}
            className="grid place-items-center size-11 shrink-0 hover:bg-[var(--bg-tertiary)] rounded-md transition-colors text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <ChevronLeft size={18} />
          </button>
          <span className="font-semibold text-sm sm:min-w-48 text-center text-[var(--text-primary)]">
            {weekDays.at(0)?.toLocaleDateString(i18n.language, {
              day: 'numeric',
              month: 'short',
            })}
            {' – '}
            {weekDays.at(-1)?.toLocaleDateString(i18n.language, {
              day: 'numeric',
              month: 'short',
            })}
          </span>
          <button
            type="button"
            aria-label={t('content_calendar.next_week', 'Next week')}
            onClick={() => {
              navigateWeek(1);
            }}
            className="grid place-items-center size-11 shrink-0 hover:bg-[var(--bg-tertiary)] rounded-md transition-colors text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <ChevronRight size={18} />
          </button>
        </div>
      </div>

      <div className="@container min-h-0 flex-1 overflow-hidden flex flex-col">
        {isLoading
          ? (
              <div className="flex flex-col justify-center items-center h-full text-[var(--text-secondary)] gap-4">
                <LoadingIndicator>{t('content_calendar.loading', 'Loading calendar...')}</LoadingIndicator>
              </div>
            )
          : (
              <div className="flex flex-col overflow-y-auto pb-16 @min-[1080px]:grid @min-[1080px]:grid-cols-7 @min-[1080px]:grid-rows-1 @min-[1080px]:gap-2.5 @min-[1080px]:pb-0 flex-1 min-h-0">
                {weekDays.map((day) => {
                  const dayPosts = postsForLocalDay(scheduledPosts, day);
                  const today = isLocalToday(day);
                  return (
                    <div
                      key={day.toISOString()}
                      className="grid shrink-0 grid-cols-[3.5rem_minmax(0,1fr)] border-t border-[var(--border-primary)] bg-[var(--bg-primary)] @min-[1080px]:flex @min-[1080px]:flex-col @min-[1080px]:rounded-xl @min-[1080px]:border @min-[1080px]:overflow-hidden"
                    >
                      <div className="flex flex-col items-center justify-center self-start py-2 @min-[1080px]:flex-row @min-[1080px]:self-stretch @min-[1080px]:gap-2 @min-[1080px]:bg-[var(--bg-secondary)] @min-[1080px]:border-b border-[var(--border-primary)]">
                        <div className="text-xs font-semibold uppercase text-[var(--text-secondary)]">
                          {day.toLocaleDateString(i18n.language, { weekday: 'short' })}
                        </div>
                        <div aria-current={today ? 'date' : undefined} className={`grid size-8 place-items-center rounded-full font-semibold ${today ? 'bg-[var(--gnosi-action-bg)] text-white' : 'text-[var(--text-primary)]'}`}>
                          {day.getDate()}
                        </div>
                      </div>

                      <div className="min-w-0 flex-1 py-2 space-y-2 @min-[1080px]:px-2 @min-[1080px]:overflow-y-auto">
                        {dayPosts.length === 0
                          ? (
                              <div className="text-sm text-[var(--text-secondary)] p-3 @min-[1080px]:text-center">
                                <span>—</span>
                              </div>
                            )
                          : dayPosts.map((post) => (
                              <div
                                key={post.id}
                                className="relative p-2.5 rounded-lg border border-[var(--border-primary)] border-l-3 border-l-[var(--gnosi-action-bg)] [overflow-wrap:anywhere]"
                              >
                                <div className="flex items-center gap-1 pr-7 text-xs font-semibold text-[var(--gnosi-link)] mb-2">
                                  <Clock size={12} />
                                  {formatScheduledTime(post.scheduled_time)}
                                </div>
                                <div className="text-sm text-[var(--text-primary)] mb-2">
                                  {post.content}
                                </div>
                                <div className="flex gap-1 flex-wrap">
                                  {post.networks.map((network) => (
                                    <span
                                      key={network}
                                      className="min-w-0 text-[var(--text-secondary)] text-xs font-medium"
                                    >
                                      {network}
                                    </span>
                                  ))}
                                </div>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setConfirmTarget(post.id);
                                  }}
                                  className="absolute top-0 right-0 grid size-8 place-items-center rounded text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)] hover:text-[var(--status-error-text)] pointer-coarse:size-11"
                                  title={t(
                                    'content_calendar.cancel_post_button',
                                    'Cancel',
                                  )}
                                >
                                  <Trash2 size={14} />
                                </button>
                              </div>
                            ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
      </div>

      <ConfirmModal
        isOpen={confirmTarget !== null}
        onClose={() => {
          setConfirmTarget(null);
        }}
        onConfirm={doCancelPost}
        title={t('content_calendar.cancel_confirm_title', 'Cancel post')}
        message={t(
          'content_calendar.cancel_confirm_message',
          'Cancel this scheduled post?',
        )}
        confirmText={t(
          'content_calendar.cancel_confirm_yes',
          'Yes, cancel',
        )}
        cancelText={t('content_calendar.cancel_confirm_no', 'No')}
        isDestructive
      />
    </div>
  );
}
