import { DocumentParserType } from '@/constants/knowledge';
import { useTranslate } from '@/hooks/common-hooks';
import { useFetchKnowledgeList } from '@/hooks/knowledge-hooks';
import { IKnowledge } from '@/interfaces/database/knowledge';
import { useBuildQueryVariableOptions } from '@/pages/agent/hooks/use-get-begin-query';
import { UserOutlined } from '@ant-design/icons';
import { Avatar as AntAvatar, Form, Select, Space } from 'antd';
import { toLower } from 'lodash';
import { useMemo } from 'react';
import { useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { RAGFlowAvatar } from './ragflow-avatar';
import { FormControl, FormField, FormItem, FormLabel } from './ui/form';
import { MultiSelect } from './ui/multi-select';

interface KnowledgeBaseItemProps {
  label?: string;
  tooltipText?: string;
  name?: string;
  required?: boolean;
  onChange?(): void;
}

const getKnowledgeBaseOwnerAccount = (knowledgeBase: IKnowledge) =>
  knowledgeBase.owner_email || knowledgeBase.nickname || knowledgeBase.created_by;

const getKnowledgeBasePermissionLabel = (
  permission: string | undefined,
  t: (key: string) => string,
) => {
  if (permission === 'public') {
    return t('admin.permissionPublic');
  }
  if (permission === 'team') {
    return t('admin.permissionTeam');
  }

  return t('admin.permissionPrivate');
};

const buildKnowledgeBaseNameCountMap = (knowledgeList: IKnowledge[]) =>
  knowledgeList.reduce<Record<string, number>>((acc, knowledgeBase) => {
    acc[knowledgeBase.name] = (acc[knowledgeBase.name] || 0) + 1;
    return acc;
  }, {});

export const buildKnowledgeBaseOption = (
  knowledgeBase: IKnowledge,
  duplicatedNameMap: Record<string, number>,
  t: (key: string) => string,
) => {
  const ownerAccount = getKnowledgeBaseOwnerAccount(knowledgeBase);
  const showOwnerAccount =
    duplicatedNameMap[knowledgeBase.name] > 1 || knowledgeBase.permission !== 'me';
  const label = showOwnerAccount && ownerAccount
    ? `${knowledgeBase.name} (${ownerAccount})`
    : knowledgeBase.name;

  return {
    label,
    suffix: (
      <span className="ml-2 inline-flex items-center gap-2 text-xs text-text-secondary">
        <span className="whitespace-nowrap rounded-md border border-border-button bg-bg-card px-2 py-0.5">
          {getKnowledgeBasePermissionLabel(knowledgeBase.permission, t)}
        </span>
        {knowledgeBase.embd_id && (
          <span className="whitespace-nowrap rounded-md border border-border-button bg-bg-card px-2 py-0.5">
            {knowledgeBase.embd_id}
          </span>
        )}
      </span>
    ),
  };
};

const KnowledgeBaseItem = ({
  label,
  tooltipText,
  name,
  required = true,
  onChange,
}: KnowledgeBaseItemProps) => {
  const { t: chatT } = useTranslate('chat');
  const { t } = useTranslation();

  const { list: knowledgeList } = useFetchKnowledgeList(true);

  const filteredKnowledgeList = knowledgeList.filter(
    (x) => x.parser_id !== DocumentParserType.Tag,
  );

  const duplicatedNameMap = useMemo(
    () => buildKnowledgeBaseNameCountMap(filteredKnowledgeList),
    [filteredKnowledgeList],
  );

  const knowledgeOptions = filteredKnowledgeList.map((x) => {
    const option = buildKnowledgeBaseOption(x, duplicatedNameMap, t);

    return {
      label: (
        <Space>
          <AntAvatar size={20} icon={<UserOutlined />} src={x.avatar} />
          <span>{option.label}</span>
          {option.suffix}
        </Space>
      ),
      value: x.id,
    };
  });

  return (
    <Form.Item
      label={label || chatT('knowledgeBases')}
      name={name || 'kb_ids'}
      tooltip={tooltipText || chatT('knowledgeBasesTip')}
      rules={[
        {
          required,
          message: chatT('knowledgeBasesMessage'),
          type: 'array',
        },
      ]}
    >
      <Select
        mode="multiple"
        options={knowledgeOptions}
        placeholder={chatT('knowledgeBasesMessage')}
        onChange={onChange}
      ></Select>
    </Form.Item>
  );
};

export default KnowledgeBaseItem;

function buildQueryVariableOptionsByShowVariable(showVariable?: boolean) {
  return showVariable ? useBuildQueryVariableOptions : () => [];
}

export function KnowledgeBaseFormField({
  showVariable = false,
}: {
  showVariable?: boolean;
}) {
  const form = useFormContext();
  const { t } = useTranslation();

  const { list: knowledgeList } = useFetchKnowledgeList(true);

  const filteredKnowledgeList = knowledgeList.filter(
    (x) => x.parser_id !== DocumentParserType.Tag,
  );

  const duplicatedNameMap = useMemo(
    () => buildKnowledgeBaseNameCountMap(filteredKnowledgeList),
    [filteredKnowledgeList],
  );

  const nextOptions = buildQueryVariableOptionsByShowVariable(showVariable)();

  const knowledgeOptions = filteredKnowledgeList.map((x) => {
    const option = buildKnowledgeBaseOption(x, duplicatedNameMap, t);

    return {
      label: option.label,
      value: x.id,
      suffix: option.suffix,
      icon: () => (
        <RAGFlowAvatar className="size-4 mr-2" avatar={x.avatar} name={x.name} />
      ),
    };
  });

  const options = useMemo(() => {
    if (showVariable) {
      return [
        {
          label: t('knowledgeDetails.dataset'),
          options: knowledgeOptions,
        },
        ...nextOptions.map((x) => {
          return {
            ...x,
            options: x.options
              .filter((y) => toLower(y.type).includes('string'))
              .map((x) => ({
                ...x,
                icon: () => (
                  <RAGFlowAvatar
                    className="size-4 mr-2"
                    avatar={x.label}
                    name={x.label}
                  />
                ),
              })),
          };
        }),
      ];
    }

    return knowledgeOptions;
  }, [knowledgeOptions, nextOptions, showVariable, t]);

  return (
    <FormField
      control={form.control}
      name="kb_ids"
      render={({ field }) => (
        <FormItem>
          <FormLabel tooltip={t('chat.knowledgeBasesTip')}>
            {t('chat.knowledgeBases')}
          </FormLabel>
          <FormControl>
            <MultiSelect
              options={options}
              onValueChange={field.onChange}
              placeholder={t('chat.knowledgeBasesMessage')}
              variant="inverted"
              maxCount={100}
              defaultValue={field.value}
              {...field}
            />
          </FormControl>
        </FormItem>
      )}
    />
  );
}
