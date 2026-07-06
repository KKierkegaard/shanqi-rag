import { useTranslate } from '@/hooks/common-hooks';
import { IModalProps } from '@/interfaces/common';
import { InboxOutlined } from '@ant-design/icons';
import {
  Checkbox,
  Flex,
  message,
  Modal,
  Progress,
  Segmented,
  Tabs,
  TabsProps,
  Upload,
  UploadFile,
  UploadProps,
} from 'antd';
import { Dispatch, SetStateAction, useEffect, useRef, useState } from 'react';

import styles from './index.less';

const { Dragger } = Upload;
const MAX_UPLOAD_FILE_COUNT = 20;
const uploadCountMessageKey = 'file-upload-count-limit';

const FileUpload = ({
  directory,
  fileList,
  setFileList,
  uploadProgress,
  uploadedCount,
}: {
  directory: boolean;
  fileList: UploadFile[];
  setFileList: Dispatch<SetStateAction<UploadFile[]>>;
  uploadProgress?: number;
  uploadedCount?: number;
}) => {
  const { t } = useTranslate('fileManager');
  const selectedCountRef = useRef(fileList.length);
  const selectedCount = fileList.length;
  const resolvedUploadedCount =
    uploadedCount ?? fileList.filter((file) => file.status === 'done').length;
  const failedCount = fileList.filter((file) => file.status === 'error').length;
  const shouldShowUploadedCount =
    resolvedUploadedCount > 0 ||
    failedCount > 0 ||
    fileList.some((file) => file.status === 'uploading') ||
    uploadProgress === 100;

  useEffect(() => {
    selectedCountRef.current = fileList.length;
  }, [fileList.length]);

  const props: UploadProps = {
    multiple: true,
    onRemove: (file) => {
      const index = fileList.indexOf(file);
      const newFileList = fileList.slice();
      newFileList.splice(index, 1);
      setFileList(newFileList);
    },
    beforeUpload: (file: UploadFile) => {
      if (selectedCountRef.current >= MAX_UPLOAD_FILE_COUNT) {
        message.warning({
          key: uploadCountMessageKey,
          content: t('uploadCountExceeded', {
            max: MAX_UPLOAD_FILE_COUNT,
            defaultValue: `You can upload up to ${MAX_UPLOAD_FILE_COUNT} files at a time`,
          }),
        });
        return Upload.LIST_IGNORE;
      }

      selectedCountRef.current += 1;
      setFileList((pre) => {
        if (pre.length >= MAX_UPLOAD_FILE_COUNT) {
          return pre;
        }

        return [...pre, file];
      });

      return false;
    },
    directory,
    fileList,
    progress: {
      strokeWidth: 2,
    },
  };

  return (
    <>
      <Progress percent={uploadProgress} showInfo={false} />
      <div className={styles.uploadCount}>
        <span>
          {t('selectedFileCount', {
            count: selectedCount,
            max: MAX_UPLOAD_FILE_COUNT,
            defaultValue: `Selected ${selectedCount}/${MAX_UPLOAD_FILE_COUNT} files`,
          })}
        </span>
        {shouldShowUploadedCount && (
          <span>
            {t('uploadedFileCount', {
              count: resolvedUploadedCount,
              total: selectedCount,
              defaultValue: `Uploaded ${resolvedUploadedCount}/${selectedCount} files`,
            })}
          </span>
        )}
      </div>
      <Dragger {...props} className={styles.uploader}>
        <p className="ant-upload-drag-icon">
          <InboxOutlined />
        </p>
        <p className="ant-upload-text">{t('uploadTitle')}</p>
        <p className="ant-upload-hint">{t('uploadDescription')}</p>
        {false && <p className={styles.uploadLimit}>{t('uploadLimit')}</p>}
      </Dragger>
    </>
  );
};

interface IFileUploadModalProps
  extends IModalProps<
    { parseOnCreation: boolean; directoryFileList: UploadFile[] } | UploadFile[]
  > {
  uploadFileList?: UploadFile[];
  setUploadFileList?: Dispatch<SetStateAction<UploadFile[]>>;
  uploadProgress?: number;
  setUploadProgress?: Dispatch<SetStateAction<number>>;
  uploadedCount?: number;
}

const FileUploadModal = ({
  visible,
  hideModal,
  loading,
  onOk: onFileUploadOk,
  uploadFileList: fileList,
  setUploadFileList: setFileList,
  uploadProgress,
  setUploadProgress,
  uploadedCount,
}: IFileUploadModalProps) => {
  const { t } = useTranslate('fileManager');
  const [value, setValue] = useState<string | number>('local');
  const [parseOnCreation, setParseOnCreation] = useState(false);
  const [currentFileList, setCurrentFileList] = useState<UploadFile[]>([]);
  const [directoryFileList, setDirectoryFileList] = useState<UploadFile[]>([]);

  const clearFileList = () => {
    if (setFileList) {
      setFileList([]);
      setUploadProgress?.(0);
    } else {
      setCurrentFileList([]);
    }
    setDirectoryFileList([]);
  };

  const onOk = async () => {
    if (uploadProgress === 100) {
      hideModal?.();
      return;
    }

    const ret = await onFileUploadOk?.(
      fileList
        ? {
            parseOnCreation,
            directoryFileList,
          }
        : [...currentFileList, ...directoryFileList],
    );
    return ret;
  };

  const afterClose = () => {
    clearFileList();
  };

  const items: TabsProps['items'] = [
    {
      key: '1',
      label: t('file'),
      children: (
        <FileUpload
          directory={false}
          fileList={fileList ? fileList : currentFileList}
          setFileList={setFileList ? setFileList : setCurrentFileList}
          uploadProgress={uploadProgress}
          uploadedCount={uploadedCount}
        ></FileUpload>
      ),
    },
    {
      key: '2',
      label: t('directory'),
      children: (
        <FileUpload
          directory
          fileList={directoryFileList}
          setFileList={setDirectoryFileList}
          uploadProgress={uploadProgress}
        ></FileUpload>
      ),
    },
  ];

  return (
    <>
      <Modal
        title={t('uploadFile')}
        open={visible}
        onOk={onOk}
        onCancel={hideModal}
        confirmLoading={loading}
        afterClose={afterClose}
      >
        <Flex gap={'large'} vertical>
          <Segmented
            options={[
              { label: t('local'), value: 'local' },
              { label: t('s3'), value: 's3' },
            ]}
            block
            value={value}
            onChange={setValue}
          />
          {value === 'local' ? (
            <>
              <Checkbox
                checked={parseOnCreation}
                onChange={(e) => setParseOnCreation(e.target.checked)}
              >
                {t('parseOnCreation')}
              </Checkbox>
              <Tabs defaultActiveKey="1" items={items} />
            </>
          ) : (
            t('comingSoon', { keyPrefix: 'common' })
          )}
        </Flex>
      </Modal>
    </>
  );
};

export default FileUploadModal;
