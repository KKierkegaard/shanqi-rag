import MessageItem from '@/components/message-item';
import { MessageType } from '@/constants/chat';
import { Flex, Spin } from 'antd';
import {
  useGetFileIcon,
  useGetSendButtonDisabled,
  useSendButtonDisabled,
  useSendNextMessage,
} from '../hooks';
import { buildMessageItemReference } from '../utils';

import MessageInput from '@/components/message-input';
import PdfDrawer from '@/components/pdf-drawer';
import { useClickDrawer } from '@/components/pdf-drawer/hooks';
import { Button, Tooltip } from 'antd';
import { useFetchUserInfo } from '@/hooks/user-setting-hooks';
import { useTranslate } from '@/hooks/common-hooks';
import { useFetchNextConversation, useFetchNextDialog } from '@/hooks/chat-hooks';
import { buildMessageUuidWithRole } from '@/utils/chat';
import { Download } from 'lucide-react';
import { memo, useCallback } from 'react';
import { exportChatToWord } from '../export-word';
import styles from './index.less';

interface IProps {
  controller: AbortController;
}

const ChatContainer = ({ controller }: IProps) => {
  const { data: conversation } = useFetchNextConversation();
  const { data: currentDialog } = useFetchNextDialog();

  const {
    value,
    scrollRef,
    messageContainerRef,
    loading,
    sendLoading,
    derivedMessages,
    handleInputChange,
    handlePressEnter,
    regenerateMessage,
    removeMessageById,
    stopOutputMessage,
  } = useSendNextMessage(controller);

  const { visible, hideModal, documentId, selectedChunk, clickDocumentButton } =
    useClickDrawer();
  const disabled = useGetSendButtonDisabled();
  const sendDisabled = useSendButtonDisabled(value);
  useGetFileIcon();
  const { data: userInfo } = useFetchUserInfo();
  const { t } = useTranslate('chat');

  const handleExportWord = useCallback(() => {
    exportChatToWord({
      title: conversation.name || currentDialog.name || t('chat'),
      messages: derivedMessages,
      references: conversation.reference,
    });
  }, [
    conversation.name,
    conversation.reference,
    currentDialog.name,
    derivedMessages,
    t,
  ]);

  return (
    <>
      <Flex flex={1} className={styles.chatContainer} vertical>
        <Flex justify="flex-end" align="center" className={styles.chatHeader}>
          <Tooltip title={t('exportWordTip')}>
            <Button
              icon={<Download className="size-4" />}
              onClick={handleExportWord}
              disabled={!derivedMessages?.some((message) => message.content)}
            >
              {t('exportWord')}
            </Button>
          </Tooltip>
        </Flex>
        <Flex
          flex={1}
          vertical
          className={styles.messageContainer}
          ref={messageContainerRef}
        >
          <div>
            <Spin spinning={loading}>
              {derivedMessages?.map((message, i) => {
                return (
                  <MessageItem
                    loading={
                      message.role === MessageType.Assistant &&
                      sendLoading &&
                      derivedMessages.length - 1 === i
                    }
                    key={buildMessageUuidWithRole(message)}
                    item={message}
                    nickname={userInfo.nickname}
                    avatar={userInfo.avatar}
                    avatarDialog={currentDialog.icon}
                    reference={buildMessageItemReference(
                      {
                        message: derivedMessages,
                        reference: conversation.reference,
                      },
                      message,
                    )}
                    clickDocumentButton={clickDocumentButton}
                    index={i}
                    removeMessageById={removeMessageById}
                    regenerateMessage={regenerateMessage}
                    sendLoading={sendLoading}
                  ></MessageItem>
                );
              })}
            </Spin>
          </div>
          <div ref={scrollRef} />
        </Flex>
        <MessageInput
          disabled={disabled}
          sendDisabled={sendDisabled}
          sendLoading={sendLoading}
          value={value}
          onInputChange={handleInputChange}
          onPressEnter={handlePressEnter}
          stopOutputMessage={stopOutputMessage}
        ></MessageInput>
      </Flex>
      <PdfDrawer
        visible={visible}
        hideModal={hideModal}
        documentId={documentId}
        chunk={selectedChunk}
      ></PdfDrawer>
    </>
  );
};

export default memo(ChatContainer);
