import { useKnowledgeBaseId } from '@/hooks/knowledge-hooks';
import { useSecondPathName } from '@/hooks/route-hook';
import { useIsKnowledgeManager } from '@/hooks/user-setting-hooks';
import { Routes } from '@/routes';
import { useMemo } from 'react';
import { Navigate } from 'umi';
import { KnowledgeRouteKey } from './constant';

const KnowledgeAdding = () => {
  const { canAccessKnowledgeModule, loading } = useIsKnowledgeManager();
  const knowledgeBaseId = useKnowledgeBaseId();
  const activeKey: KnowledgeRouteKey =
    (useSecondPathName() as KnowledgeRouteKey) || KnowledgeRouteKey.Dataset;

  const legacyTarget = useMemo(() => {
    if (!knowledgeBaseId) {
      return Routes.Datasets;
    }

    switch (activeKey) {
      case KnowledgeRouteKey.Configuration:
        return `${Routes.DatasetBase}${Routes.DataSetSetting}/${knowledgeBaseId}`;
      case KnowledgeRouteKey.Testing:
        return `${Routes.DatasetBase}${Routes.DatasetTesting}/${knowledgeBaseId}`;
      case KnowledgeRouteKey.KnowledgeGraph:
        return `${Routes.DatasetBase}${Routes.KnowledgeGraph}/${knowledgeBaseId}`;
      case KnowledgeRouteKey.Dataset:
      default:
        return `${Routes.Dataset}/${knowledgeBaseId}`;
    }
  }, [activeKey, knowledgeBaseId]);

  if (loading) {
    return null;
  }

  if (!canAccessKnowledgeModule) {
    return <Navigate to={Routes.Chats} replace />;
  }

  return <Navigate to={legacyTarget} replace />;
};

export default KnowledgeAdding;
