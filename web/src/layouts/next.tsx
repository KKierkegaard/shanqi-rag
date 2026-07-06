import { Outlet } from 'umi';
import { Header } from './next-header';

export default function NextLayout() {
  return (
    <main className="h-full flex flex-col overflow-hidden bg-[#f3f7fb] text-[#172b36]">
      <Header />
      <Outlet />
    </main>
  );
}
