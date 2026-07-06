import { translationTable } from '@/locales/config';
import TranslationTable from './translation-table';

function UserSettingLocale() {
  return (
    <TranslationTable
      data={translationTable}
      languages={[
        'English',
        'zh',
        'zh-TRADITIONAL',
      ]}
    />
  );
}

export default UserSettingLocale;
