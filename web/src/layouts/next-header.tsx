import { RAGFlowAvatar } from '@/components/ragflow-avatar';
import { Segmented, SegmentedValue } from '@/components/ui/segmented';
import { useNavigatePage } from '@/hooks/logic-hooks/navigate-hooks';
import { useNavigateWithFromState } from '@/hooks/route-hook';
import {
  useFetchUserInfo,
  useIsKnowledgeManager,
} from '@/hooks/user-setting-hooks';
import { Routes } from '@/routes';
import { Cpu, FileText, House, Library, MessageSquareText } from 'lucide-react';
import { useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation } from 'umi';
import { BellButton } from './bell-button';

export function Header() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const navigate = useNavigateWithFromState();
  const { navigateToOldProfile } = useNavigatePage();

  const {
    data: { avatar, nickname },
  } = useFetchUserInfo();

  const { canAccessKnowledgeModule: isManager } = useIsKnowledgeManager();

  const tagsData = useMemo(() => {
    const items = [{ path: Routes.Root, name: t('header.Root'), icon: House }];

    if (isManager) {
      items.push({
        path: Routes.Datasets,
        name: t('header.dataset'),
        icon: Library,
      });
    }

    items.push({
      path: Routes.Chats,
      name: t('header.chat'),
      icon: MessageSquareText,
    });
    items.push({ path: Routes.Agents, name: t('header.flow'), icon: Cpu });
    items.push({
      path: Routes.DocGen,
      name: t('header.docGen'),
      icon: FileText,
    });

    return items;
  }, [t, isManager]);

  const options = useMemo(() => {
    return tagsData.map((tag) => {
      const HeaderIcon = tag.icon;

      return {
        label:
          tag.path === Routes.Root ? (
            <HeaderIcon className="size-6" />
          ) : (
            <span>{tag.name}</span>
          ),
        value: tag.path,
      };
    });
  }, [tagsData]);

  // const currentPath = useMemo(() => {
  //   return (
  //     tagsData.find((x) => pathname.startsWith(x.path))?.path || Routes.Root
  //   );
  // }, [pathname, tagsData]);

  const handleChange = (path: SegmentedValue) => {
    navigate(path as Routes);
  };

  const handleLogoClick = useCallback(() => {
    navigate(Routes.Root);
  }, [navigate]);

  return (
    <section className="sticky top-0 z-30 flex items-center justify-between gap-5 border-b border-[#dce8ef] bg-white/86 px-5 py-4 shadow-[0_10px_30px_rgba(31,73,92,0.06)] backdrop-blur-xl sm:px-8 lg:px-10">
      <div className="flex shrink-0 items-center gap-3">
        <img
          src={'/logo.svg'}
          alt="logo"
          className="size-10 cursor-pointer rounded-xl"
          onClick={handleLogoClick}
        />
        <div className="hidden xl:block">
          <div className="text-sm font-semibold leading-5 text-[#102a35]">
            陕汽研发智能交互系统
          </div>
          <div className="text-xs text-[#6b808c]">智能协同工作台</div>
        </div>
      </div>
      <div className="min-w-0 flex-1 overflow-x-auto">
        <Segmented
          rounded="xxxl"
          sizeType="xl"
          buttonSize="xl"
          options={options}
          value={pathname}
          onChange={handleChange}
          activeClassName="text-white bg-[#126e78] border-b-[#00BEB4] border-b-2 shadow-[0_10px_28px_rgba(18,110,120,0.22)]"
          itemClassName="text-[#425f6c] hover:text-[#102a35]"
          className="mx-auto w-max border border-[#d7e5ec] bg-[#f4f8fb] p-1 shadow-inner"
        ></Segmented>
      </div>
      <div className="flex shrink-0 items-center gap-3 text-[#526d7a]">
        <BellButton></BellButton>
        <div className="relative">
          <RAGFlowAvatar
            name={nickname}
            avatar={avatar}
            isPerson
            className="size-8 cursor-pointer"
            onClick={navigateToOldProfile}
          ></RAGFlowAvatar>
          {/* Temporarily hidden */}
          {/* <Badge className="h-5 w-8 absolute font-normal p-0 justify-center -right-8 -top-2 text-bg-base bg-gradient-to-l from-[#42D7E7] to-[#478AF5]">
            Pro
          </Badge> */}
        </div>
      </div>
    </section>
  );
}
