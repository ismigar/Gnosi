import { ModalPortal } from '../../../shared/ui/ModalPortal';
import {
  useCallback,
  useRef,
  useState,
  type SyntheticEvent,
} from 'react';
import {
  Bell,
  Check,
  Globe,
  Hash,
  Plus,
  Rss,
  X,
  type LucideIcon,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import type { SocialStream } from '../../../shared/api/social';
import { SocialNetworkIcon } from './network/social/SocialNetworkIcon';


interface NetworkOption {
  readonly color: string;
  readonly icon: string;
  readonly id: string;
  readonly name: string;
}


interface StreamTypeOption {
  readonly description: string;
  readonly icon: LucideIcon;
  readonly id: string;
  readonly label: string;
}


const DEFAULT_NETWORK: NetworkOption = {
  color: 'bg-purple-500/20 text-purple-200',
  icon: '🐘',
  id: 'mastodon',
  name: 'Mastodon',
};


const NETWORKS: readonly NetworkOption[] = [
  DEFAULT_NETWORK,
  { color: 'bg-blue-500/20 text-blue-200', icon: '🦋', id: 'bluesky', name: 'Bluesky' },
  { color: 'bg-blue-700/20 text-blue-200', icon: '💼', id: 'linkedin', name: 'LinkedIn' },
  { color: 'bg-blue-600/20 text-blue-200', icon: '📘', id: 'facebook', name: 'Facebook' },
  { color: 'bg-sky-500/20 text-sky-200', icon: '✈️', id: 'telegram', name: 'Telegram' },
];


const DEFAULT_STREAM_TYPE: StreamTypeOption = {
  description: 'Following feed',
  icon: Rss,
  id: 'home',
  label: 'Home Timeline',
};


const STREAM_TYPES: readonly StreamTypeOption[] = [
  DEFAULT_STREAM_TYPE,
  { description: 'Posts sent via this app', icon: Rss, id: 'my-posts', label: 'My Published History' },
  { description: 'Mentions and interactions', icon: Bell, id: 'notifications', label: 'Notifications' },
  { description: 'Global activity', icon: Globe, id: 'public', label: 'Public / Federated' },
  { description: 'Track specific tags', icon: Hash, id: 'tag', label: 'Hashtag' },
];


export interface AddStreamModalProps {
  readonly isOpen: boolean;
  readonly onAdd: (stream: SocialStream) => unknown;
  readonly onClose: () => unknown;
}


export default function AddStreamModal({
  isOpen,
  onAdd,
  onClose,
}: AddStreamModalProps) {
  const { t } = useTranslation();
  const [selectedNetwork, setSelectedNetwork] = useState(DEFAULT_NETWORK);
  const [selectedType, setSelectedType] = useState(DEFAULT_STREAM_TYPE);
  const modalRef = useRef<HTMLDivElement | null>(null);

  const handleSubmit = useCallback((
    event?: SyntheticEvent<HTMLFormElement, SubmitEvent>,
  ): void => {
    event?.preventDefault();
    const stream = {
      icon: selectedNetwork.icon,
      id: `${selectedNetwork.id}-${selectedType.id}`,
      network: selectedNetwork.id,
      title: `${selectedNetwork.name} ${selectedType.label}`,
      type: selectedType.id,
    };
    onAdd(stream);
    onClose();
  }, [onAdd, onClose, selectedNetwork, selectedType]);

  useModalKeyboard({
    containerRef: modalRef,
    isOpen,
    onClose,
    onConfirm: () => {
      handleSubmit();
    },
    trapFocus: true,
  });

  if (!isOpen) return null;

  const restrictedNetwork = ['facebook', 'linkedin', 'telegram']
    .includes(selectedNetwork.id);
  const visibleStreamTypes = STREAM_TYPES.filter((streamType) => {
    if (streamType.id === 'home' && restrictedNetwork) return false;
    if (streamType.id === 'my-posts' && !restrictedNetwork) return false;
    return true;
  });

  return (
    <ModalPortal><div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm transition-opacity" />
      <div
        aria-label={t('social.add_stream_title', 'Add New Stream')}
        aria-modal="true"
        className="relative w-full max-w-md bg-[var(--bg-primary)] border border-[var(--border-primary)] rounded-2xl shadow-[var(--shadow-raised)] max-h-[90dvh] overflow-y-auto animate-in fade-in zoom-in-95 duration-200"
        ref={modalRef}
        role="dialog"
      >
        <div className="flex items-center justify-between p-4 sm:p-6 border-b border-[var(--border-primary)] bg-[var(--bg-secondary)]">
          <h2 className="text-xl font-semibold text-[var(--text-primary)]">
            {t('social.add_stream_title', 'Add New Stream')}
          </h2>
          <button
            aria-label={t('common.close', 'Close')}
            className="text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors p-1 rounded-lg hover:bg-[var(--bg-tertiary)]"
            onClick={onClose}
            type="button"
          >
            <X size={20} />
          </button>
        </div>
        <form className="p-4 sm:p-6 space-y-6" onSubmit={handleSubmit}>
          <div className="space-y-3">
            <label className="text-sm font-medium text-[var(--text-secondary)] uppercase tracking-wider">
              {t('social.network', 'Network')}
            </label>
            <div className="grid grid-cols-1 min-[400px]:grid-cols-2 gap-3">
              {NETWORKS.map((network) => (
                <button
                  className={`flex items-center gap-3 p-3 rounded-xl border transition-all text-left ${selectedNetwork.id === network.id
                    ? 'bg-[var(--sidebar-item-active)] border-[var(--gnosi-link)] text-[var(--sidebar-item-active-text)]'
                    : 'bg-[var(--bg-secondary)] border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-tertiary)] hover:text-[var(--text-primary)]'
                  }`}
                  key={network.id}
                  onClick={() => {
                    setSelectedNetwork(network);
                  }}
                  type="button"
                >
                  <SocialNetworkIcon network={network.id} size={22} />
                  <span className="font-medium">{network.name}</span>
                  {selectedNetwork.id === network.id && (
                    <Check className="ml-auto text-[var(--gnosi-link)]" size={16} />
                  )}
                </button>
              ))}
            </div>
          </div>
          <div className="space-y-3">
            <label className="text-sm font-medium text-[var(--text-secondary)] uppercase tracking-wider">
              {t('social.stream_type', 'Stream Type')}
            </label>
            <div className="grid grid-cols-1 gap-2">
              {visibleStreamTypes.map((streamType) => {
                const Icon = streamType.icon;
                return (
                  <button
                    className={`flex items-center gap-4 p-3 rounded-xl border transition-all text-left group ${selectedType.id === streamType.id
                      ? 'bg-[var(--sidebar-item-active)] border-[var(--gnosi-link)] text-[var(--sidebar-item-active-text)]'
                      : 'bg-transparent border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)] hover:text-[var(--text-primary)]'
                    }`}
                    key={streamType.id}
                    onClick={() => {
                      setSelectedType(streamType);
                    }}
                    type="button"
                  >
                    <div className={`p-2 rounded-lg transition-colors ${selectedType.id === streamType.id
                      ? 'bg-[var(--gnosi-action-bg)] text-white'
                      : 'bg-[var(--bg-secondary)] text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]'
                    }`}>
                      <Icon size={18} />
                    </div>
                    <div>
                      <div className="font-medium">
                        {t(`social.stream.${streamType.id}.label`, streamType.label)}
                      </div>
                      <div className="text-xs text-[var(--text-secondary)]">
                        {t(`social.stream.${streamType.id}.desc`, streamType.description)}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
          <button
            className="w-full bg-[var(--gnosi-action-bg)] hover:brightness-110 text-white font-medium py-3 rounded-xl transition-all flex items-center justify-center gap-2 mt-4"
            data-autofocus="true"
            type="submit"
          >
            <Plus size={20} />
            {t('social.add_stream', 'Add stream')}
          </button>
        </form>
      </div>
    </div></ModalPortal>
  );
}
