import { KnowledgeBaseSelector } from '@/components/knowledge-base-selector';
import { NextMessageInput } from '@/components/message-input/next';
import MessageItem from '@/components/message-item';
import PdfDrawer from '@/components/pdf-drawer';
import { useClickDrawer } from '@/components/pdf-drawer/hooks';
import { Button } from '@/components/ui/button';
import { MessageType } from '@/constants/chat';
import {
  useFetchConversation,
  useFetchDialog,
  useGetChatSearchParams,
} from '@/hooks/use-chat-request';
import { useFetchUserInfo } from '@/hooks/user-setting-hooks';
import { exportChatToWord } from '@/pages/chat/export-word';
import { buildMessageUuidWithRole } from '@/utils/chat';
import { Download } from 'lucide-react';
import { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import {
  useGetSendButtonDisabled,
  useSendButtonDisabled,
} from '../../hooks/use-button-disabled';
import { useSendMessage } from '../../hooks/use-send-chat-message';
import { buildMessageItemReference } from '../../utils';

interface IProps {
  controller: AbortController;
  stopOutputMessage(): void;
}

export function SingleChatBox({ controller, stopOutputMessage }: IProps) {
  const {
    value,
    scrollRef,
    messageContainerRef,
    sendLoading,
    derivedMessages,
    handleInputChange,
    handlePressEnter,
    regenerateMessage,
    removeMessageById,
  } = useSendMessage(controller);
  const { data: userInfo } = useFetchUserInfo();
  const { data: currentDialog } = useFetchDialog();
  const { conversationId } = useGetChatSearchParams();
  const { data: conversation } = useFetchConversation();
  const { t } = useTranslation();
  const disabled = useGetSendButtonDisabled();
  const sendDisabled = useSendButtonDisabled(value);
  const { visible, hideModal, documentId, selectedChunk, clickDocumentButton } =
    useClickDrawer();
  const handleExportWord = useCallback(() => {
    exportChatToWord({
      title: conversation.name || currentDialog.name || t('chat.chat'),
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
    <section className="flex h-full flex-col">
      <KnowledgeBaseSelector
        dialogId={currentDialog.id}
        currentKbIds={currentDialog.kb_ids ?? []}
      />
      <div className="flex justify-end px-5 pt-3">
        <Button
          type="button"
          variant="outline"
          className="h-9 gap-2 rounded-xl border-[#cfe0e8] bg-white text-[#526d7a] hover:border-[#9adbd5] hover:bg-[#edf9f8] hover:text-[#087a73]"
          onClick={handleExportWord}
          disabled={!derivedMessages?.some((message) => message.content)}
        >
          <Download className="size-4" />
          {t('chat.exportWord')}
        </Button>
      </div>
      <div className="flex min-h-0 flex-1 flex-col p-5">
        <div ref={messageContainerRef} className="flex-1 overflow-auto min-h-0">
          <div className="w-full pr-5">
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
                  showLoudspeaker={false}
                ></MessageItem>
              );
            })}
          </div>
          <div ref={scrollRef} />
        </div>
        <NextMessageInput
          disabled={disabled}
          sendDisabled={sendDisabled}
          sendLoading={sendLoading}
          value={value}
          onInputChange={handleInputChange}
          onPressEnter={handlePressEnter}
          conversationId={conversationId}
          stopOutputMessage={stopOutputMessage}
          showUploadIcon={false}
        />
      </div>
      {visible && (
        <PdfDrawer
          visible={visible}
          hideModal={hideModal}
          documentId={documentId}
          chunk={selectedChunk}
        ></PdfDrawer>
      )}
    </section>
  );
}
