import { MessageType } from '@/constants/chat';
import { useGetFileIcon } from '@/pages/chat/hooks';

import { useSendAgentMessage } from './use-send-agent-message';

import MessageItem from '@/components/next-message-item';
import PdfDrawer from '@/components/pdf-drawer';
import { useClickDrawer } from '@/components/pdf-drawer/hooks';
import { useFetchAgent } from '@/hooks/use-agent-request';
import { useFetchUserInfo } from '@/hooks/user-setting-hooks';
import { buildMessageUuidWithRole } from '@/utils/chat';
import { memo } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams } from 'umi';
import DebugContent from '../debug-content';
import { useAwaitCompentData } from '../hooks/use-chat-logic';
import { BeginQuery } from '../interface';

function AgentChatBox({
  beginParams,
  isTaskMode: forceTaskMode,
}: {
  beginParams?: BeginQuery[];
  isTaskMode?: boolean;
}) {
  const { t } = useTranslation();
  const { data: canvasInfo, refetch } = useFetchAgent();
  const {
    scrollRef,
    messageContainerRef,
    sendLoading,
    derivedMessages,
    sendFormMessage,
    findReferenceByMessageId,
  } = useSendAgentMessage({
    refetch,
    beginParams,
    isTaskMode: forceTaskMode,
  });

  const { visible, hideModal, documentId, selectedChunk, clickDocumentButton } =
    useClickDrawer();
  useGetFileIcon();
  const { data: userInfo } = useFetchUserInfo();
  const { id: canvasId } = useParams();

  const { buildInputList, handleOk } = useAwaitCompentData({
    derivedMessages,
    sendFormMessage,
    canvasId: canvasId as string,
  });

  return (
    <>
      <section className="flex flex-1 flex-col px-5 min-h-0 pb-4">
        <div className="flex-1 overflow-auto" ref={messageContainerRef}>
          <div>
            {derivedMessages?.map((message, i) => {
              const isLatestAssistant =
                message.role === MessageType.Assistant &&
                derivedMessages.length - 1 === i;
              return (
                <MessageItem
                  loading={sendLoading && isLatestAssistant}
                  key={buildMessageUuidWithRole(message)}
                  nickname={userInfo.nickname}
                  avatar={userInfo.avatar}
                  avatarDialog={canvasInfo.avatar}
                  item={message}
                  reference={findReferenceByMessageId(message.id)}
                  clickDocumentButton={clickDocumentButton}
                  index={i}
                  showLikeButton={false}
                  sendLoading={sendLoading && isLatestAssistant}
                >
                  {isLatestAssistant && (
                    <DebugContent
                      parameters={buildInputList(message)}
                      message={message}
                      ok={handleOk(message)}
                      isNext={false}
                      btnText={t('common.submit')}
                    ></DebugContent>
                  )}
                  {message.role === MessageType.Assistant &&
                    !isLatestAssistant && (
                      <div>
                        <div>{message?.data?.tips}</div>

                        <div>
                          {buildInputList(message)?.map((item) => item.value)}
                        </div>
                      </div>
                    )}
                </MessageItem>
              );
            })}
          </div>
          <div ref={scrollRef} />
        </div>
      </section>
      <PdfDrawer
        visible={visible}
        hideModal={hideModal}
        documentId={documentId}
        chunk={selectedChunk}
      ></PdfDrawer>
    </>
  );
}

export default memo(AgentChatBox);
