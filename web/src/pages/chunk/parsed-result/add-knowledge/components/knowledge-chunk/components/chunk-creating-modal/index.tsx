import { ChevronDown, ChevronUp, FileText, ExternalLink } from 'lucide-react';
import DocumentPreview from '@/components/document-preview';
import EditTag from '@/components/edit-tag';
import Divider from '@/components/ui/divider';
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from '@/components/ui/form';
import {
  HoverCard,
  HoverCardContent,
  HoverCardTrigger,
} from '@/components/ui/hover-card';
import { Modal } from '@/components/ui/modal/modal';
import Space from '@/components/ui/space';
import { Switch } from '@/components/ui/switch';
import { Textarea } from '@/components/ui/textarea';
import message from '@/components/ui/message';
import { useFetchChunk } from '@/hooks/chunk-hooks';
import { getKnowledgeFilePreviewType } from '@/utils/document-util';
import api from '@/utils/api';
import { IModalProps } from '@/interfaces/common';
import { IKnowledgeFile } from '@/interfaces/database/knowledge';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { FieldValues, useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';
import './chunk-modal.less';

interface kFProps {
  doc_id: string;
  chunkId: string | undefined;
  parserId: string;
  documentInfo?: IKnowledgeFile;
  fileUrl?: string;
}

const ChunkCreatingModal: React.FC<IModalProps<any> & kFProps> = ({
  doc_id,
  chunkId,
  hideModal,
  onOk,
  loading,
  parserId,
  documentInfo,
  fileUrl,
}) => {
  const form = useForm<FieldValues>({
    defaultValues: {
      content_with_weight: '',
      tag_kwd: [],
      question_kwd: [],
      important_kwd: [],
    },
  });
  const [checked, setChecked] = useState(false);
  const [refExpanded, setRefExpanded] = useState(false);
  const { data } = useFetchChunk(chunkId);
  const { t } = useTranslation();

  const isTagParser = parserId === 'tag';

  const previewFileType = useMemo(
    () => getKnowledgeFilePreviewType(documentInfo),
    [documentInfo],
  );

  const previewUrl = useMemo(() => {
    if (!documentInfo?.id) return '';
    return `${api.get_document_file}/${documentInfo.id}`;
  }, [documentInfo?.id]);

  // 左侧原文预览，右侧编辑表单（仅编辑模式且有文档时展示）
  const resolvedPreviewUrl = fileUrl || previewUrl;
  const showPreview = Boolean(
    chunkId && documentInfo?.id && resolvedPreviewUrl && previewFileType !== 'unknown',
  );

  const openAuthenticatedPreview = useCallback(() => {
    if (!documentInfo?.id) return;
    const previewRoute =
      previewFileType === 'xlsx'
        ? api.get_document_preview_spreadsheet(documentInfo.id)
        : ['pdf', 'doc', 'docx', 'ppt', 'pptx'].includes(previewFileType)
          ? api.get_document_preview(documentInfo.id)
          : `${api.get_document_file}/${documentInfo.id}`;
    try {
      window.open(previewRoute, '_blank', 'noopener,noreferrer');
    } catch {
      message.error(t('chunk.previewOpenFailed'));
    }
  }, [documentInfo?.id, previewFileType, t]);

  const onSubmit = useCallback(
    (values: FieldValues) => {
      onOk?.({
        ...values,
        available_int: checked ? 1 : 0,
      });
    },
    [checked, onOk],
  );

  const handleOk = form.handleSubmit(onSubmit);

  const handleCheck = useCallback(() => {
    setChecked(!checked);
  }, [checked]);

  useEffect(() => {
    if (data?.code === 0) {
      const { available_int } = data.data;
      form.reset({
        ...data.data,
      });

      setChecked(available_int !== 0);
    }
  }, [data, form, chunkId]);

  return (
    <Modal
      title={`${chunkId ? t('common.edit') : t('common.create')} ${t('chunk.chunk')}`}
      open={true}
      onOk={handleOk}
      onCancel={hideModal}
      confirmLoading={loading}
      destroyOnClose
      className={showPreview ? 'chunk-modal-radix' : undefined}
    >
      <Form {...form}>
        {showPreview ? (
          /* 左右布局：左侧原文预览，右侧编辑表单 */
          <div className="chunk-modal-split">
            <div className="chunk-modal-preview">
                <DocumentPreview
                  className="min-h-[500px]"
                  fileType={previewFileType}
                  url={resolvedPreviewUrl}
                  docId={documentInfo?.id ?? doc_id}
                  highlights={[]}
                  setWidthAndHeight={() => {}}
              />
            </div>
            <div className="chunk-modal-form">{renderForm()}</div>
          </div>
        ) : (
          renderForm()
        )}
      </Form>
    </Modal>
  );

  function renderForm() {
    return (
      <div className="flex flex-col gap-4">
        {/* 仅在非左右布局时保留原文折叠区（创建模式） */}
        {chunkId && resolvedPreviewUrl && !showPreview && (
          <div className="border border-border rounded-lg overflow-hidden">
            <button
              type="button"
              onClick={() => setRefExpanded((p) => !p)}
              className={cn(
                'w-full flex items-center justify-between px-3 py-2 bg-muted/50 hover:bg-muted transition-colors text-sm text-text-secondary',
              )}
            >
              <span className="flex items-center gap-2">
                <FileText size={14} />
                <span>{t('chunk.originalReference') || '原文参考'}</span>
                <span className="text-xs text-text-tertiary">
                  {documentInfo?.name}
                </span>
              </span>
              {refExpanded ? (
                <ChevronUp size={14} />
              ) : (
                <ChevronDown size={14} />
              )}
            </button>
            {refExpanded && previewFileType !== 'unknown' && (
              <div className="border-t border-border max-h-[300px] overflow-auto">
                <DocumentPreview
                  className="min-h-[200px]"
                  fileType={previewFileType}
                  url={resolvedPreviewUrl}
                  docId={documentInfo?.id ?? doc_id}
                  highlights={[]}
                  setWidthAndHeight={() => {}}
                />
              </div>
            )}
            {refExpanded && previewFileType === 'unknown' && (
              <div className="border-t border-border px-3 py-2 text-xs text-text-tertiary">
                {t('chunk.previewUnsupported') || '暂不支持该格式预览'}
              </div>
            )}
          </div>
        )}

        <FormField
          control={form.control}
          name="content_with_weight"
          render={({ field }) => (
            <FormItem>
              <FormLabel>{t('chunk.chunk')}</FormLabel>
              <FormControl>
                <Textarea {...field} autoSize={{ minRows: 8, maxRows: 20 }} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <FormField
          control={form.control}
          name="important_kwd"
          render={({ field }) => (
            <FormItem>
              <FormLabel>{t('chunk.keyword')}</FormLabel>
              <FormControl>
                <EditTag {...field} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="question_kwd"
          render={({ field }) => (
            <FormItem>
              <FormLabel className="flex justify-start items-start">
                <div className="flex items-center gap-1">
                  <span>{t('chunk.question')}</span>
                  <HoverCard>
                    <HoverCardTrigger asChild>
                      <span className="text-xs mt-[0px] text-center scale-[90%] text-text-secondary cursor-pointer rounded-full w-[17px] h-[17px] border-text-secondary border-2">
                        ?
                      </span>
                    </HoverCardTrigger>
                    <HoverCardContent className="w-80" side="top">
                      {t('chunk.questionTip')}
                    </HoverCardContent>
                  </HoverCard>
                </div>
              </FormLabel>
              <FormControl>
                <EditTag {...field} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        {isTagParser && (
          <FormField
            control={form.control}
            name="tag_kwd"
            render={({ field }) => (
              <FormItem>
                <FormLabel>{t('knowledgeConfiguration.tagName')}</FormLabel>
                <FormControl>
                  <EditTag {...field} />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
        )}

        {chunkId && (
          <section>
            <Divider />
            <Space size={'large'}>
              <div className="flex items-center gap-2">
                {t('chunk.enabled')}
                <Switch checked={checked} onCheckedChange={handleCheck} />
              </div>
              {resolvedPreviewUrl && (
                <button
                  type="button"
                  onClick={openAuthenticatedPreview}
                  className="flex items-center gap-1 text-xs text-blue-500 hover:text-blue-600 ml-auto bg-transparent border-0 cursor-pointer p-0"
                >
                  <ExternalLink size={12} />
                  <span>{t('common.preview') || '预览'}</span>
                </button>
              )}
            </Space>
          </section>
        )}
      </div>
    );
  }
};
export default ChunkCreatingModal;
