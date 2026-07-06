import DocumentPreview from '@/components/document-preview';
import EditTag from '@/components/edit-tag';
import { useFetchChunk } from '@/hooks/chunk-hooks';
import { IModalProps } from '@/interfaces/common';
import { IChunk, IKnowledgeFile } from '@/interfaces/database/knowledge';
import { getKnowledgeFilePreviewType } from '@/utils/document-util';
import api from '@/utils/api';
import { DeleteOutlined } from '@ant-design/icons';
import { Divider, Form, Input, Modal, Space, Switch } from 'antd';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useDeleteChunkByIds } from '../../hooks';
import './chunk-modal.less';

type FieldType = Pick<
  IChunk,
  'content_with_weight' | 'tag_kwd' | 'question_kwd' | 'important_kwd'
>;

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
  const [form] = Form.useForm();
  const [checked, setChecked] = useState(false);
  const { removeChunk } = useDeleteChunkByIds();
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

  const resolvedPreviewUrl = fileUrl || previewUrl;

  // 左侧原文预览，右侧编辑表单（仅编辑模式且有文档时展示）
  const showPreview = Boolean(
    chunkId && documentInfo?.id && resolvedPreviewUrl && previewFileType !== 'unknown',
  );

  const handleOk = useCallback(async () => {
    try {
      const values = await form.validateFields();
      console.log('🚀 ~ handleOk ~ values:', values);

      onOk?.({
        ...values,
        available_int: checked ? 1 : 0, // available_int
      });
    } catch (errorInfo) {
      console.log('Failed:', errorInfo);
    }
  }, [checked, form, onOk]);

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
      const { available_int } = data.data;
      form.setFieldsValue({
        ...(data.data || {}),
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
      okButtonProps={{ loading }}
      destroyOnClose
      width={showPreview ? 1100 : undefined}
      wrapClassName={showPreview ? 'chunk-modal-wrap' : undefined}
    >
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
    </Modal>
  );

  function renderForm() {
    return (
      <>
        <Form form={form} autoComplete="off" layout={'vertical'}>
          <Form.Item<FieldType>
            label={t('chunk.chunk')}
            name="content_with_weight"
            rules={[{ required: true, message: t('chunk.chunkMessage') }]}
          >
            <Input.TextArea autoSize={{ minRows: 8, maxRows: 20 }} />
          </Form.Item>

          <Form.Item<FieldType> label={t('chunk.keyword')} name="important_kwd">
            <EditTag></EditTag>
          </Form.Item>
          <Form.Item<FieldType>
            label={t('chunk.question')}
            name="question_kwd"
            tooltip={t('chunk.questionTip')}
          >
            <EditTag></EditTag>
          </Form.Item>
          {isTagParser && (
            <Form.Item<FieldType>
              label={t('knowledgeConfiguration.tagName')}
              name="tag_kwd"
            >
              <EditTag></EditTag>
            </Form.Item>
          )}

        </Form>

        {chunkId && (
          <section>
            <Divider></Divider>
            <Space size={'large'}>
              <Switch
                checkedChildren={t('chunk.enabled')}
                unCheckedChildren={t('chunk.disabled')}
                onChange={handleCheck}
                checked={checked}
              />

              <span onClick={handleRemove}>
                <DeleteOutlined /> {t('common.delete')}
              </span>
            </Space>
          </section>
        )}
      </>
    );
  }
};
export default ChunkCreatingModal;
