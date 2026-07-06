import { useFetchUserInfo } from '@/hooks/user-setting-hooks';
import { Applications } from './applications';
import { NextBanner } from './banner';
import { Datasets } from './datasets';

const Home = () => {
  const { data: userInfo, loading } = useFetchUserInfo();
  const isManager =
    userInfo?.is_superuser === true || userInfo?.role === 'department_manager';

  return (
    <section className="relative flex min-h-0 flex-1 flex-col gap-6 overflow-hidden bg-[radial-gradient(circle_at_12%_8%,rgba(0,190,180,0.16),transparent_28%),radial-gradient(circle_at_88%_0%,rgba(72,136,255,0.14),transparent_30%),linear-gradient(180deg,#f5f9fc_0%,#eef5f9_48%,#f7fafc_100%)] px-5 pb-8 pt-6 sm:px-8 lg:px-10">
      <div className="pointer-events-none absolute left-8 top-12 h-52 w-72 rounded-full bg-[#00beb4]/10 blur-3xl" />
      <div className="pointer-events-none absolute right-10 top-16 h-56 w-80 rounded-full bg-[#4b8dff]/10 blur-3xl" />
      <NextBanner></NextBanner>
      <section className="relative min-h-0 flex-1 overflow-auto rounded-2xl border border-[#dce8ef] bg-white/82 p-5 shadow-[0_20px_70px_rgba(31,73,92,0.10)] backdrop-blur-sm sm:p-6">
        {!loading && isManager && <Datasets></Datasets>}
        <Applications></Applications>
      </section>
    </section>
  );
};

export default Home;
