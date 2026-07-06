import { CardSineLineContainer } from '@/components/card-singleline-container';
import { HomeIcon } from '@/components/svg-icon';
import { useNavigate } from 'umi';
import { FileText, Plus } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Routes } from '@/routes';
import { Button } from '@/components/ui/button';

export function DocGen() {
  const { t } = useTranslation();
  const navigate = useNavigate();

  const handleNavigate = () => {
    navigate(Routes.DocGen);
  };

  return (
    <section className="mt-12">
      <h2 className="text-2xl font-semibold mb-6 flex gap-2.5 items-center">
        <FileText className="w-8 h-8" />
        智能文档生成
      </h2>
      <div className="">
        <CardSineLineContainer>
          <div className="flex flex-col items-center justify-center p-8 min-h-[200px] bg-white rounded-lg border border-border-button hover:border-accent-primary transition-colors cursor-pointer" onClick={handleNavigate}>
            <FileText className="w-12 h-12 text-accent-primary mb-4" />
            <h3 className="text-lg font-medium text-text-primary mb-2">AI智能生成专业文档</h3>
            <p className="text-sm text-text-secondary text-center mb-4">
              输入主题，AI自动生成产品开发建议书、市场调研报告、项目策划书等文档
            </p>
            <Button size="sm">
              <Plus className="w-4 h-4 mr-1" />
              立即使用
            </Button>
          </div>
        </CardSineLineContainer>
      </div>
    </section>
  );
}
