import { CardSineLineContainer } from '@/components/card-singleline-container';
import { HomeIcon } from '@/components/svg-icon';
import { Segmented, SegmentedValue } from '@/components/ui/segmented';
import { Routes } from '@/routes';
import { useCallback, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'umi';
import { Agents } from './agent-list';
import { SeeAllAppCard } from './application-card';
import { ChatList } from './chat-list';

const IconMap = {
  [Routes.Chats]: 'chats',
  [Routes.Agents]: 'agents',
};

export function Applications() {
  const [val, setVal] = useState(Routes.Chats);
  const { t } = useTranslation();
  const navigate = useNavigate();

  const handleNavigate = useCallback(() => {
    navigate(val);
  }, [navigate, val]);

  const options = useMemo(
    () => [
      { value: Routes.Chats, label: t('chat.chatApps') },
      { value: Routes.Agents, label: t('header.flow') },
    ],
    [t],
  );

  const handleChange = (path: SegmentedValue) => {
    setVal(path as Routes);
  };

  return (
    <section className="mt-2">
      <div className="mb-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <h2 className="flex items-center gap-2.5 text-xl font-semibold text-[#102a35]">
          {/* <IconFont
            name={IconMap[val as keyof typeof IconMap]}
            className="size-8"
          ></IconFont> */}
          <HomeIcon
            name={`${IconMap[val as keyof typeof IconMap]}`}
            width={'32'}
          />
          {options.find((x) => x.value === val)?.label}
        </h2>
        <Segmented
          options={options}
          value={val}
          onChange={handleChange}
          buttonSize="xl"
          className="w-max border border-[#d7e5ec] bg-[#f4f8fb] p-1 shadow-inner"
          itemClassName="text-[#526d7a] hover:text-[#102a35]"
          activeClassName="text-white bg-[#126e78] border-b-[#00BEB4] border-b-2 shadow-[0_8px_22px_rgba(18,110,120,0.2)]"
          // className="bg-bg-card border border-border-button rounded-lg"
          // activeClassName="bg-text-primary border-none rounded-lg"
        ></Segmented>
      </div>
      {/* <div className="flex flex-wrap gap-4"> */}
      <CardSineLineContainer className="rounded-2xl border border-[#dce8ef] bg-[#f8fbfd] p-4 shadow-inner">
        {val === Routes.Agents && <Agents></Agents>}
        {val === Routes.Chats && <ChatList></ChatList>}
        {<SeeAllAppCard click={handleNavigate}></SeeAllAppCard>}
      </CardSineLineContainer>
      {/* </div> */}
    </section>
  );
}
