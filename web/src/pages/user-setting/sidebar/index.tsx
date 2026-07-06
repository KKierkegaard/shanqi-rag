import { RAGFlowAvatar } from '@/components/ragflow-avatar';
import { Button } from '@/components/ui/button';
import { Domain } from '@/constants/common';
import { useLogout } from '@/hooks/login-hooks';
import { useSecondPathName } from '@/hooks/route-hook';
import { useFetchUserInfo as useFetchUserInfoBase } from '@/hooks/use-user-setting-request';
import {
  useFetchSystemVersion,
  useFetchUserRole,
} from '@/hooks/user-setting-hooks';
import { cn } from '@/lib/utils';
import { Routes } from '@/routes';
import { t } from 'i18next';
import { Box, Unplug, User, Users } from 'lucide-react';
import { useEffect } from 'react';
import { useHandleMenuClick } from './hooks';

const useFetchUserInfo = () => {
  const { data, isFetching } = useFetchUserInfoBase();
  return { data, isFetching };
};

const menuItems = [
  // { icon: Server, label: t('setting.dataSources'), key: Routes.DataSource },
  { icon: Box, label: t('setting.model'), key: Routes.Model },
  { icon: Users, label: t('setting.team'), key: Routes.Team },
  { icon: User, label: t('setting.profile'), key: Routes.Profile },
  { icon: Unplug, label: t('setting.api'), key: Routes.Api },
];

const filteredMenuItems = (is_superuser: boolean) => {
  if (is_superuser) {
    // Admin sees all menu items
    return menuItems;
  }
  // Normal users don't see model provider menu
  return menuItems.filter((item) => item.key !== Routes.Model);
};

export function SideBar() {
  const pathName = useSecondPathName();
  const { data: userInfo } = useFetchUserInfo();
  const { handleMenuClick, active } = useHandleMenuClick();
  const { version, fetchSystemVersion } = useFetchSystemVersion();
  useEffect(() => {
    if (location.host !== Domain) {
      fetchSystemVersion();
    }
  }, [fetchSystemVersion]);
  const { logout } = useLogout();

  const { is_superuser } = useFetchUserRole();

  const isTeamNavVisible = true; // All users can see team menu
  const visibleMenuItems = filteredMenuItems(is_superuser);

  return (
    <aside className="flex w-[303px] flex-col rounded-2xl border border-[#dce8ef] bg-white/86 p-5 shadow-[0_18px_54px_rgba(31,73,92,0.09)] backdrop-blur-xl">
      <div className="flex items-center gap-3 rounded-2xl border border-[#dce8ef] bg-[#f8fbfd] p-4">
        <RAGFlowAvatar
          avatar={userInfo?.avatar}
          name={userInfo?.nickname}
          isPerson
          className="size-10 rounded-xl ring-1 ring-[#dce8ef]"
        />
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-[#102a35]">
            {userInfo?.nickname || userInfo?.email}
          </p>
          <p className="truncate text-xs text-[#6b808c]">{userInfo?.email}</p>
        </div>
      </div>
      <div className="mt-4 flex-1 overflow-auto">
        {visibleMenuItems.map((item, idx) => {
          if (item.key === Routes.Team && !isTeamNavVisible) return null;
          const hoverKey = pathName === item.key;
          return (
            <div key={idx}>
              <div className="my-2">
                <Button
                  variant={hoverKey ? 'secondary' : 'ghost'}
                  className={cn(
                    'relative w-full justify-between gap-2.5 rounded-xl border border-transparent p-3 text-[#526d7a] shadow-none transition-all duration-200 hover:border-[#d7e5ec] hover:bg-[#f8fbfd] hover:text-[#102a35]',
                    {
                      'border-[#9adbd5] bg-[#edf9f8] text-[#087a73] shadow-[0_10px_28px_rgba(31,73,92,0.08)]':
                        active === item.key,
                    },
                  )}
                  onClick={handleMenuClick(item.key)}
                >
                  <section className="flex items-center gap-2.5">
                    <item.icon className="w-6 h-6" />
                    <span>{item.label}</span>
                  </section>
                </Button>
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-auto border-t border-[#dce8ef] pt-5">
        <div className="mb-5 flex items-center gap-2">
          <div className="rounded-full bg-[#edf9f8] px-3 py-1 text-xs font-medium text-[#087a73]">
            {version}
          </div>
        </div>
        <Button
          variant="ghost"
          className="w-full gap-3 rounded-xl border border-[#cfe0e8] bg-white text-[#526d7a] shadow-sm hover:border-[#9adbd5] hover:bg-[#edf9f8] hover:text-[#087a73]"
          onClick={() => {
            logout();
          }}
        >
          {t('setting.logout')}
        </Button>
      </div>
    </aside>
  );
}
