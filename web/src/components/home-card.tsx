import { RAGFlowAvatar } from '@/components/ragflow-avatar';
import { Card, CardContent } from '@/components/ui/card';
import { formatDate } from '@/utils/date';
import { ReactNode } from 'react';

interface IProps {
  data: {
    name: string;
    description?: string;
    avatar?: string;
    update_time?: string | number;
  };
  onClick?: () => void;
  moreDropdown: React.ReactNode;
  sharedBadge?: ReactNode;
  icon?: React.ReactNode;
}
export function HomeCard({
  data,
  onClick,
  moreDropdown,
  sharedBadge,
  icon,
}: IProps) {
  return (
    <Card
      className="group min-h-[118px] cursor-pointer overflow-hidden border border-[#dce8ef] bg-white transition-all duration-200 hover:-translate-y-0.5 hover:border-[#86d3cd] hover:shadow-[0_16px_42px_rgba(31,73,92,0.13)]"
      onClick={() => {
        // navigateToSearch(data?.id);
        onClick?.();
      }}
    >
      <CardContent className="flex h-full w-full gap-3 p-4">
        <div className="flex justify-between mb-4">
          <RAGFlowAvatar
            className="h-10 w-10 rounded-xl ring-1 ring-[#dce8ef]"
            avatar={data.avatar}
            name={data.name}
          />
        </div>
        <div className="flex flex-col justify-between gap-1 flex-1 h-full w-[calc(100%-50px)]">
          <section className="flex justify-between">
            <section className="flex flex-1 min-w-0 gap-1 items-center">
              <div className="truncate text-base font-semibold leading-snug text-[#102a35]">
                {data.name}
              </div>
              {icon}
            </section>
            {moreDropdown}
          </section>

          <section className="flex flex-col gap-1 mt-1">
            <div className="overflow-hidden text-ellipsis whitespace-nowrap text-sm text-[#6b808c]">
              {data.description}
            </div>
            <div className="flex justify-between items-center">
              <p className="whitespace-nowrap text-xs text-[#8799a4]">
                {formatDate(data.update_time)}
              </p>
              {sharedBadge}
            </div>
          </section>
        </div>
      </CardContent>
    </Card>
  );
}
