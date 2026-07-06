import { Card, CardContent } from '@/components/ui/card';
import { ArrowRight, X } from 'lucide-react';

function BannerCard() {
  return (
    <Card className="w-auto border-none h-3/4">
      <CardContent className="p-4">
        <span className="inline-block bg-backgroundCoreWeak rounded-sm px-1 text-xs">
          System
        </span>
        <div className="flex mt-1 gap-4">
          <span className="text-lg truncate">Setting up your LLM</span>
          <ArrowRight />
        </div>
      </CardContent>
    </Card>
  );
}

export function Banner() {
  return (
    <section className="bg-[url('@/assets/banner.png')] bg-cover h-28 rounded-2xl  my-8 flex gap-8 justify-between">
      <div className="h-full text-3xl font-bold items-center inline-flex ml-6">
        Welcome to RAGFlow
      </div>
      <div className="flex justify-between items-center gap-4 mr-5">
        <BannerCard></BannerCard>
        <BannerCard></BannerCard>
        <BannerCard></BannerCard>
        <button
          type="button"
          className="relative p-1 hover:bg-white/10 rounded-full transition-colors"
        >
          <X className="w-6 h-6 text-white" />
        </button>
      </div>
    </section>
  );
}

export function NextBanner() {
  return (
    <section className="relative overflow-hidden rounded-2xl border border-[#d7e7ee] bg-[linear-gradient(135deg,#ffffff_0%,#effafa_48%,#edf4ff_100%)] px-6 py-5 shadow-[0_18px_54px_rgba(31,73,92,0.10)] sm:px-8">
      <div className="pointer-events-none absolute -right-16 -top-28 size-72 rounded-full bg-[#00beb4]/14 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-32 left-1/3 size-80 rounded-full bg-[#4b8dff]/12 blur-3xl" />
      <div className="pointer-events-none absolute inset-x-10 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(0,190,180,0.7),rgba(75,141,255,0.55),transparent)]" />
      <div className="relative flex min-h-20 items-center justify-between gap-6">
        <div className="flex min-w-0 items-center gap-4">
          <div className="flex size-12 shrink-0 items-center justify-center rounded-2xl border border-[#cfe6ee] bg-white/80 shadow-[0_10px_30px_rgba(31,73,92,0.10)] backdrop-blur-md">
            <img src="/logo.svg" alt="logo" className="size-8" />
          </div>
          <h1 className="truncate text-2xl font-semibold tracking-normal text-[#102a35] sm:text-3xl">
            陕汽研发智能交互系统
          </h1>
        </div>
        <div className="hidden items-center gap-2 sm:flex">
          <span className="size-2 rounded-full bg-[#00beb4] shadow-[0_0_18px_rgba(0,190,180,0.65)]" />
          <span className="h-px w-20 bg-[linear-gradient(90deg,rgba(0,190,180,0.55),rgba(75,141,255,0.15))]" />
          <span className="size-2 rounded-full bg-[#4b8dff] shadow-[0_0_18px_rgba(75,141,255,0.55)]" />
        </div>
      </div>
    </section>
  );
}
