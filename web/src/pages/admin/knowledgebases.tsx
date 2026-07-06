import { useCallback, useEffect, useMemo, useState } from 'react';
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

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { DownloadOutlined, FileOutlined } from '@ant-design/icons';
import { Modal, message } from 'antd';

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
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { RAGFlowPagination } from '@/components/ui/ragflow-pagination';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { SearchInput } from '@/components/ui/input';

import {
  downloadAdminKbAllFiles,
  downloadAdminKbSingleFile,
  listAdminKbDocuments,
  listAdminKbs,
  updateKbPermission,
} from '@/services/admin-service';

import { EMPTY_DATA, createFuzzySearchFn } from './utils';

const columnHelper = createColumnHelper<AdminService.Knowledgebase>();
const globalFilterFn = createFuzzySearchFn<AdminService.Knowledgebase>(['name', 'nickname', 'permission']);

type KbPermission = AdminService.Knowledgebase['permission'];

const PermissionBadge = ({ permission }: { permission: KbPermission }) => {
  const { t } = useTranslation();
  const config: Record<string, { label: string; className: string }> = {
    me: { label: t('admin.permissionPrivate'), className: 'bg-gray-100 text-gray-800' },
    public: { label: t('admin.permissionPublic'), className: 'bg-green-100 text-green-800' },
    team: { label: t('admin.permissionTeam'), className: 'bg-blue-100 text-blue-800' },
  };
  const cfg = config[permission] || config.team;
  return (
    <Badge className={cfg.className} variant="secondary">
      {cfg.label}
    </Badge>
  );
};

// ─── Document modal ─────────────────────────────────────────────────────────────

const DocColumnHelper = createColumnHelper<AdminService.KnowledgebaseDocument>();

const formatSize = (bytes: number) => {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
};

const isEncryptedDocument = (doc: AdminService.KnowledgebaseDocument) => {
  if (typeof doc.encrypted_upload !== 'undefined') {
    return doc.encrypted_upload === true || String(doc.encrypted_upload).toLowerCase() === 'true';
  }
  const metaFields = doc.meta_fields;
  const encrypted = metaFields?.['encrypted_upload'];
  return encrypted === true || String(encrypted).toLowerCase() === 'true';
};

