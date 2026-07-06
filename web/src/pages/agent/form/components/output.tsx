import { RAGFlowFormItem } from '@/components/ragflow-form';
import { Input } from '@/components/ui/input';
import { t } from 'i18next';
import { PropsWithChildren } from 'react';
import { z } from 'zod';

export type OutputType = {
  title: string;
  type?: string;
};

type OutputProps = {
  list: Array<OutputType>;
  isFormRequired?: boolean;
} & PropsWithChildren;

export function transferOutputs(outputs: Record<string, any>) {
  return Object.entries(outputs).map(([key, value]) => ({
    title: key,
    type: value?.type,
  }));
}

export const OutputSchema = {
  outputs: z.record(z.any()),
};

const OutputTitleMap: Record<string, string> = {
  category_name: '分类结果',
  content: '内容',
  detailed_process: '计算过程',
  download_url: '下载地址',
  file_url: '文件地址',
  final_answer: '最终答案',
  formalized_content: '检索内容',
  headers: '响应头',
  image_url: '图片地址',
  json: 'JSON 数据',
  keywords: '关键词',
  markdown_content: 'Markdown 内容',
  ok: '是否成功',
  response: '响应内容',
  result: '结果',
  rewritten_query: '优化后问题',
  status_code: '状态码',
};

const OutputTypeMap: Record<string, string> = {
  string: '文本',
  number: '数字',
  integer: '整数',
  boolean: '布尔值',
  json: 'JSON',
  Object: '对象',
  'Array<Object>': '对象数组',
  'Array<string>': '文本数组',
  'Array<number>': '数字数组',
  'Array<boolean>': '布尔值数组',
};

function getOutputTitle(title: string) {
  return OutputTitleMap[title] || title;
}

function getOutputType(type?: string) {
  if (!type) {
    return '';
  }
  return OutputTypeMap[type] || type;
}

export function Output({
  list,
  isFormRequired = false,
  children,
}: OutputProps) {
  return (
    <section className="space-y-2">
      <div className="text-sm flex items-center justify-between">
        {t('flow.output')} <span>{children}</span>
      </div>
      <ul>
        {list.map((x, idx) => (
          <li
            key={idx}
            className="bg-background-highlight text-accent-primary rounded-sm px-2 py-1"
          >
            {getOutputTitle(x.title)}:{' '}
            <span className="text-text-secondary">{getOutputType(x.type)}</span>
          </li>
        ))}
      </ul>
      {isFormRequired && (
        <RAGFlowFormItem name="outputs" className="hidden">
          <Input></Input>
        </RAGFlowFormItem>
      )}
    </section>
  );
}
