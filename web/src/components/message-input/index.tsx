'use client';

import { useTranslate } from '@/hooks/common-hooks';
import { cn } from '@/lib/utils';
import { CircleStop, SendHorizontal } from 'lucide-react';
import {
  ChangeEventHandler,
  memo,
  useCallback,
} from 'react';
import styles from './index.less';

interface IProps {
  disabled: boolean;
  value: string;
  sendDisabled: boolean;
  sendLoading: boolean;
  onPressEnter(documentIds: string[]): void;
  onInputChange: ChangeEventHandler<HTMLTextAreaElement>;
  stopOutputMessage?(): void;
}

const MessageInput = ({
  disabled,
  value,
  onPressEnter,
  sendDisabled,
  sendLoading,
  onInputChange,
  stopOutputMessage,
}: IProps) => {
  const { t } = useTranslate('chat');

  const handlePressEnter = useCallback(() => {
    onPressEnter([]);
  }, [onPressEnter]);

  const handleKeyDown = useCallback(
    async (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
      if (event.key === 'Enter' && event.shiftKey) return;
      if (event.key !== 'Enter') return;
      if (sendDisabled || sendLoading) return;

      event.preventDefault();
      handlePressEnter();
    },
    [sendDisabled, sendLoading, handlePressEnter],
  );

  const handleStopOutputMessage = useCallback(() => {
    stopOutputMessage?.();
  }, [stopOutputMessage]);

  return (
    <div className={cn(styles.messageInputWrapper, 'dark:bg-black')}>
      <textarea
        className={styles.textarea}
        placeholder={t('sendPlaceholder')}
        value={value}
        disabled={disabled}
        rows={2}
        onKeyDown={handleKeyDown as any}
        onChange={onInputChange}
      />
      <div className={styles.footer}>
        {sendLoading ? (
          <button
            type="button"
            className={styles.iconBtn}
            onClick={handleStopOutputMessage}
          >
            <CircleStop className="size-5" />
          </button>
        ) : (
          <button
            type="button"
            className={styles.sendBtn}
            onClick={handlePressEnter}
            disabled={sendDisabled || sendLoading}
          >
            <SendHorizontal className="size-5" />
          </button>
        )}
      </div>
    </div>
  );
};

export default memo(MessageInput);
