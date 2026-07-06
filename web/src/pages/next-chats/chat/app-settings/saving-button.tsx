import { ButtonLoading } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { useTranslation } from 'react-i18next';

type SaveButtonProps = {
  loading: boolean;
  className?: string;
};

export function SavingButton({ loading, className }: SaveButtonProps) {
  const { t } = useTranslation();

  return (
    <ButtonLoading
      type="submit"
      loading={loading}
      className={cn(
        'rounded-xl bg-[#126e78] text-white shadow-[0_10px_24px_rgba(18,110,120,0.24)] hover:bg-[#0f7f86]',
        className,
      )}
    >
      {t('common.save')}
    </ButtonLoading>
  );
}
