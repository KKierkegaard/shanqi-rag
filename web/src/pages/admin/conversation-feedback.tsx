import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from '@tanstack/react-table';
import { useQuery } from '@tanstack/react-query';
import { ThumbsDown, ThumbsUp } from 'lucide-react';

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
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { SearchInput } from '@/components/ui/input';
import { RAGFlowPagination } from '@/components/ui/ragflow-pagination';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { listConversationFeedback } from '@/services/admin-service';
import { EMPTY_DATA } from './utils';

const columnHelper = createColumnHelper<AdminService.ConversationFeedbackItem>();

function truncateText(text?: string | null, maxLength = 120) {
  const normalized = (text || '').replace(/\s+/g, ' ').trim();
  if (normalized.length <= maxLength) return normalized;
  return `${normalized.slice(0, maxLength)}...`;
}

function formatDate(value?: string | null) {
  if (!value) return '-';
  return value.replace('T', ' ').replace(/\.\d+$/, '');
}

export default function AdminConversationFeedback() {
  const { t } = useTranslation();
  const [keywords, setKeywords] = useState('');
  const [feedbackType, setFeedbackType] = useState<'all' | 'up' | 'down'>(
    'all',
  );
  const [pageIndex, setPageIndex] = useState(0);
  const [pageSize] = useState(10);
  const [selected, setSelected] =
    useState<AdminService.ConversationFeedbackItem | null>(null);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: [
      'admin/conversation-feedback',
      pageIndex,
      pageSize,
      keywords,
      feedbackType,
    ],
    queryFn: async () => {
      const res = await listConversationFeedback({
        page: pageIndex + 1,
        page_size: pageSize,
        keywords,
        feedback_type: feedbackType,
      });
      return res.data.data;
    },
  });

  const rows = data?.data ?? [];
  const total = data?.total ?? 0;

  const columns = useMemo(
    () => [
      columnHelper.display({
        id: 'type',
        header: t('admin.feedbackType'),
        cell: ({ row }) =>
          row.original.thumbup ? (
            <Badge className="bg-green-100 text-green-800">
              <ThumbsUp className="mr-1 size-3" />
              {t('admin.thumbUp')}
            </Badge>
          ) : (
            <Badge className="bg-red-100 text-red-800">
              <ThumbsDown className="mr-1 size-3" />
              {t('admin.thumbDown')}
            </Badge>
          ),
        size: 100,
      }),
      columnHelper.accessor('user_email', {
        header: t('admin.user'),
        cell: ({ row }) => (
          <div className="max-w-48">
            <div className="truncate font-medium">
              {row.original.user_nickname || '-'}
            </div>
            <div className="truncate text-xs text-text-tertiary">
              {row.original.user_email || row.original.user_id || '-'}
            </div>
          </div>
        ),
        size: 180,
      }),
      columnHelper.accessor('dialog_name', {
        header: t('admin.chatAssistant'),
        cell: ({ row }) => (
          <div className="max-w-48 truncate">
            {row.original.dialog_name || row.original.dialog_id || '-'}
          </div>
        ),
        size: 180,
      }),
      columnHelper.accessor('question', {
        header: t('admin.feedbackQuestion'),
        cell: ({ cell }) => (
          <span className="text-text-secondary">
            {truncateText(cell.getValue(), 100) || '-'}
          </span>
        ),
        size: 260,
      }),
      columnHelper.accessor('answer', {
        header: t('admin.feedbackAnswer'),
        cell: ({ cell }) => (
          <span className="text-text-secondary">
            {truncateText(cell.getValue(), 120) || '-'}
          </span>
        ),
        size: 320,
      }),
      columnHelper.accessor('feedback', {
        header: t('admin.feedbackReason'),
        cell: ({ cell }) => (
          <span className="text-text-secondary">
            {truncateText(cell.getValue(), 80) || '-'}
          </span>
        ),
        size: 200,
      }),
      columnHelper.accessor('update_date', {
        header: t('admin.time'),
        cell: ({ cell }) => (
          <span className="text-sm text-text-tertiary">
            {formatDate(cell.getValue())}
          </span>
        ),
        size: 160,
      }),
      columnHelper.display({
        id: 'actions',
        header: t('admin.actions'),
        cell: ({ row }) => (
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setSelected(row.original)}
          >
            {t('admin.viewDetail')}
          </Button>
        ),
        size: 100,
      }),
    ],
    [t],
  );

  const table = useReactTable({
    data: rows,
    columns,
    getCoreRowModel: getCoreRowModel(),
    manualPagination: true,
    pageCount: Math.ceil(total / pageSize),
  });

  return (
    <div className="h-full flex flex-col gap-6 overflow-hidden">
      <Spotlight />
      <Card className="bg-transparent border-none flex-1 flex flex-col overflow-hidden">
        <CardHeader className="flex flex-row items-center justify-between p-4 pb-2">
          <CardTitle className="text-base">
            {t('admin.conversationFeedback')}
          </CardTitle>
          <div className="flex items-center gap-3">
            <Select
              value={feedbackType}
              onValueChange={(value) => {
                setFeedbackType(value as 'all' | 'up' | 'down');
                setPageIndex(0);
              }}
            >
              <SelectTrigger className="w-32">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">{t('admin.all')}</SelectItem>
                <SelectItem value="up">{t('admin.thumbUp')}</SelectItem>
                <SelectItem value="down">{t('admin.thumbDown')}</SelectItem>
              </SelectContent>
            </Select>
            <SearchInput
              placeholder={t('common.search')}
              value={keywords}
              onChange={(e) => {
                setKeywords(e.target.value);
                setPageIndex(0);
              }}
              className="w-64"
            />
          </div>
        </CardHeader>

        <CardContent className="flex-1 overflow-hidden p-4 pt-0">
          <div className="h-full overflow-auto">
            <Table>
              <TableHeader>
                {table.getHeaderGroups().map((headerGroup) => (
                  <TableRow key={headerGroup.id} className="bg-bg-title">
                    {headerGroup.headers.map((header) => (
                      <TableHead
                        key={header.id}
                        style={{ width: header.getSize() }}
                      >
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
                {isLoading || isFetching ? (
                  <TableRow>
                    <TableCell
                      colSpan={columns.length}
                      className="h-48 text-center"
                    >
                      <TableEmpty />
                    </TableCell>
                  </TableRow>
                ) : rows.length === 0 ? (
                  <TableRow>
                    <TableCell
                      colSpan={columns.length}
                      className="h-48 text-center"
                    >
                      <TableEmpty description={EMPTY_DATA} />
                    </TableCell>
                  </TableRow>
                ) : (
                  table.getRowModel().rows.map((row) => (
                    <TableRow
                      key={row.id}
                      className="bg-bg-base border-b border-border-default"
                    >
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
                )}
              </TableBody>
            </Table>
          </div>
        </CardContent>
        <div className="px-4 pb-4">
          <RAGFlowPagination
            current={pageIndex + 1}
            pageSize={pageSize}
            total={total}
            onChange={(page) => setPageIndex(page - 1)}
            showSizeChanger={false}
          />
        </div>
      </Card>

      <Dialog open={!!selected} onOpenChange={(open) => !open && setSelected(null)}>
        <DialogContent className="max-w-3xl max-h-[80vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{t('admin.feedbackDetail')}</DialogTitle>
          </DialogHeader>
          {selected && (
            <div className="space-y-4 text-sm">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <div className="text-text-tertiary">{t('admin.user')}</div>
                  <div>{selected.user_email || selected.user_id || '-'}</div>
                </div>
                <div>
                  <div className="text-text-tertiary">{t('admin.time')}</div>
                  <div>{formatDate(selected.update_date)}</div>
                </div>
                <div>
                  <div className="text-text-tertiary">
                    {t('admin.chatAssistant')}
                  </div>
                  <div>{selected.dialog_name || selected.dialog_id || '-'}</div>
                </div>
                <div>
                  <div className="text-text-tertiary">
                    {t('admin.conversation')}
                  </div>
                  <div>
                    {selected.conversation_name ||
                      selected.conversation_id ||
                      '-'}
                  </div>
                </div>
              </div>

              <section>
                <h3 className="mb-2 font-medium">
                  {t('admin.feedbackQuestion')}
                </h3>
                <div className="whitespace-pre-wrap rounded border border-border p-3">
                  {selected.question || '-'}
                </div>
              </section>
              <section>
                <h3 className="mb-2 font-medium">
                  {t('admin.feedbackAnswer')}
                </h3>
                <div className="whitespace-pre-wrap rounded border border-border p-3">
                  {selected.answer || '-'}
                </div>
              </section>
              <section>
                <h3 className="mb-2 font-medium">
                  {t('admin.feedbackReason')}
                </h3>
                <div className="whitespace-pre-wrap rounded border border-border p-3">
                  {selected.feedback || '-'}
                </div>
              </section>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
