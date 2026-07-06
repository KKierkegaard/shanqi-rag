import { Card, CardContent, CardHeader } from '@/components/ui/card';
import { PropsWithChildren } from 'react';

export const UserSettingHeader = ({
  name,
  description,
}: {
  name: string;
  description?: string;
}) => {
  return (
    <>
      <header className="flex flex-col items-start justify-between gap-1.5 p-0">
        <div className="text-2xl font-semibold text-[#102a35]">{name}</div>
        {description && (
          <div className="text-sm leading-6 text-[#5f7280]">{description}</div>
        )}
      </header>
      {/* <Separator className="border-border-button bg-border-button h-[0.5px]" /> */}
    </>
  );
};

export function Title({ children }: PropsWithChildren) {
  return <span className="text-xl font-bold text-[#102a35]">{children}</span>;
}

type ProfileSettingWrapperCardProps = {
  header: React.ReactNode;
} & PropsWithChildren;

export function ProfileSettingWrapperCard({
  header,
  children,
}: ProfileSettingWrapperCardProps) {
  return (
    <Card className="relative w-full rounded-2xl border-0 bg-transparent shadow-none">
      <CardHeader className="border-b border-[#dce8ef] bg-white/72 p-5">
        {header}
      </CardHeader>
      <CardContent className="relative min-h-0 flex-1 overflow-auto bg-[linear-gradient(180deg,rgba(248,251,253,0.92),rgba(255,255,255,0.74))] p-5">
        {children}
      </CardContent>
    </Card>
  );
}
