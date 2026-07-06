import { RAGFlowAvatar } from '@/components/ragflow-avatar';
import { Checkbox } from '@/components/ui/checkbox';
import { SearchInput } from '@/components/ui/input';
import { Modal } from '@/components/ui/modal/modal';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { useListTenantCandidateUsers } from '@/hooks/user-setting-hooks';
import { IModalProps } from '@/interfaces/common';
import { ITenantCandidateUser } from '@/interfaces/database/user-setting';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

const AddingUserModal = ({
  visible,
  hideModal,
  loading,
  onOk,
}: IModalProps<string[]>) => {
  const { t } = useTranslation();
  const { data, loading: userLoading } = useListTenantCandidateUsers();
  const [searchText, setSearchText] = useState('');
  const [selectedUserIds, setSelectedUserIds] = useState<string[]>([]);

  const filteredUsers = useMemo(() => {
    const keyword = searchText.trim().toLowerCase();
    if (!keyword) return data;

    return data.filter((user) => {
      return (
        user.nickname.toLowerCase().includes(keyword) ||
        user.email.toLowerCase().includes(keyword)
      );
    });
  }, [data, searchText]);

  const selectedUserIdSet = useMemo(
    () => new Set(selectedUserIds),
    [selectedUserIds],
  );
  const selectableFilteredUsers = useMemo(
    () => filteredUsers.filter((user) => !user.joined),
    [filteredUsers],
  );
  const isAllFilteredSelected =
    selectableFilteredUsers.length > 0 &&
    selectableFilteredUsers.every((user) => selectedUserIdSet.has(user.id));
  const isSomeFilteredSelected = selectableFilteredUsers.some((user) =>
    selectedUserIdSet.has(user.id),
  );

  const toggleUser = (user: ITenantCandidateUser, checked: boolean) => {
    if (user.joined) return;

    setSelectedUserIds((ids) => {
      if (checked) {
        return Array.from(new Set([...ids, user.id]));
      }
      return ids.filter((id) => id !== user.id);
    });
  };

  const toggleFilteredUsers = (checked: boolean) => {
    const filteredIds = selectableFilteredUsers.map((user) => user.id);

    setSelectedUserIds((ids) => {
      if (checked) {
        return Array.from(new Set([...ids, ...filteredIds]));
      }
      return ids.filter((id) => !filteredIds.includes(id));
    });
  };

  const handleOk = () => {
    return onOk?.(selectedUserIds);
  };

  return (
    <Modal
      title={t('setting.invite')}
      open={visible || false}
      onOpenChange={(open) => !open && hideModal?.()}
      onOk={handleOk}
      confirmLoading={loading}
      disabled={selectedUserIds.length === 0}
      okText={`${t('common.add')} (${selectedUserIds.length})`}
      cancelText={t('common.cancel')}
      size="large"
    >
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-4">
          <SearchInput
            className="bg-bg-input border-border-default"
            placeholder={t('common.search')}
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
          />
          <span className="shrink-0 text-sm text-text-secondary">
            {t('setting.selectedUsers', {
              count: selectedUserIds.length,
              defaultValue: '{{count}} selected',
            })}
          </span>
        </div>

        <div className="rounded-lg bg-bg-input scrollbar-auto overflow-hidden border border-border-default">
          <Table rootClassName="max-h-[420px] overflow-auto">
            <TableHeader className="bg-bg-title sticky top-0 z-10">
              <TableRow className="hover:bg-bg-title">
                <TableHead className="h-12 w-12 px-4">
                  <Checkbox
                    checked={
                      isAllFilteredSelected
                        ? true
                        : isSomeFilteredSelected
                          ? 'indeterminate'
                          : false
                    }
                    disabled={selectableFilteredUsers.length === 0}
                    onCheckedChange={(checked) =>
                      toggleFilteredUsers(Boolean(checked))
                    }
                  />
                </TableHead>
                <TableHead className="h-12 px-4">{t('common.name')}</TableHead>
                <TableHead className="h-12 px-4">
                  {t('setting.email')}
                </TableHead>
                <TableHead className="h-12 px-4">
                  {t('setting.role')}
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody className="bg-bg-base">
              {userLoading ? (
                <TableRow>
                  <TableCell colSpan={4} className="h-24 text-center">
                    <div className="flex items-center justify-center">
                      <div className="h-4 w-4 animate-spin rounded-full border-2 border-solid border-current border-r-transparent align-[-0.125em] motion-reduce:animate-[spin_1.5s_linear_infinite]"></div>
                    </div>
                  </TableCell>
                </TableRow>
              ) : filteredUsers.length > 0 ? (
                filteredUsers.map((user) => {
                  const checked = selectedUserIdSet.has(user.id);

                  return (
                    <TableRow key={user.id} className="hover:bg-bg-card">
                      <TableCell className="p-4">
                        <Checkbox
                          checked={checked}
                          disabled={user.joined}
                          onCheckedChange={(checked) =>
                            toggleUser(user, Boolean(checked))
                          }
                        />
                      </TableCell>
                      <TableCell className="p-4">
                        <div className="flex gap-2 items-center">
                          <RAGFlowAvatar
                            isPerson
                            className="size-5"
                            avatar={user.avatar}
                            name={user.nickname}
                          />
                          <span>{user.nickname}</span>
                        </div>
                      </TableCell>
                      <TableCell className="p-4">{user.email}</TableCell>
                      <TableCell className="p-4">
                        {user.joined
                          ? t('setting.alreadyInTeam', {
                              defaultValue: 'Already in team',
                            })
                          : t('setting.normalUser', {
                              defaultValue: 'User',
                            })}
                      </TableCell>
                    </TableRow>
                  );
                })
              ) : (
                <TableRow>
                  <TableCell colSpan={4} className="h-24 text-center">
                    {t('common.noData')}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
      </div>
    </Modal>
  );
};

export default AddingUserModal;