const DocumentModal = ({
  kb,
  open,
  onClose,
}: {
  kb: AdminService.Knowledgebase | null;
  open: boolean;
  onClose: () => void;
}) => {
  const { t } = useTranslation();
  const [messageApi, contextHolder] = message.useMessage();
  const [docPage, setDocPage] = useState(0);
  const [docPageSize] = useState(10);
  const [docKeywords, setDocKeywords] = useState('');

  const { data: docData, isLoading: docLoading } = useQuery({
    queryKey: ['admin/kb/docs', kb?.id, docPage, docPageSize, docKeywords],
    queryFn: async () => {
      if (!kb) return null;
      const res = await listAdminKbDocuments(kb.id, {
        keywords: docKeywords,
        page: docPage + 1,
        page_size: docPageSize,
        orderby: 'create_time',
        desc: true,
      });
      return res?.data?.data;
    },
    enabled: open && !!kb,
  });

  const docs = useMemo(() => docData?.docs ?? [], [docData?.docs]);
  const docTotal = docData?.total ?? 0;

  const downloadMutation = useMutation({
    mutationFn: () => downloadAdminKbAllFiles(kb?.id || '', kb?.name),
    onError: (error) => {
      messageApi.error(error instanceof Error ? error.message : t('admin.downloadFailed'));
    },
  });

  const handleDownloadAll = () => {
    if (kb) {
      downloadMutation.mutate();
    }
  };

  useEffect(() => {
    if (!open) {
      setDocPage(0);
      setDocKeywords('');
    }
  }, [open]);

  const docColumns = useMemo(
    () => [
      DocColumnHelper.accessor('name', {
        header: t('admin.docName'),
        cell: (info) => (
          <div className="flex items-center gap-2">
            <span className="font-medium text-text-primary truncate max-w-xs">{info.getValue()}</span>
          </div>
        ),
        size: 240,
      }),
      DocColumnHelper.accessor('type', {
        header: t('admin.docType'),
        cell: (info) => (
          <Badge variant="outline" className="uppercase text-xs">{info.getValue()}</Badge>
        ),
        size: 100,
      }),
      DocColumnHelper.display({
        id: 'encryption',
        header: t('admin.docEncryption'),
        cell: ({ row }) => {
          const encrypted = isEncryptedDocument(row.original);
          return (
            <Badge className={encrypted ? 'bg-blue-100 text-blue-800' : 'bg-gray-100 text-gray-800'}>
              {encrypted ? t('admin.docEncryptionEncrypted') : t('admin.docEncryptionPlain')}
            </Badge>
          );
        },
        size: 120,
      }),
      DocColumnHelper.accessor('size', {
        header: t('admin.docSize'),
        cell: (info) => (
          <span className="text-text-secondary text-sm">{formatSize(info.getValue())}</span>
        ),
        size: 100,
      }),
      DocColumnHelper.accessor('status', {
        header: t('admin.docStatus'),
        cell: (info) => {
          const statusMap: Record<string, { label: string; cls: string }> = {
            '1': { label: t('admin.docStatusSuccess'), cls: 'bg-green-100 text-green-800' },
            '0': { label: t('admin.docStatusError'), cls: 'bg-red-100 text-red-800' },
          };
          const s = statusMap[info.getValue()] || statusMap['1'];
          return <Badge className={s.cls}>{s.label}</Badge>;
        },
        size: 120,
      }),
      DocColumnHelper.accessor('chunk_num', {
        header: t('admin.docChunks'),
        cell: (info) => <span className="text-text-secondary">{info.getValue()}</span>,
        size: 80,
      }),
      DocColumnHelper.accessor('create_date', {
        header: t('admin.docCreateTime'),
        cell: (info) => <span className="text-text-secondary text-sm">{info.getValue()}</span>,
        size: 120,
      }),
      DocColumnHelper.display({
        id: 'actions',
        header: t('admin.docActions'),
        cell: ({ row }) => (
          <Button
            size="sm"
            variant="ghost"
            onClick={async () => {
              const doc = row.original;
              try {
                await downloadAdminKbSingleFile(doc.id, doc.name);
              } catch (error) {
                messageApi.error(error instanceof Error ? error.message : t('admin.downloadFailed'));
              }
            }}
          >
            <DownloadOutlined />
          </Button>
        ),
        size: 80,
      }),
    ],
    [messageApi, t],
  );

  const docTable = useReactTable({
    data: docs,
    columns: docColumns,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    manualPagination: true,
    pageCount: Math.ceil(docTotal / docPageSize),
  });

  return (
    <Modal
      open={open}
      onCancel={onClose}
      footer={null}
      title={
        <span className="flex items-center gap-2">
          <FileOutlined />
          {kb?.name}
          <PermissionBadge permission={(kb?.permission || 'me') as KbPermission} />
        </span>
      }
      width={900}
      className="top-8"
    >
      {contextHolder}
      <div className="flex items-center justify-between mb-3">
        <SearchInput
          placeholder={t('common.search')}
          value={docKeywords}
          onChange={(e) => {
            setDocKeywords(e.target.value);
            setDocPage(0);
          }}
          className="w-56"
        />
        <Button
          onClick={handleDownloadAll}
          loading={downloadMutation.isPending}
          disabled={docTotal === 0}
        >
          <DownloadOutlined className="mr-1" />
          {t('admin.downloadAllFiles')} ({docTotal})
        </Button>
      </div>

      <div className="overflow-auto max-h-[60vh]">
        <Table>
          <TableHeader>
            {docTable.getHeaderGroups().map((hg) => (
              <TableRow key={hg.id} className="bg-bg-title">
                {hg.headers.map((h) => (
                  <TableHead key={h.id} style={{ width: h.getSize() }}>
                    {flexRender(h.column.columnDef.header, h.getContext())}
                  </TableHead>
                ))}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {docLoading ? (
              <TableRow>
                <TableCell colSpan={docColumns.length} className="h-48 text-center">
                  <TableEmpty />
                </TableCell>
              </TableRow>
            ) : docs.length === 0 ? (
              <TableRow>
                <TableCell colSpan={docColumns.length} className="h-48 text-center">
                  <TableEmpty description={EMPTY_DATA} />
                </TableCell>
              </TableRow>
            ) : (
              docTable.getRowModel().rows.map((row) => (
                <TableRow key={row.id} className="bg-bg-base border-b border-border-default">
                  {row.getVisibleCells().map((cell) => (
                    <TableCell key={cell.id}>
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </TableCell>
                  ))}
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      <div className="pt-2 border-t border-border-default mt-3">
        <RAGFlowPagination
          current={docPage + 1}
          pageSize={docPageSize}
          total={docTotal}
          onChange={(p) => setDocPage(p - 1)}
        />
      </div>
    </Modal>
  );
};

// ─── Main KB table ─────────────────────────────────────────────────────────────

export default function AdminKnowledgebases() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  const [globalFilter, setGlobalFilter] = useState('');
  const [pageIndex, setPageIndex] = useState(0);
  const [pageSize] = useState(10);
  const [selectedKb, setSelectedKb] = useState<AdminService.Knowledgebase | null>(null);
  const [docModalOpen, setDocModalOpen] = useState(false);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ['admin/kbs', pageIndex, pageSize, globalFilter],
    queryFn: async () => {
      const res = await listAdminKbs({
        keywords: globalFilter,
        page: pageIndex + 1,
        page_size: pageSize,
        orderby: 'create_time',
        desc: true,
      });
      return res?.data?.data;
    },
  });

  const kbs = useMemo(() => data?.kbs ?? [], [data?.kbs]);
  const total = data?.total ?? 0;

  const permissionMutation = useMutation({
    mutationFn: ({ kbId, permission }: { kbId: string; permission: KbPermission }) =>
      updateKbPermission(kbId, permission),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin/kbs'] });
    },
  });

  const handleViewFiles = useCallback((kb: AdminService.Knowledgebase) => {
    setSelectedKb(kb);
    setDocModalOpen(true);
  }, []);

  const columns = useMemo(
    () => [
      columnHelper.accessor('name', {
        header: t('admin.kbName'),
        cell: (info) => (
          <span className="font-medium text-text-primary">{info.getValue()}</span>
        ),
        size: 200,
      }),
      columnHelper.accessor('nickname', {
        header: t('admin.kbOwner'),
        cell: (info) => <span className="text-text-secondary">{info.getValue()}</span>,
        size: 150,
      }),
      columnHelper.accessor('permission', {
        header: t('admin.kbPermission'),
        cell: (info) => (
          <Select
            value={info.getValue() === 'public' ? 'public' : 'team'}
            onValueChange={(val) => {
              permissionMutation.mutate({ kbId: info.row.original.id, permission: val as KbPermission });
            }}
            disabled={permissionMutation.isPending}
          >
            <SelectTrigger className="w-28">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="team">{t('admin.permissionTeam')}</SelectItem>
              <SelectItem value="public">{t('admin.permissionPublic')}</SelectItem>
            </SelectContent>
          </Select>
        ),
        size: 140,
      }),
      columnHelper.accessor('doc_num', {
        header: t('admin.kbDocCount'),
        cell: (info) => <span className="text-text-secondary">{info.getValue()}</span>,
        size: 100,
      }),
      columnHelper.accessor('tenant_id', {
        header: t('admin.kbTenantId'),
        cell: (info) => (
          <span className="text-xs text-text-tertiary font-mono">{info.getValue()}</span>
        ),
        size: 160,
      }),
      columnHelper.display({
        id: 'actions',
        header: '',
        cell: (info) => (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => handleViewFiles(info.row.original)}
          >
            <FileOutlined className="mr-1" />
            {t('admin.viewFiles')}
          </Button>
        ),
        size: 120,
      }),
    ],
    [t, permissionMutation, handleViewFiles],
  );

  const table = useReactTable({
    data: kbs,
    columns,
    state: { globalFilter },
    globalFilterFn,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    manualPagination: true,
    pageCount: Math.ceil(total / pageSize),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
  });

  useEffect(() => {
    setPageIndex(0);
  }, [globalFilter]);

  return (
    <div className="h-full flex flex-col gap-6">
      <Spotlight />
      <Card className="bg-transparent border-none flex-1 flex flex-col overflow-hidden">
        <CardHeader className="flex flex-row items-center justify-between p-4 pb-2">
          <CardTitle className="text-base">{t('admin.knowledgebaseManagement')}</CardTitle>
          <SearchInput
            placeholder={t('common.search')}
            value={globalFilter}
            onChange={(e) => setGlobalFilter(e.target.value)}
            className="w-64"
          />
        </CardHeader>
        <CardContent className="flex-1 overflow-hidden p-4 pt-0">
          <Table>
            <TableHeader>
              {table.getHeaderGroups().map((hg) => (
                <TableRow key={hg.id} className="bg-bg-title">
                  {hg.headers.map((h) => (
                    <TableHead key={h.id} style={{ width: h.getSize() }}>
                      {flexRender(h.column.columnDef.header, h.getContext())}
                    </TableHead>
                  ))}
                </TableRow>
              ))}
            </TableHeader>
            <TableBody>
              {isLoading || isFetching ? (
                <TableRow>
                  <TableCell colSpan={columns.length} className="h-48 text-center">
                    <TableEmpty />
                  </TableCell>
                </TableRow>
              ) : kbs.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={columns.length} className="h-48 text-center">
                    <TableEmpty description={EMPTY_DATA} />
                  </TableCell>
                </TableRow>
              ) : (
                table.getRowModel().rows.map((row) => (
                  <TableRow key={row.id} className="bg-bg-base border-b border-border-default">
                    {row.getVisibleCells().map((cell) => (
                      <TableCell key={cell.id}>
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </TableCell>
                    ))}
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </CardContent>
        <div className="px-4 pb-4">
          <RAGFlowPagination
            current={pageIndex + 1}
            pageSize={pageSize}
            total={total}
            onChange={(p) => setPageIndex(p - 1)}
          />
        </div>
      </Card>

      <DocumentModal kb={selectedKb} open={docModalOpen} onClose={() => setDocModalOpen(false)} />
    </div>
  );
}
