import EditTag from '@/components/edit-tag';
import Divider from '@/components/ui/divider';
import {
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
import { useFetchChunk, useFetchNextChunkList } from '@/hooks/chunk-hooks';
import { IModalProps } from '@/interfaces/common';
import { Trash2 } from 'lucide-react';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { FieldValues, FormProvider, useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useDeleteChunkByIds } from '../../hooks';
import {
  transformTagFeaturesArrayToObject,
  transformTagFeaturesObjectToArray,
} from '../../utils';
import { TagFeatureItem } from './tag-feature-item';
import DocumentPreview from '@/components/document-preview';
import { IHighlight } from 'react-pdf-highlighter';
import {
  buildChunkHighlights,
  getKnowledgeFilePreviewType,
} from '@/utils/document-util';
import api from '@/utils/api';
import './chunk-modal.less';

interface kFProps {
  doc_id: string;
  chunkId: string | undefined;
  parserId: string;
}

const ChunkCreatingModal: React.FC<IModalProps<any> & kFProps> = ({
  doc_id,
  chunkId,
  hideModal,
  onOk,
  loading,
  parserId,
}) => {
  const form = useForm<FieldValues>({
    defaultValues: {
      content_with_weight: '',
      tag_kwd: [],
      question_kwd: [],
      important_kwd: [],
      tag_feas: [],
    },
  });
  const [checked, setChecked] = useState(false);
  const { removeChunk } = useDeleteChunkByIds();
  const { data } = useFetchChunk(chunkId);
  const { t } = useTranslation();

  const { data: chunkListData } = useFetchNextChunkList();
  const documentInfo = chunkListData?.documentInfo;
  const isPdf = documentInfo?.type === 'pdf';

  // Build document source URL from documentInfo so the preview component can choose
  // the right renderer for office/image/text files.
  const fileUrl = useMemo(() => {
    if (!documentInfo?.id) return '';
    return `${api.get_document_file}/${documentInfo.id}`;
  }, [documentInfo?.id]);

  const [highlights, setHighlights] = useState<IHighlight[]>([]);
  const [previewSize, setPreviewSize] = useState({ width: 849, height: 1200 });

  const isTagParser = parserId === 'tag';
  const onSubmit = useCallback(
    (values: FieldValues) => {
      onOk?.({
        ...values,
        tag_feas: transformTagFeaturesArrayToObject(values.tag_feas),
        available_int: checked ? 1 : 0,
      });
    },
    [checked, onOk],
  );

  const handleOk = form.handleSubmit(onSubmit);

  const handleRemove = useCallback(() => {
    if (chunkId) {
      return removeChunk([chunkId], doc_id);
    }
  }, [chunkId, doc_id, removeChunk]);

  const handleCheck = useCallback(() => {
    setChecked(!checked);
  }, [checked]);

  useEffect(() => {
    if (data?.code === 0) {
      const { available_int, tag_feas, positions } = data.data;
      form.reset({
        ...data.data,
        tag_feas: transformTagFeaturesObjectToArray(tag_feas),
      });

      setChecked(available_int !== 0);

      if (isPdf && positions && Array.isArray(positions) && positions.length > 0) {
        const newHighlights = buildChunkHighlights(data.data as any, previewSize);
        setHighlights(newHighlights);
      } else {
        setHighlights([]);
      }
    }
  }, [data, form, chunkId, isPdf, previewSize]);

  const fileType = useMemo(
    () => getKnowledgeFilePreviewType(documentInfo),
    [documentInfo],
  );

  const handleSetWidthAndHeight = useCallback((width: number, height: number) => {
    setPreviewSize({ width, height });
  }, []);

  const showPreview = Boolean(fileUrl && fileType && fileType !== 'unknown');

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
      {showPreview ? (
        <div className="chunk-modal-split">
          <div className="chunk-modal-preview">
            <DocumentPreview
              fileType={fileType}
              url={fileUrl}
              docId={documentInfo?.id}
              highlights={highlights}
              setWidthAndHeight={handleSetWidthAndHeight}
            />
          </div>
          <div className="chunk-modal-form">{renderForm()}</div>
        </div>
      ) : (
        renderForm()
      )}
    </Modal>
  );

  function renderForm() {
    return (
      <div className="flex flex-col gap-4">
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
                <div className="flex items-center gap-0">
                  <span>{t('chunk.question')}</span>
                  <HoverCard>
                    <HoverCardTrigger asChild>
                      <span className="text-xs mt-[-3px] text-center scale-[90%] font-thin text-primary cursor-pointer rounded-full w-[16px] h-[16px] border-muted-foreground/50 border">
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

        {!isTagParser && (
          <FormProvider {...form}>
            <TagFeatureItem />
          </FormProvider>
        )}

        {chunkId && (
          <section>
            <Divider />
            <Space size={'large'}>
              <div className="flex items-center gap-2">
                {t('chunk.enabled')}
                <Switch checked={checked} onCheckedChange={handleCheck} />
              </div>
              <div className="flex items-center gap-1" onClick={handleRemove}>
                <Trash2 size={16} /> {t('common.delete')}
              </div>
            </Space>
          </section>
        )}
      </div>
    );
  }
};
export default ChunkCreatingModal;
