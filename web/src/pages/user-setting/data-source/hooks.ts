import message from '@/components/ui/message';
import { useSetModalState } from '@/hooks/common-hooks';
import { useGetPaginationWithRouter } from '@/hooks/logic-hooks';
import dataSourceService, {
  dataSourceRebuild,
  dataSourceResume,
  deleteDataSource,
  featchDataSourceDetail,
  getDataSourceLogs,
} from '@/services/data-source-service';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { t } from 'i18next';
import { useCallback, useMemo, useState } from 'react';
import { useParams, useSearchParams } from 'umi';
import { DataSourceInfo, DataSourceKey } from './contant';
import { IDataSorceInfo, IDataSource, IDataSourceBase } from './interface';

export const useListDataSource = () => {
  // Data source feature is disabled
  const { data: list, isFetching } = useQuery<IDataSource[]>({
    queryKey: ['data-source'],
    enabled: false, // 禁用查询
    queryFn: async () => {
      return [];
    },
  });

  const categorizeDataBySource = (data: IDataSourceBase[]) => {
    const categorizedData: Record<DataSourceKey, any[]> = {} as Record<
      DataSourceKey,
      any[]
    >;

    data.forEach((item) => {
      const source = item.source;
      if (!categorizedData[source]) {
        categorizedData[source] = [];
      }
      categorizedData[source].push({
        ...item,
      });
    });

    return categorizedData;
  };

  const updatedDataSourceTemplates = useMemo(() => {
    const categorizedData = categorizeDataBySource(list || []);
    let sourceList: Array<IDataSorceInfo & { list: Array<IDataSourceBase> }> =
      [];
    Object.keys(categorizedData).forEach((key: string) => {
      const k = key as DataSourceKey;
      if (DataSourceInfo[k]) {
        sourceList.push({
          id: k,
          name: DataSourceInfo[k].name,
          description: DataSourceInfo[k].description,
          icon: DataSourceInfo[k].icon,
          list: categorizedData[k] || [],
        });
      }
    });

    console.log('🚀 ~ useListDataSource ~ sourceList:', sourceList);
    return sourceList;
  }, [list]);

  return { list, categorizedList: updatedDataSourceTemplates, isFetching };
};

export const useAddDataSource = () => {
  const [addSource, setAddSource] = useState<IDataSorceInfo | undefined>(
    undefined,
  );
  const [addLoading, setAddLoading] = useState<boolean>(false);
  const {
    visible: addingModalVisible,
    hideModal: hideAddingModal,
    showModal,
  } = useSetModalState();
  const showAddingModal = useCallback(
    (data: IDataSorceInfo) => {
      setAddSource(data);
      showModal();
    },
    [showModal],
  );
  const queryClient = useQueryClient();

  const handleAddOk = useCallback(
    async (data: any) => {
      setAddLoading(true);
      // Data source feature is disabled - do nothing
      message.info(t('message.featureDisabled'));
      setAddLoading(false);
      hideAddingModal();
    },
    [hideAddingModal],
  );

  return {
    addSource,
    addLoading,
    setAddSource,
    addingModalVisible,
    hideAddingModal,
    showAddingModal,
    handleAddOk,
  };
};

export const useLogListDataSource = (refresh_freq: number | false) => {
  const { pagination, setPagination } = useGetPaginationWithRouter();
  const [currentQueryParameters] = useSearchParams();
  const id = currentQueryParameters.get('id');

  // Data source feature is disabled
  const { data, isFetching } = useQuery<{ logs: IDataSource[]; total: number }>(
    {
      queryKey: ['data-source-logs', id, pagination, refresh_freq],
      enabled: false, // 禁用查询
      refetchInterval: false,
      queryFn: async () => {
        return { logs: [], total: 0 };
      },
    },
  );
  return {
    data: data?.logs,
    isFetching,
    pagination: { ...pagination, total: data?.total },
    setPagination,
  };
};

export const useDeleteDataSource = () => {
  const [deleteLoading, setDeleteLoading] = useState<boolean>(false);
  const { hideModal, showModal } = useSetModalState();
  const queryClient = useQueryClient();
  const handleDelete = useCallback(
    async ({ id }: { id: string }) => {
      setDeleteLoading(true);
      // Data source feature is disabled - do nothing
      message.info(t('message.featureDisabled'));
      setDeleteLoading(false);
    },
    [setDeleteLoading],
  );
  return { deleteLoading, hideModal, showModal, handleDelete };
};

export const useFetchDataSourceDetail = () => {
  const [currentQueryParameters] = useSearchParams();
  const id = currentQueryParameters.get('id');
  
  // Data source feature is disabled
  const { data } = useQuery<IDataSource>({
    queryKey: ['data-source-detail', id],
    enabled: false, // 禁用查询
    queryFn: async () => {
      return {} as IDataSource;
    },
  });
  return { data };
};

export const useDataSourceResume = () => {
  const [currentQueryParameters] = useSearchParams();
  const id = currentQueryParameters.get('id');
  const queryClient = useQueryClient();
  const handleResume = useCallback(
    async (param: { resume: boolean }) => {
      // Data source feature is disabled - do nothing
      message.info(t('message.featureDisabled'));
    },
    [id, queryClient],
  );
  return { handleResume };
};

export const useDataSourceRebuild = () => {
  const { id } = useParams();
  const handleRebuild = useCallback(
    async (param: { source_id: string }) => {
      // Data source feature is disabled - do nothing
      message.info(t('message.featureDisabled'));
    },
    [id],
  );
  return { handleRebuild };
};
