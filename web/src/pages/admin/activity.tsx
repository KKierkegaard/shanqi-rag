import { useMemo, useState } from 'react';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';

import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from '@tanstack/react-table';
import { useQuery } from '@tanstack/react-query';
import { BarChart3, UsersRound } from 'lucide-react';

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
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import {
  getActivityTeamUserDetail,
  getUserConversation,
  listActivityTeamUsers,
  listActivityTeams,
} from '@/services/admin-service';

import { EMPTY_DATA } from './utils';

const teamColumnHelper =
  createColumnHelper<AdminService.ActivityTeamItem>();
const userColumnHelper =
  createColumnHelper<AdminService.ActivityUserItem>();

function formatNumber(value?: number | null) {
  return Number(value || 0).toLocaleString();
}

function formatDate(value?: string | null) {
  if (!value) return '-';
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

function text(value?: string | number | null) {
  if (value === undefined || value === null || value === '') return '-';
  return String(value);
}

function displayRole(t: TFunction, role?: string | null) {
  if (!role) return '-';
  if (role === 'owner') return t('admin.teamOwner');
  if (role === 'normal') return t('admin.teamMember');
  if (role === 'department_manager') return t('admin.departmentManager');
  return role;
}

export default function AdminActivity() {
  const { t } = useTranslation();
  const [selectedTeam, setSelectedTeam] =
    useState<AdminService.ActivityTeamItem | null>(null);
  const [selectedUser, setSelectedUser] =
    useState<AdminService.ActivityUserItem | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);

  const { data: teams = [], isLoading, isFetching } = useQuery({
    queryKey: ['admin/activity/teams'],
    queryFn: async () => {
      const res = await listActivityTeams();
      return res.data.data;
    },
  });

  const { data: detail, isLoading: detailLoading } = useQuery({
    queryKey: ['admin/activity/team-users', selectedTeam?.tenant_id],
    queryFn: async () => {
      if (!selectedTeam) return null;
      const res = await listActivityTeamUsers(selectedTeam.tenant_id);
      return res.data.data;
    },
    enabled: !!selectedTeam,
  });

  const { data: userDetail, isLoading: userDetailLoading } = useQuery({
    queryKey: [
      'admin/activity/team-user-detail',
      selectedTeam?.tenant_id,
      selectedUser?.user_id,
    ],
    queryFn: async () => {
      if (!selectedTeam || !selectedUser) return null;
      const res = await getActivityTeamUserDetail(
        selectedTeam.tenant_id,
        selectedUser.user_id,
      );
      return res.data.data;
    },
    enabled: !!selectedTeam && !!selectedUser,
  });

  const { data: conversationDetail } = useQuery({
    queryKey: [
      'admin/activity/user-conversation',
      selectedUser?.email,
      conversationId,
    ],
    queryFn: async () => {
      if (!selectedUser?.email || !conversationId) return null;
      const res = await getUserConversation(selectedUser.email, conversationId);
      return res.data.data;
    },
    enabled: !!selectedUser?.email && !!conversationId,
    retry: false,
  });

  const teamColumns = useMemo(
    () => [
      teamColumnHelper.accessor('team_name', {
        header: t('admin.teamName'),
        cell: ({ row }) => (
          <div className="max-w-72">
            <div className="truncate font-medium">
              {row.original.team_name || '-'}
            </div>
            <div className="truncate text-xs text-text-tertiary">
              {row.original.tenant_id}
            </div>
          </div>
        ),
        size: 260,
      }),
      teamColumnHelper.accessor('manager_email', {
        header: t('admin.departmentManager'),
        cell: ({ row }) => (
          <div className="max-w-60">
            <div className="truncate font-medium">
              {row.original.manager_nickname || '-'}
            </div>
            <div className="truncate text-xs text-text-tertiary">
              {row.original.manager_email || row.original.manager_id || '-'}
            </div>
          </div>
        ),
        size: 220,
      }),
      teamColumnHelper.accessor('member_count', {
        header: t('admin.memberCount'),
        cell: ({ cell }) => (
          <Badge variant="secondary">
            <UsersRound className="mr-1 size-3" />
            {formatNumber(cell.getValue())}
          </Badge>
        ),
        size: 120,
      }),
      teamColumnHelper.accessor('model_call_count', {
        header: t('admin.modelCallCount'),
        cell: ({ cell }) => formatNumber(cell.getValue()),
        size: 140,
      }),
      teamColumnHelper.accessor('qa_count', {
        header: t('admin.qaCount'),
        cell: ({ cell }) => formatNumber(cell.getValue()),
        size: 120,
      }),
      teamColumnHelper.accessor('doc_gen_count', {
        header: t('admin.docGenCount'),
        cell: ({ cell }) => formatNumber(cell.getValue()),
        size: 140,
      }),
      teamColumnHelper.accessor('total_tokens', {
        header: t('admin.totalTokens'),
        cell: ({ cell }) => formatNumber(cell.getValue()),
        size: 140,
      }),
      teamColumnHelper.display({
        id: 'actions',
        header: t('admin.actions'),
        cell: ({ row }) => (
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setSelectedTeam(row.original)}
          >
            {t('admin.viewDetail')}
          </Button>
        ),
        size: 100,
      }),
    ],
    [t],
  );

  const userColumns = useMemo(
    () => [
      userColumnHelper.accessor('email', {
        header: t('admin.user'),
        cell: ({ row }) => (
          <div className="max-w-72">
            <div className="truncate font-medium">
              {row.original.nickname || '-'}
            </div>
            <div className="truncate text-xs text-text-tertiary">
              {row.original.email || row.original.user_id}
            </div>
          </div>
        ),
        size: 260,
      }),
      userColumnHelper.accessor('team_role', {
        header: t('admin.teamRole'),
        cell: ({ row }) => displayRole(t, row.original.team_role),
        size: 120,
      }),
      userColumnHelper.accessor('user_role', {
        header: t('admin.role'),
        cell: ({ row }) => displayRole(t, row.original.user_role),
        size: 120,
      }),
      userColumnHelper.accessor('model_call_count', {
        header: t('admin.modelCallCount'),
        cell: ({ cell }) => formatNumber(cell.getValue()),
        size: 140,
      }),
      userColumnHelper.accessor('qa_count', {
        header: t('admin.qaCount'),
        cell: ({ cell }) => formatNumber(cell.getValue()),
        size: 120,
      }),
      userColumnHelper.accessor('doc_gen_count', {
        header: t('admin.docGenCount'),
        cell: ({ cell }) => formatNumber(cell.getValue()),
        size: 140,
      }),
      userColumnHelper.accessor('total_tokens', {
        header: t('admin.totalTokens'),
        cell: ({ cell }) => formatNumber(cell.getValue()),
        size: 140,
      }),
      userColumnHelper.display({
        id: 'actions',
        header: t('admin.actions'),
        cell: ({ row }) => (
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              setSelectedUser(row.original);
              setConversationId(null);
            }}
          >
            {t('admin.viewDetail')}
          </Button>
        ),
        size: 100,
      }),
    ],
    [t],
  );

  const conversationMessages = Array.isArray(conversationDetail?.message)
    ? (conversationDetail?.message as any[])
    : [];

  const teamTable = useReactTable({
    data: teams,
    columns: teamColumns,
    getCoreRowModel: getCoreRowModel(),
  });

  const userTable = useReactTable({
    data: detail?.users ?? [],
    columns: userColumns,
    getCoreRowModel: getCoreRowModel(),
  });

  return (
    <div className="h-full flex flex-col gap-6 overflow-hidden">
      <Spotlight />
      <Card className="bg-transparent border-none flex-1 flex flex-col overflow-hidden">
        <CardHeader className="flex flex-row items-center justify-between p-4 pb-2">
          <CardTitle className="flex items-center gap-2 text-base">
            <BarChart3 className="size-4" />
            {t('admin.activity')}
          </CardTitle>
        </CardHeader>

        <CardContent className="flex-1 overflow-hidden p-4 pt-0">
          <div className="h-full overflow-auto">
            <Table>
              <TableHeader>
                {teamTable.getHeaderGroups().map((headerGroup) => (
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
                      colSpan={teamColumns.length}
                      className="h-48 text-center"
                    >
                      <TableEmpty />
                    </TableCell>
                  </TableRow>
                ) : teams.length === 0 ? (
                  <TableRow>
                    <TableCell
                      colSpan={teamColumns.length}
                      className="h-48 text-center"
                    >
                      <TableEmpty description={EMPTY_DATA} />
                    </TableCell>
                  </TableRow>
                ) : (
                  teamTable.getRowModel().rows.map((row) => (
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
      </Card>

      <Dialog
        open={!!selectedTeam}
        onOpenChange={(open) => {
          if (!open) {
            setSelectedTeam(null);
            setSelectedUser(null);
            setConversationId(null);
          }
        }}
      >
        <DialogContent className="max-w-5xl max-h-[82vh] overflow-hidden flex flex-col">
          <DialogHeader>
            <DialogTitle>
              {t('admin.activityDetail')}:
              {detail?.team_name || selectedTeam?.team_name || '-'}
            </DialogTitle>
          </DialogHeader>
          <div className="flex-1 overflow-auto">
            <Table>
              <TableHeader>
                {userTable.getHeaderGroups().map((headerGroup) => (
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
                {detailLoading ? (
                  <TableRow>
                    <TableCell
                      colSpan={userColumns.length}
                      className="h-40 text-center"
                    >
                      <TableEmpty />
                    </TableCell>
                  </TableRow>
                ) : (detail?.users ?? []).length === 0 ? (
                  <TableRow>
                    <TableCell
                      colSpan={userColumns.length}
                      className="h-40 text-center"
                    >
                      <TableEmpty description={EMPTY_DATA} />
                    </TableCell>
                  </TableRow>
                ) : (
                  userTable.getRowModel().rows.map((row) => (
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
        </DialogContent>
      </Dialog>

      <Dialog
        open={!!selectedUser}
        onOpenChange={(open) => {
          if (!open) {
            setSelectedUser(null);
            setConversationId(null);
          }
        }}
      >
        <DialogContent className="max-w-6xl max-h-[86vh] overflow-hidden flex flex-col">
          <DialogHeader>
            <DialogTitle>
              {t('admin.userActivityDetail')}:
              {selectedUser?.nickname || selectedUser?.email || '-'}
            </DialogTitle>
          </DialogHeader>

          {userDetailLoading ? (
            <div className="h-64 flex items-center justify-center">
              <TableEmpty />
            </div>
          ) : (
            <Tabs defaultValue="qa" className="h-0 grow flex flex-col">
              <TabsList className="p-0 mb-2 gap-4 bg-transparent justify-start">
                <TabsTrigger value="qa">{t('admin.qaRecords')}</TabsTrigger>
                <TabsTrigger value="conversations">
                  {t('admin.conversationHistory')}
                </TabsTrigger>
                <TabsTrigger value="models">{t('admin.modelUsage')}</TabsTrigger>
                <TabsTrigger value="docgen">{t('admin.docGenTasks')}</TabsTrigger>
              </TabsList>

              <TabsContent value="qa" className="h-0 grow">
                <ScrollArea className="h-full">
                  <Table>
                    <TableHeader>
                      <TableRow className="bg-bg-title">
                        <TableHead>{t('admin.question')}</TableHead>
                        <TableHead>{t('admin.activityTime')}</TableHead>
                        <TableHead>{t('admin.conversation')}</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {(userDetail?.qa_records ?? []).length === 0 ? (
                        <TableEmpty columnsLength={3} />
                      ) : (
                        userDetail?.qa_records.map((item) => (
                          <TableRow key={item.id}>
                            <TableCell className="max-w-xl whitespace-pre-wrap">
                              {text(item.question)}
                            </TableCell>
                            <TableCell>{formatDate(item.activity_time)}</TableCell>
                            <TableCell>{text(item.conversation_id)}</TableCell>
                          </TableRow>
                        ))
                      )}
                    </TableBody>
                  </Table>
                </ScrollArea>
              </TabsContent>

              <TabsContent value="conversations" className="h-0 grow">
                <div className="grid h-full grid-cols-[minmax(0,1fr)_minmax(320px,0.9fr)] gap-4">
                  <ScrollArea className="h-full">
                    <Table>
                      <TableHeader>
                        <TableRow className="bg-bg-title">
                          <TableHead>{t('admin.name')}</TableHead>
                          <TableHead>{t('admin.rounds')}</TableHead>
                          <TableHead>{t('admin.lastMessage')}</TableHead>
                          <TableHead>{t('admin.actions')}</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {(userDetail?.conversations ?? []).length === 0 ? (
                          <TableEmpty columnsLength={4} />
                        ) : (
                          userDetail?.conversations.map((item) => (
                            <TableRow key={item.conversation_id}>
                              <TableCell>
                                {item.conversation_name || item.conversation_id}
                              </TableCell>
                              <TableCell>{formatNumber(item.rounds)}</TableCell>
                              <TableCell className="max-w-sm truncate">
                                {text(item.last_content)}
                              </TableCell>
                              <TableCell>
                                <Button
                                  size="sm"
                                  variant="outline"
                                  onClick={() =>
                                    setConversationId(item.conversation_id)
                                  }
                                >
                                  {t('common.preview')}
                                </Button>
                              </TableCell>
                            </TableRow>
                          ))
                        )}
                      </TableBody>
                    </Table>
                  </ScrollArea>
                  <ScrollArea className="h-full rounded-md border border-border-default p-3">
                    {conversationMessages.length === 0 ? (
                      <div className="text-text-secondary">
                        {t('common.noData')}
                      </div>
                    ) : (
                      <div className="space-y-3">
                        {conversationMessages.map((message, idx) => {
                          const content =
                            typeof message?.content === 'string'
                              ? message.content
                              : JSON.stringify(message?.content ?? '', null, 2);
                          return (
                            <div
                              key={message?.id ?? idx}
                              className="rounded-md border border-border-default bg-bg-card p-3"
                            >
                              <Badge variant="secondary">
                                {text(message?.role)}
                              </Badge>
                              <pre className="mt-2 whitespace-pre-wrap break-words text-sm">
                                {content}
                              </pre>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </ScrollArea>
                </div>
              </TabsContent>

              <TabsContent value="models" className="h-0 grow">
                <ScrollArea className="h-full">
                  <Table>
                    <TableHeader>
                      <TableRow className="bg-bg-title">
                        <TableHead>{t('admin.modelName')}</TableHead>
                        <TableHead>{t('admin.modelType')}</TableHead>
                        <TableHead>{t('admin.usedTokens')}</TableHead>
                        <TableHead>{t('admin.callTime')}</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {(userDetail?.model_usage ?? []).length === 0 ? (
                        <TableEmpty columnsLength={4} />
                      ) : (
                        userDetail?.model_usage.map((item, index) => (
                          <TableRow key={`${item.call_time}-${index}`}>
                            <TableCell>{text(item.model_name)}</TableCell>
                            <TableCell>{text(item.model_type)}</TableCell>
                            <TableCell>{formatNumber(item.used_tokens)}</TableCell>
                            <TableCell>{formatDate(item.call_time)}</TableCell>
                          </TableRow>
                        ))
                      )}
                    </TableBody>
                  </Table>
                </ScrollArea>
              </TabsContent>

              <TabsContent value="docgen" className="h-0 grow">
                <ScrollArea className="h-full">
                  <Table>
                    <TableHeader>
                      <TableRow className="bg-bg-title">
                        <TableHead>{t('admin.topic')}</TableHead>
                        <TableHead>{t('admin.docType')}</TableHead>
                        <TableHead>{t('admin.status')}</TableHead>
                        <TableHead>{t('admin.currentStep')}</TableHead>
                        <TableHead>{t('admin.createDate')}</TableHead>
                        <TableHead>{t('admin.generatedFile')}</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {(userDetail?.doc_gen_tasks ?? []).length === 0 ? (
                        <TableEmpty columnsLength={6} />
                      ) : (
                        userDetail?.doc_gen_tasks.map((item) => (
                          <TableRow key={item.task_id}>
                            <TableCell className="max-w-sm whitespace-pre-wrap">
                              {text(item.topic)}
                            </TableCell>
                            <TableCell>{text(item.doc_type_name)}</TableCell>
                            <TableCell>{text(item.status)}</TableCell>
                            <TableCell className="max-w-xs truncate">
                              {text(item.current_step || item.error)}
                            </TableCell>
                            <TableCell>{formatDate(item.created_at)}</TableCell>
                            <TableCell>{text(item.output_filename)}</TableCell>
                          </TableRow>
                        ))
                      )}
                    </TableBody>
                  </Table>
                </ScrollArea>
              </TabsContent>
            </Tabs>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
