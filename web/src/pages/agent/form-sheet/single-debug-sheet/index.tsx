import CopyToClipboard from '@/components/copy-to-clipboard';
import { Sheet, SheetContent, SheetHeader } from '@/components/ui/sheet';
import { useDebugSingle, useFetchInputForm } from '@/hooks/use-agent-request';
import { IModalProps } from '@/interfaces/common';
import { cn } from '@/lib/utils';
import { get, isEmpty } from 'lodash';
import { X } from 'lucide-react';
import { useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import JsonView from 'react18-json-view';
import 'react18-json-view/src/style.css';
import DebugContent from '../../debug-content';
import { transferInputsArrayToObject } from '../../form/begin-form/use-watch-change';
import { buildBeginInputListFromObject } from '../../form/begin-form/utils';

interface IProps {
  componentId?: string;
}

const SingleDebugSheet = ({
  componentId,
  visible,
  hideModal,
}: IModalProps<any> & IProps) => {
  const { t } = useTranslation();
  const { data: inputForm, isLoading: inputFormLoading } =
    useFetchInputForm(componentId);
  const { debugSingle, data, loading } = useDebugSingle();

  const list = useMemo(() => {
    console.log('=== INPUT FORM DEBUG ===');
    console.log('inputForm:', inputForm);
    console.log('componentId:', componentId);
    console.log('inputFormLoading:', inputFormLoading);

    const result = buildBeginInputListFromObject(inputForm);
    console.log('Built list:', result);

    return result;
  }, [componentId, inputForm, inputFormLoading]);

  const onOk = useCallback(
    (nextValues: any[]) => {
      console.log('=== FRONTEND DEBUG ===');
      console.log('1. nextValues from DebugContent:', nextValues);
      console.log('2. componentId:', componentId);

      if (componentId) {
        // 将参数转换为后端期望的格式，每个值都包装在 {value: ...} 对象中
        const params = transferInputsArrayToObject(nextValues);
        console.log('3. After transferInputsArrayToObject:', params);

        const formattedParams: Record<string, { value: any }> = {};

        Object.entries(params).forEach(([key, param]: [string, any]) => {
          console.log(`4. Processing param '${key}':`, param);
          formattedParams[key] = { value: param.value };
          console.log(`5. Formatted to:`, formattedParams[key]);
        });

        console.log('6. Final params to send:', formattedParams);
        console.log('7. About to call debugSingle...');

        try {
          debugSingle({
            component_id: componentId,
            params: formattedParams,
          });
          console.log('8. debugSingle called successfully');
        } catch (error) {
          console.error('9. Error calling debugSingle:', error);
        }
      } else {
        console.log('No componentId provided');
      }
    },
    [componentId, debugSingle],
  );

  const content = JSON.stringify(data, null, 2);
  const downloadUrl =
    get(data, 'download_url') ||
    get(data, 'file_url') ||
    get(data, 'image_url');
  const resultDownloadUrl =
    typeof downloadUrl === 'string' && downloadUrl ? downloadUrl : '';

  return (
    <Sheet open={visible} modal={false}>
      <SheetContent className="top-20 p-0" closeIcon={false}>
        <SheetHeader className="py-2 px-5">
          <div className="flex justify-between ">
            {t('flow.testRun')}
            <X onClick={hideModal} className="cursor-pointer" />
          </div>
        </SheetHeader>
        <section className="overflow-y-auto pt-4 px-5">
          {inputFormLoading ? (
            <div className="flex justify-center items-center py-8">
              <div>Loading...</div>
            </div>
          ) : (
            <DebugContent
              parameters={list}
              ok={onOk}
              isNext={false}
              loading={loading}
              submitButtonDisabled={list.length === 0}
            ></DebugContent>
          )}
          {!isEmpty(data) ? (
            <div className="mt-4 space-y-3">
              {resultDownloadUrl ? (
                <div className="rounded-md border border-border-button bg-bg-card p-3">
                  <div className="mb-2 text-sm font-medium">
                    {t('flow.watermarkRemoverResult')}
                  </div>
                  <div className="flex items-center gap-2 rounded-md bg-muted p-2">
                    <span className="min-w-0 flex-1 break-all text-xs">
                      {resultDownloadUrl}
                    </span>
                    <CopyToClipboard text={resultDownloadUrl}></CopyToClipboard>
                  </div>
                </div>
              ) : null}
              <div
                className={cn('rounded-md border', {
                  [`border-state-error`]: !isEmpty(data._ERROR),
                })}
              >
                <div className="flex justify-between p-2">
                  <span>JSON</span>
                  <CopyToClipboard text={content}></CopyToClipboard>
                </div>
                <JsonView
                  src={data}
                  displaySize
                  collapseStringsAfterLength={100000000000}
                  className="w-full h-[800px] break-words overflow-auto p-2"
                  dark
                />
              </div>
            </div>
          ) : null}
        </section>
      </SheetContent>
    </Sheet>
  );
};

export default SingleDebugSheet;
