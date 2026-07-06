import { Routes } from '@/routes';
import { Navigate, useSearchParams } from 'umi';

export default function KnowledgeChunkRedirect() {
  const [searchParams] = useSearchParams();
  const queryString = searchParams.toString();
  const target = `${Routes.ParsedResult}/chunks${
    queryString ? `?${queryString}` : ''
  }`;

  return <Navigate to={target} replace />;
}
