import LLMLabel from '@/components/llm-select/llm-label';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';
import { PropsWithChildren } from 'react';

export function CardWithForm() {
  const { t } = useTranslation();

  return (
    <Card className="w-[350px]">
      <CardHeader>
        <CardTitle>{t('common.createProject')}</CardTitle>
        <CardDescription>{t('common.deployProject')}</CardDescription>
      </CardHeader>
      <CardContent>
        <form>
          <div className="grid w-full items-center gap-4">
            <div className="flex flex-col space-y-1.5">
              <Label htmlFor="name">{t('common.projectName')}</Label>
              <Input id="name" placeholder={t('common.projectNamePlaceholder')} />
            </div>
            <div className="flex flex-col space-y-1.5">
              <Label htmlFor="framework">{t('common.framework')}</Label>
              <Select>
                <SelectTrigger id="framework">
                  <SelectValue placeholder={t('common.selectFramework')} />
                </SelectTrigger>
                <SelectContent position="popper">
                  <SelectItem value="next">Next.js</SelectItem>
                  <SelectItem value="sveltekit">SvelteKit</SelectItem>
                  <SelectItem value="astro">Astro</SelectItem>
                  <SelectItem value="nuxt">Nuxt.js</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
        </form>
      </CardContent>
      <CardFooter className="flex justify-between">
        <Button variant="outline">{t('common.cancel')}</Button>
        <Button>{t('common.deploy')}</Button>
      </CardFooter>
    </Card>
  );
}

type LabelCardProps = {
  className?: string;
} & PropsWithChildren &
  React.HTMLAttributes<HTMLElement>;

export function LabelCard({ children, className, ...props }: LabelCardProps) {
  return (
    <div
      className={cn(
        'bg-bg-card rounded-sm p-1 text-text-secondary text-xs',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function LLMLabelCard({ llmId }: { llmId?: string }) {
  return (
    <LabelCard>
      <LLMLabel value={llmId}></LLMLabel>
    </LabelCard>
  );
}
