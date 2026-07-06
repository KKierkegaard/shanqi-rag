import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
} from '@tanstack/react-table';

import {
  LucidePencil,
  LucidePlug,
  LucidePlus,
  LucideToggleLeft,
  LucideToggleRight,
  LucideTrash2,
  LucideUsers,
} from 'lucide-react';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import Spotlight from '@/components/spotlight';
import { TableEmpty } from '@/components/table-skeleton';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { RAGFlowPagination } from '@/components/ui/ragflow-pagination';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';

import {
  addLLM,
  deleteLLM,
  distributeLLM,
  getDistributeStatus,
  listLLMs,
  testLLM,
  toggleLLMStatus,
  updateLLM,
} from '@/services/admin-service';

import {
  LLMForm,
  LOCAL_FACTORIES,
  useLLMForm,
} from './forms/llm-form';

import {
  EMPTY_DATA,
  createColumnFilterFn,
  createFuzzySearchFn,
} from './utils';

const columnHelper = createColumnHelper<AdminService.LLMModel>();
const globalFilterFn = createFuzzySearchFn<AdminService.LLMModel>([
  'factory',
  'model_name',
  'model_type',
]);

function AdminLLMModels() {
  const { t } = useTranslation();

  const FACTORY_LABELS: Record<string, string> = {
    tongyiqianwen: t('admin.factoryTongyiqianwen'),
    ollama: t('admin.factoryOllama'),
    vllm: t('admin.factoryVllm'),
    gpushack: t('admin.factoryGpushack'),
  };

  const MODEL_TYPE_LABELS: Record<string, string> = {
    llm: t('admin.modelTypeLlm'),
    embedding: t('admin.modelTypeEmbedding'),
    rerank: t('admin.modelTypeRerank'),
  };

  const queryClient = useQueryClient();

  // Dialog states
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<AdminService.LLMModel | null>(null);
  const [deletingItem, setDeletingItem] = useState<AdminService.LLMModel | null>(null);
  const [testLoading, setTestLoading] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; msg?: string } | null>(null);
  const [distributeItem, setDistributeItem] = useState<AdminService.LLMModel | null>(null);
  const [distributeStatus, setDistributeStatus] = useState<{
    total_users: number;
    distributed: number;
  } | null>(null);
  const [distributeConfirmOpen, setDistributeConfirmOpen] = useState(false);

  // Add form
  const addForm = useLLMForm();

  // Edit form
  const editForm = useLLMForm();
  useEffect(() => {
    if (editingItem) {
      editForm.setFactoryValue(editingItem.factory);
      editForm.form.reset({
        factory: editingItem.factory,
        model_type: editingItem.model_type,
        model_name: editingItem.model_name,
        api_key: editingItem.api_key ?? '',
        base_url: editingItem.base_url ?? '',
        max_tokens: editingItem.max_tokens,
      });
    }
  }, [editingItem]);

  const { data: llmList } = useQuery({
    queryKey: ['admin/listLLMs'],
    queryFn: async () => (await listLLMs()).data.data,
    retry: false,
  });

  // Batch-fetch distribute status for each model in parallel
  const distributeStatuses = useQuery({
    queryKey: ['admin/llmDistributeStatuses', llmList],
    queryFn: async () => {
      if (!llmList?.length) return [];
      const results = await Promise.allSettled(
        (llmList ?? []).map((m) => getDistributeStatus(m.id)),
      );
      return (llmList ?? []).map((m, i) => {
        const r = results[i];
        if (r.status === 'fulfilled') {
          return { id: m.id, ...(r.value.data?.data ?? {}) };
        }
        return { id: m.id, distributed: 0, total_users: 0 };
      });
    },
    enabled: !!llmList?.length,
    retry: false,
    staleTime: 30000,
  });

  // Build a map from model id → distribute status
  const distributeStatusMap = useMemo(() => {
    const map: Record<string, { distributed: number; total_users: number }> = {};
    (distributeStatuses.data ?? []).forEach((s) => {
      map[s.id] = s;
    });
    return map;
  }, [distributeStatuses.data]);

  const addMutation = useMutation({
    mutationFn: addLLM,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin/listLLMs'] });
      setAddModalOpen(false);
      addForm.form.reset();
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.message ?? String(err);
      setTestResult({ ok: false, msg });
    },
    retry: false,
  });

  const updateMutation = useMutation({
    mutationFn: ({
      id,
      params,
    }: {
      id: string;
      params: Parameters<typeof updateLLM>[1];
    }) => updateLLM(id, params),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin/listLLMs'] });
      setEditModalOpen(false);
      setEditingItem(null);
      editForm.form.reset();
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.message ?? String(err);
      setTestResult({ ok: false, msg });
    },
    retry: false,
  });

  const deleteMutation = useMutation({
    mutationFn: deleteLLM,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin/listLLMs'] });
      setDeleteModalOpen(false);
      setDeletingItem(null);
    },
    retry: false,
  });

  const toggleMutation = useMutation({
    mutationFn: (id: string) => toggleLLMStatus(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin/listLLMs'] });
    },
    retry: false,
  });

  const testMutation = useMutation({
    mutationFn: testLLM,
    onSuccess: (res) => {
      setTestLoading(false);
      setTestResult({ ok: res.data?.data?.ok ?? false });
    },
    onError: (err: any) => {
      setTestLoading(false);
      setTestResult({ ok: false, msg: err?.response?.data?.message ?? String(err) });
    },
    retry: false,
  });

  const distributeMutation = useMutation({
    mutationFn: (id: string) => distributeLLM(id),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['admin/listLLMs'] });
      queryClient.invalidateQueries({ queryKey: ['admin/llmDistributeStatuses'] });
      setDistributeConfirmOpen(false);
      setDistributeItem(null);
      setTestResult({
        ok: true,
        msg: t('admin.distributeSuccess', {
          created: res.data?.data?.created ?? 0,
          updated: res.data?.data?.updated ?? 0,
        }),
      });
    },
    onError: (err: any) => {
      setTestResult({
        ok: false,
        msg: err?.response?.data?.message ?? String(err),
      });
    },
    retry: false,
  });

  const openDistributeDialog = (item: AdminService.LLMModel) => {
    setDistributeItem(item);
    setDistributeConfirmOpen(true);
    getDistributeStatus(item.id).then((res) => {
      setDistributeStatus(res.data?.data ?? null);
    });
  };

  const columnDefs = useMemo(
    () => [
      columnHelper.accessor('model_name', {
        header: t('admin.llmModelName'),
        cell: ({ row, cell }) => (
          <div className="flex items-center gap-2">
            <span>{cell.getValue()}</span>
            {row.original.status === '0' && (
              <Badge variant="secondary">{t('admin.disabled')}</Badge>
            )}
          </div>
        ),
      }),
      columnHelper.accessor('factory', {
        header: t('admin.llmFactory'),
        cell: ({ cell }) => {
          const v = cell.getValue();
          return (
            <Badge variant="outline">
              {FACTORY_LABELS[v] ?? v}
            </Badge>
          );
        },
        filterFn: createColumnFilterFn(),
      }),
      columnHelper.accessor('model_type', {
        header: t('admin.llmModelType'),
        cell: ({ cell }) => {
          const v = cell.getValue();
          return (
            <Badge
              variant={
                v === 'llm'
                  ? 'default'
                  : v === 'embedding'
                    ? 'secondary'
                    : 'outline'
              }
            >
              {MODEL_TYPE_LABELS[v] ?? v}
            </Badge>
          );
        },
        filterFn: createColumnFilterFn(),
      }),
      columnHelper.accessor('max_tokens', {
        header: t('admin.llmMaxTokens'),
        cell: ({ cell }) => cell.getValue().toLocaleString(),
      }),
      columnHelper.display({
        id: 'apiKeyStatus',
        header: t('admin.apiKeyStatus'),
        cell: ({ row }) => {
          if (LOCAL_FACTORIES.includes(row.original.factory)) {
            return <Badge variant="outline">{t('admin.noApiKeyRequired')}</Badge>;
          }
          const hasKey = !!(row.original.api_key);
          return (
            <Badge
              variant={hasKey ? 'default' : 'destructive'}
              className={hasKey ? 'bg-green-50 text-green-700 border-green-200 dark:bg-green-900/30 dark:text-green-400 dark:border-green-700' : ''}
            >
              {hasKey ? t('admin.hasApiKey') : t('admin.noApiKey')}
            </Badge>
          );
        },
      }),
      columnHelper.display({
        id: 'distributed',
        header: t('admin.distributed'),
        cell: ({ row }) => {
          const status = distributeStatusMap[row.original.id];;
          if (!status) return <span className="text-text-secondary text-sm">—</span>;
          const pct = status.total_users > 0
            ? Math.round((status.distributed / status.total_users) * 100)
            : 0;
          return (
            <span
              className={`text-sm font-medium ${
                pct === 100 ? 'text-green-600' : pct > 0 ? 'text-yellow-600' : 'text-text-secondary'
              }`}
              title={t('admin.distributedTo', {
                distributed: status.distributed,
                total: status.total_users,
              })}
            >
              {status.distributed}/{status.total_users}
            </span>
          );
        },
      }),
      columnHelper.display({
        header: t('admin.enable'),
        cell: ({ row }) =>
          row.original.status === '1' ? (
            <LucideToggleRight
              className="size-5 cursor-pointer text-green-500"
              onClick={() => toggleMutation.mutate(row.original.id)}
            />
          ) : (
            <LucideToggleLeft
              className="size-5 cursor-pointer text-gray-400"
              onClick={() => toggleMutation.mutate(row.original.id)}
            />
          ),
      }),
      columnHelper.display({
        id: 'actions',
        header: t('admin.actions'),
        cell: ({ row }) => (
          <div className="flex items-center gap-1">
            <Button
              size="icon"
              variant="ghost"
              title={t('admin.testConnection')}
              onClick={() => {
                setTestLoading(true);
                setTestResult(null);
                testMutation.mutate({
                  factory: row.original.factory,
                  model_type: row.original.model_type,
                  model_name: row.original.model_name,
                  api_key: row.original.api_key ?? '',
                  base_url: row.original.base_url ?? '',
                  max_tokens: row.original.max_tokens,
                });
              }}
              disabled={testLoading}
            >
              <LucidePlug className="size-4" />
            </Button>
            <Button
              size="icon"
              variant="ghost"
              title={t('common.edit')}
              onClick={() => {
                setEditingItem(row.original);
                setEditModalOpen(true);
              }}
            >
              <LucidePencil className="size-4" />
            </Button>
            {row.original.status === '1' && (
              <Button
                size="icon"
                variant="ghost"
                title={t('admin.distributeToAll')}
                onClick={() => openDistributeDialog(row.original)}
              >
                <LucideUsers className="size-4" />
              </Button>
            )}
            <Button
              size="icon"
              variant="ghost"
              title={t('common.delete')}
              className="text-red-500 hover:text-red-600"
              onClick={() => {
                setDeletingItem(row.original);
                setDeleteModalOpen(true);
              }}
            >
              <LucideTrash2 className="size-4" />
            </Button>
          </div>
        ),
      }),
    ],
    [t, toggleMutation, testLoading],
  );

  const table = useReactTable({
    data: llmList ?? EMPTY_DATA,
    columns: columnDefs,
    globalFilterFn,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize: 20 } },
  });

  return (
    <div className="h-full flex flex-col gap-6 overflow-hidden">
      <Spotlight />
      <Card className="flex-1 flex flex-col overflow-hidden">
        <CardHeader className="flex flex-row items-center justify-between pb-4">
          <CardTitle className="text-lg font-medium">
            {t('admin.llmModelManagement')}
          </CardTitle>
          <Button
            onClick={() => {
              addForm.setFactoryValue('tongyiqianwen');
              addForm.form.reset();
              setAddModalOpen(true);
            }}
          >
            <LucidePlus className="size-4 mr-2" />
            {t('admin.addModel')}
          </Button>
        </CardHeader>

        <CardContent className="flex-1 flex flex-col overflow-hidden px-0">
          <div className="flex-1 overflow-auto">
            <Table>
              <TableHeader>
                {table.getHeaderGroups().map((headerGroup) => (
                  <TableRow key={headerGroup.id}>
                    {headerGroup.headers.map((header) => (
                      <TableHead key={header.id}>
                        {header.isPlaceholder
                          ? null
                          : flexRender(
                              header.column.columnDef.header,
                              header.getContext(),
                            )}
                      </TableHead>
                    ))}
                  </TableRow>
                ))}
              </TableHeader>
              <TableBody>
                {table.getRowModel().rows?.length ? (
                  table.getRowModel().rows.map((row) => (
                    <TableRow key={row.id}>
                      {row.getVisibleCells().map((cell) => (
                        <TableCell key={cell.id}>
                          {flexRender(
                            cell.column.columnDef.cell,
                            cell.getContext(),
                          )}
                        </TableCell>
                      ))}
                    </TableRow>
                  ))
                ) : (
                  <TableEmpty columnsLength={columnDefs.length} />
                )}
              </TableBody>
            </Table>
          </div>
          <div className="border-t px-6 py-3">
            <RAGFlowPagination
              total={table.getFilteredRowModel().rows.length}
              page={table.getState().pagination.pageIndex + 1}
              size={table.getState().pagination.pageSize}
              onChange={(page, size) =>
                table.setPagination({ pageIndex: page - 1, pageSize: size })
              }
            />
          </div>
        </CardContent>
      </Card>

      {/* Test Result Toast */}
      {testResult !== null && !testLoading && (
        <div
          className={`fixed bottom-6 right-6 z-50 px-4 py-3 rounded-lg shadow-lg text-sm font-medium ${
            testResult.ok
              ? 'bg-green-50 text-green-700 border border-green-200 dark:bg-green-900/30 dark:text-green-400'
              : 'bg-red-50 text-red-700 border border-red-200 dark:bg-red-900/30 dark:text-red-400'
          }`}
        >
          {testResult.ok
            ? t('admin.testSuccess')
            : `${t('admin.testFailed')}${testResult.msg ? ': ' + testResult.msg : ''}`}
        </div>
      )}

      {/* Add Modal */}
      <Dialog
        open={addModalOpen}
        onOpenChange={(open) => {
          if (!open) {
            setAddModalOpen(false);
            addForm.form.reset();
          }
        }}
      >
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{t('admin.addModel')}</DialogTitle>
            <DialogDescription>
              {t('admin.addModelDescription')}
            </DialogDescription>
          </DialogHeader>
          <LLMForm
            id="add-llm-form"
            form={addForm.form}
            onFactoryChange={addForm.handleFactoryChange}
            onSubmit={(data) => addMutation.mutate(data)}
          />
          <DialogFooter className="mt-4">
            <Button
              variant="secondary"
              onClick={() => {
                setAddModalOpen(false);
                addForm.form.reset();
              }}
            >
              {t('common.cancel')}
            </Button>
            <Button
              form="add-llm-form"
              type="submit"
              disabled={addMutation.isPending}
              loading={addMutation.isPending}
            >
              {t('admin.confirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Edit Modal */}
      <Dialog
        open={editModalOpen}
        onOpenChange={(open) => {
          if (!open) {
            setEditModalOpen(false);
            setEditingItem(null);
            editForm.form.reset();
          }
        }}
      >
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{t('admin.editModel')}</DialogTitle>
            <DialogDescription>
              {editingItem ? editingItem.model_name : ''}
            </DialogDescription>
          </DialogHeader>
          <LLMForm
            id="edit-llm-form"
            form={editForm.form}
            onFactoryChange={editForm.handleFactoryChange}
            onSubmit={(data) => {
              if (editingItem) {
                updateMutation.mutate({ id: editingItem.id, params: data });
              }
            }}
          />
          <DialogFooter className="px-6 pb-4 pt-2 border-t mt-4 flex-shrink-0 flex-row-reverse gap-2">
            <Button
              variant="secondary"
              onClick={() => {
                setEditModalOpen(false);
                setEditingItem(null);
                editForm.form.reset();
              }}
            >
              {t('common.cancel')}
            </Button>
            <Button
              variant="default"
              form="edit-llm-form"
              type="submit"
              disabled={updateMutation.isPending}
              loading={updateMutation.isPending}
            >
              {t('admin.confirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Delete Modal */}
      <Dialog
        open={deleteModalOpen}
        onOpenChange={(open) => {
          if (!open) {
            setDeleteModalOpen(false);
            setDeletingItem(null);
          }
        }}
      >
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{t('admin.deleteModel')}</DialogTitle>
            <DialogDescription>
              {t('admin.deleteModelConfirm', {
                name: deletingItem?.model_name,
              })}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="mt-4">
            <Button
              variant="secondary"
              onClick={() => {
                setDeleteModalOpen(false);
                setDeletingItem(null);
              }}
            >
              {t('common.cancel')}
            </Button>
            <Button
              variant="destructive"
              disabled={deleteMutation.isPending}
              loading={deleteMutation.isPending}
              onClick={() => deletingItem && deleteMutation.mutate(deletingItem.id)}
            >
              {t('common.confirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Distribute Confirmation Modal */}
      <Dialog
        open={distributeConfirmOpen}
        onOpenChange={(open) => {
          if (!open) {
            setDistributeConfirmOpen(false);
            setDistributeItem(null);
            setDistributeStatus(null);
          }
        }}
      >
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{t('admin.distributeToAll')}</DialogTitle>
            <DialogDescription>
              {t('admin.distributeConfirm', {
                model: distributeItem?.model_name,
                factory:
                  FACTORY_LABELS[distributeItem?.factory ?? ''] ??
                  distributeItem?.factory,
              })}
            </DialogDescription>
            {distributeStatus && (
              <div className="mt-2 text-sm text-text-secondary">
                {t('admin.distributeCurrentStatus', {
                  distributed: distributeStatus.distributed,
                  total: distributeStatus.total_users,
                })}
              </div>
            )}
            {!distributeItem?.api_key && !distributeItem?.base_url && (
              <div className="mt-2 px-3 py-2 rounded-md bg-yellow-50 border border-yellow-200 text-yellow-800 text-sm dark:bg-yellow-900/20 dark:border-yellow-700 dark:text-yellow-400">
                {t('admin.distributeNoKeyWarning')}
              </div>
            )}
          </DialogHeader>
          <DialogFooter className="mt-4">
            <Button
              variant="secondary"
              onClick={() => {
                setDistributeConfirmOpen(false);
                setDistributeItem(null);
                setDistributeStatus(null);
              }}
            >
              {t('common.cancel')}
            </Button>
            <Button
              variant="default"
              disabled={distributeMutation.isPending}
              loading={distributeMutation.isPending}
              onClick={() =>
                distributeItem && distributeMutation.mutate(distributeItem.id)
              }
            >
              {t('admin.confirmDistribute')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default AdminLLMModels;
