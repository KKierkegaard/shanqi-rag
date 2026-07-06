import { RAGFlowFormItem } from '@/components/ragflow-form';
import { useTranslation } from 'react-i18next';

export function PermissionFormField() {
  const { t } = useTranslation();

  return (
    <RAGFlowFormItem
      name="permission"
      label={t('knowledgeConfiguration.permissions')}
      horizontal
    >
      {(field) => (
        <div className="w-3/4 text-sm text-text-primary">
          {t(
            `knowledgeConfiguration.${field.value === 'public' ? 'public' : 'team'}`,
          )}
        </div>
      )}
    </RAGFlowFormItem>
  );
}
