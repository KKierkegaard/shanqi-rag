import { Outlet } from 'umi';
import { SideBar } from './sidebar';

import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from '@/components/ui/breadcrumb';
import { useNavigatePage } from '@/hooks/logic-hooks/navigate-hooks';
import { cn } from '@/lib/utils';
import { House } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import styles from './index.less';

const UserSetting = () => {
  const { t } = useTranslation();
  const { navigateToHome } = useNavigatePage();

  return (
    <section className="relative flex h-full flex-col overflow-hidden bg-[radial-gradient(circle_at_8%_4%,rgba(0,190,180,0.13),transparent_28%),radial-gradient(circle_at_96%_10%,rgba(75,141,255,0.12),transparent_30%),linear-gradient(180deg,#f4f9fc_0%,#edf5f9_48%,#f8fbfd_100%)] px-5 pb-6">
      <header className="relative z-10 my-5 flex items-center justify-between rounded-2xl border border-[#dce8ef] bg-white/88 px-5 py-4 shadow-[0_14px_42px_rgba(31,73,92,0.08)] backdrop-blur-xl">
        <Breadcrumb className="min-w-0">
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbLink
                className="cursor-pointer text-[#5f7280] hover:text-[#087a73]"
                onClick={navigateToHome}
              >
                <House className="size-4" />
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator className="text-[#9aaeb8]" />
            <BreadcrumbItem>
              <BreadcrumbPage className="font-medium text-[#102a35]">
                {t('setting.profile')}
              </BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
      </header>
      <div
        className={cn(
          styles.settingWrapper,
          'relative z-10 flex min-h-0 flex-1 gap-5 overflow-hidden',
        )}
      >
        <SideBar></SideBar>
        <div
          className={cn(
            styles.outletWrapper,
            'flex flex-1 rounded-2xl border border-[#dce8ef] bg-white/88 shadow-[0_22px_70px_rgba(31,73,92,0.10)] backdrop-blur-xl',
          )}
        >
          <Outlet></Outlet>
        </div>
      </div>
    </section>
  );
};

export default UserSetting;
