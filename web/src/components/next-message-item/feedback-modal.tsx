import { Form, Input, Modal } from 'antd';

import { IModalProps } from '@/interfaces/common';
import { IFeedbackRequestBody } from '@/interfaces/request/chat';
import { useCallback } from 'react';
import { useTranslation } from 'react-i18next';

type FieldType = {
  feedback?: string;
};

const FeedbackModal = ({
  visible,
  hideModal,
  onOk,
  loading,
}: IModalProps<IFeedbackRequestBody>) => {
  const { t } = useTranslation();
  const [form] = Form.useForm();

  const handleOk = useCallback(async () => {
    const ret = await form.validateFields();
    return onOk?.({ thumbup: false, feedback: ret.feedback });
  }, [onOk, form]);

  return (
    <Modal
      title={t('common.feedback')}
      open={visible}
      onOk={handleOk}
      onCancel={hideModal}
      confirmLoading={loading}
    >
      <Form
        name="basic"
        labelCol={{ span: 0 }}
        wrapperCol={{ span: 24 }}
        style={{ maxWidth: 600 }}
        autoComplete="off"
        form={form}
      >
        <Form.Item<FieldType>
          name="feedback"
          rules={[{ required: true, message: t('common.feedbackPlaceholder') }]}
        >
          <Input.TextArea rows={8} placeholder={t('common.feedbackPlaceholder')} />
        </Form.Item>
      </Form>
    </Modal>
  );
};

export default FeedbackModal;
