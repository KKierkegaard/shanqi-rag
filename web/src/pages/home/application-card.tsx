import { RAGFlowAvatar } from '@/components/ragflow-avatar';
import { Card, CardContent } from '@/components/ui/card';
import { formatDate } from '@/utils/date';
import { ChevronRight } from 'lucide-react';

type ApplicationCardProps = {
  app: {
    avatar?: string;
    title: string;
    update_time: number;
  };
  onClick?(): void;
  moreDropdown: React.ReactNode;
};

export function ApplicationCard({
  app,
  onClick,
  moreDropdown,
}: ApplicationCardProps) {
  return (
    <Card
      className="w-[264px] cursor-pointer overflow-hidden border border-[#dce8ef] bg-white transition-all duration-200 hover:-translate-y-0.5 hover:border-[#86d3cd] hover:shadow-[0_16px_42px_rgba(31,73,92,0.13)]"
      onClick={onClick}
    >
      <CardContent className="group flex w-full justify-between p-3">
        <div className="flex items-center gap-2.5 w-full">
          <RAGFlowAvatar
            className="size-14 rounded-xl ring-1 ring-[#dce8ef]"
            avatar={app.avatar}
            name={app.title || 'CN'}
          ></RAGFlowAvatar>
          <div className="flex-1">
            <h3 className="mb-1 line-clamp-1 w-[160px] overflow-hidden text-ellipsis text-sm font-medium text-[#102a35]">
              {app.title}
            </h3>
            <p className="text-xs font-normal text-[#8799a4]">
              {formatDate(app.update_time)}
            </p>
          </div>
        </div>
        {moreDropdown}
      </CardContent>
    </Card>
  );
}

export type SeeAllAppCardProps = {
  click(): void;
};

export function SeeAllAppCard({ click }: SeeAllAppCardProps) {
  return (
    <Card
      className="min-h-[118px] w-full cursor-pointer border border-dashed border-[#b8cbd5] bg-white/70 transition-all duration-200 hover:border-[#00a89d] hover:bg-[#edf9f8]"
      onClick={click}
    >
      <CardContent className="flex h-full w-full items-center justify-center gap-1.5 p-2.5 pt-1 text-[#526d7a]">
        查看全部 <ChevronRight className="size-4" />
      </CardContent>
    </Card>
  );
}
