import { useIsKnowledgeManager } from '@/hooks/user-setting-hooks';
import { Routes } from '@/routes';
import { Spin } from 'antd';
import { Navigate } from 'umi';

const KnowledgeList = () => {
  const { canAccessKnowledgeModule, loading: roleLoading } =
    useIsKnowledgeManager();

  if (roleLoading) {
    return <Spin spinning />;
  }

  if (!canAccessKnowledgeModule) {
    return <Navigate to={Routes.Chats} replace />;
  }

  return <Navigate to={Routes.Datasets} replace />;
};

export default KnowledgeList;
