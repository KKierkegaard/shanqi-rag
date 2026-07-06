import { MessageType } from '@/constants/chat';
import { IReference } from '@/interfaces/database/chat';
import { IMessage } from '@/pages/chat/interface';

export const buildAgentMessageItemReference = (
  conversation: { message: IMessage[]; reference: IReference[] },
  message: IMessage,
) => {
  const emptyReference = { doc_aggs: [], chunks: [], total: 0 };
  if (Object.prototype.hasOwnProperty.call(message, 'reference')) {
    return message.reference ?? emptyReference;
  }

  const assistantMessages = conversation.message?.filter(
    (x) => x.role === MessageType.Assistant,
  );
  const referenceIndex = assistantMessages.findIndex(
    (x) => x.id === message.id,
  );
  const reference = (conversation?.reference ?? [])[referenceIndex];

  return reference ?? emptyReference;
};
