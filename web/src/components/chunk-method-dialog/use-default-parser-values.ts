import { IParserConfig } from '@/interfaces/database/document';
import { useCallback, useMemo } from 'react';
import { ParseDocumentType } from '../layout-recognize-form-field';
import { DEFAULT_GRAPH_RAG_CONFIG, normalizeGraphRagConfig } from '../parse-configuration/graphrag-defaults';

export function useDefaultParserValues() {
  const defaultParserValues = useMemo(() => {
    const defaultParserValues = {
      task_page_size: 12,
      layout_recognize: ParseDocumentType.MinerU,
      chunk_token_num: 2000,
      delimiter: '\n',
      overlapped_percent: 10,
      auto_keywords: 5,
      auto_questions: 5,
      html4excel: false,
      toc_extraction: false,
      // raptor: {
      //   use_raptor: false,
      //   prompt: t('knowledgeConfiguration.promptText'),
      //   max_token: 256,
      //   threshold: 0.1,
      //   max_cluster: 64,
      //   random_seed: 0,
      // },
      graphrag: DEFAULT_GRAPH_RAG_CONFIG,
      entity_types: [],
      pages: [],
    };

    return defaultParserValues;
  }, []);

  return defaultParserValues;
}

export function useFillDefaultValueOnMount() {
  const defaultParserValues = useDefaultParserValues();

  const fillDefaultValue = useCallback(
    (parserConfig: IParserConfig) => {
      return Object.entries(defaultParserValues).reduce<Record<string, any>>(
        (pre, [key, value]) => {
          if (key in parserConfig) {
            pre[key] =
              key === 'graphrag'
                ? normalizeGraphRagConfig(
                    parserConfig[key as keyof IParserConfig] as Record<
                      string,
                      any
                    >,
                  )
                : parserConfig[key as keyof IParserConfig];
          } else {
            pre[key] = value;
          }
          return pre;
        },
        {},
      );
    },
    [defaultParserValues],
  );

  return fillDefaultValue;
}
