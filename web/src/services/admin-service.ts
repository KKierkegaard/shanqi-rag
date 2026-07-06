import { message, notification } from 'antd';
import axios from 'axios';
import { history } from 'umi';

import { Authorization } from '@/constants/authorization';
import i18n from '@/locales/config';
import { Routes } from '@/routes';
import api from '@/utils/api';
import authorizationUtil, {
  getAuthorization,
} from '@/utils/authorization-util';
import { convertTheKeysOfTheObjectToSnake } from '@/utils/common-util';
import { ResultCode, RetcodeMessage } from '@/utils/request';

const request = axios.create({
  timeout: 300000,
});

request.interceptors.request.use((config) => {
  const data = convertTheKeysOfTheObjectToSnake(config.data);
  const params = convertTheKeysOfTheObjectToSnake(config.params) as any;

  const newConfig = { ...config, data, params };

  // @ts-ignore
  if (!newConfig.skipToken) {
    newConfig.headers.set(Authorization, getAuthorization());
  }

  return newConfig;
});

request.interceptors.response.use(
  (response) => {
    if (response.config.responseType === 'blob') {
      return response;
    }

    const { data } = response ?? {};

    if (data?.code === 100) {
      message.error(data?.message);
    } else if (data?.code === 401) {
      notification.error({
        message: data?.message,
        description: data?.message,
        duration: 3,
      });

      authorizationUtil.removeAll();
      history.push(Routes.Admin);
    } else if (data?.code && data.code !== 0) {
      notification.error({
        message: `${i18n.t('message.hint')}: ${data?.code}`,
        description: data?.message,
        duration: 3,
      });
    }

    return response;
  },
  (error) => {
    const { response, message } = error;
    const { data } = response ?? {};

    if (error.message === 'Failed to fetch') {
      notification.error({
        description: i18n.t('message.networkAnomalyDescription'),
        message: i18n.t('message.networkAnomaly'),
      });
    } else if (data?.code === 100) {
      message.error(data?.message);
    } else if (response.status === 401 || data?.code === 401) {
      notification.error({
        message: data?.message || response.statusText,
        description:
          data?.message || RetcodeMessage[response?.status as ResultCode],
        duration: 3,
      });

      authorizationUtil.removeAll();
      history.push(Routes.Admin);
    } else if (data?.code && data.code !== 0) {
      notification.error({
        message: `${i18n.t('message.hint')}: ${data?.code}`,
        description: data?.message,
        duration: 3,
      });
    } else if (response.status) {
      notification.error({
        message: `${i18n.t('message.requestError')} ${response.status}: ${response.config.url}`,
        description:
          RetcodeMessage[response.status as ResultCode] || response.statusText,
      });
    } else if (response.status === 413 || response?.status === 504) {
      message.error(RetcodeMessage[response?.status as ResultCode]);
    }

    throw error;
  },
);

const {
  adminLogin,
  adminLogout,
  adminListUsers,
  adminCreateUser,
  adminGetUserDetails,
  adminUpdateUserStatus,
  adminUpdateUserPassword,
  adminDeleteUser,
  adminListUserDatasets,
  adminListUserAgents,
  adminListUserLoginHistory,
  adminListUserModelUsage,
  adminListUserConversations,
  adminGetUserConversation,
  adminExportUserConversations,
  adminListConversationFeedback,
  adminActivityTeams,
  adminActivityTeamUsers,
  adminActivityTeamUserDetail,

  adminListServices,
  adminShowServiceDetails,

  adminListRoles,
  adminListRolesWithPermission,
  adminCreateRole,
  adminDeleteRole,
  adminUpdateRoleDescription,
  adminGetRolePermissions,
  adminAssignRolePermissions,
  adminRevokeRolePermissions,

  adminGetUserPermissions,
  adminUpdateUserRole,

  adminListResources,

  adminListWhitelist,
  adminCreateWhitelistEntry,
  adminUpdateWhitelistEntry,
  adminDeleteWhitelistEntry,
  adminImportWhitelist,

  adminGetSystemVersion,

  adminListLLMs,
  adminAddLLM,
  adminUpdateLLM,
  adminDeleteLLM,
  adminToggleLLMStatus,
  adminTestLLM,
  adminDistributeLLM,
  adminDistributeLLMStatus,
} = api;

type ResponseData<D = NonNullable<unknown>> = {
  code: number;
  message: string;
  data: D;
};

export const login = (params: { email: string; password: string }) =>
  request.post<ResponseData<AdminService.LoginData>>(adminLogin, params);
export const logout = () => request.post<ResponseData<boolean>>(adminLogout);
export const listUsers = () =>
  request.get<ResponseData<AdminService.ListUsersItem[]>>(adminListUsers, {});

export const createUser = (
  email: string,
  nickname: string,
  password: string,
  role?: string,
) =>
  request.post<ResponseData<boolean>>(adminCreateUser, {
    username: email,
    nickname,
    password,
    role,
  });
export const getUserDetails = (email: string) =>
  request.get<ResponseData<[AdminService.UserDetail]>>(
    adminGetUserDetails(email),
  );
export const listUserDatasets = (email: string) =>
  request.get<ResponseData<AdminService.ListUserDatasetItem[]>>(
    adminListUserDatasets(email),
  );
export const listUserAgents = (email: string) =>
  request.get<ResponseData<AdminService.ListUserAgentItem[]>>(
    adminListUserAgents(email),
  );
export const listUserLoginHistory = (email: string, limit = 100, offset = 0) =>
  request.get<ResponseData<{ data: AdminService.ListUserLoginHistoryItem[]; total: number }>>(
    adminListUserLoginHistory(email),
    { params: { limit, offset } },
  );
export const listUserModelUsage = (email: string, limit = 100, offset = 0, summary = false) =>
  request.get<ResponseData<{ data: AdminService.ListUserModelUsageItem[]; total: number }>>(
    adminListUserModelUsage(email),
    { params: { limit, offset, summary: summary.toString() } },
  );
export const listUserConversations = (email: string, limit = 100, offset = 0) =>
  request.get<ResponseData<{ data: AdminService.ListUserConversationItem[]; total: number }>>(
    adminListUserConversations(email),
    { params: { limit, offset } },
  );
export const getUserConversation = (email: string, conversationId: string) =>
  request.get<ResponseData<AdminService.UserConversationDetail>>(
    adminGetUserConversation(email, conversationId),
  );
export const exportUserConversations = (email: string) =>
  request.get(adminExportUserConversations(email), {
    responseType: 'blob',
  });
export const listConversationFeedback = (params?: {
  page?: number;
  page_size?: number;
  keywords?: string;
  feedback_type?: 'all' | 'up' | 'down' | '';
}) =>
  request.get<ResponseData<{ data: AdminService.ConversationFeedbackItem[]; total: number }>>(
    adminListConversationFeedback,
    {
      params: {
        page: params?.page ?? 1,
        page_size: params?.page_size ?? 20,
        keywords: params?.keywords ?? '',
        feedback_type:
          params?.feedback_type && params.feedback_type !== 'all'
            ? params.feedback_type
            : '',
      },
    },
  );
export const listActivityTeams = () =>
  request.get<ResponseData<AdminService.ActivityTeamItem[]>>(adminActivityTeams);
export const listActivityTeamUsers = (tenantId: string) =>
  request.get<ResponseData<AdminService.ActivityTeamUsers>>(
    adminActivityTeamUsers(tenantId),
  );
export const getActivityTeamUserDetail = (tenantId: string, userId: string) =>
  request.get<ResponseData<AdminService.ActivityUserDetail>>(
    adminActivityTeamUserDetail(tenantId, userId),
  );
export const updateUserStatus = (email: string, status: 'on' | 'off') =>
  request.put(adminUpdateUserStatus(email), { activate_status: status });
export const updateUserPassword = (email: string, password: string) =>
  request.put(adminUpdateUserPassword(email), { new_password: password });
export const deleteUser = (email: string) =>
  request.delete(adminDeleteUser(email));

export const listServices = () =>
  request.get<ResponseData<AdminService.ListServicesItem[]>>(adminListServices);
export const showServiceDetails = (serviceId: number) =>
  request.get<ResponseData<AdminService.ServiceDetail>>(
    adminShowServiceDetails(String(serviceId)),
  );

export const createRole = (params: {
  roleName: string;
  description?: string;
}) =>
  request.post<ResponseData<AdminService.RoleDetail>>(adminCreateRole, params);
export const updateRoleDescription = (role: string, description: string) =>
  request.put<ResponseData<AdminService.RoleDetail>>(
    adminUpdateRoleDescription(role),
    { description },
  );
export const deleteRole = (role: string) =>
  request.delete<ResponseData<ResponseData<never>>>(adminDeleteRole(role));
export const listRoles = () =>
  request.get<
    ResponseData<{ roles: AdminService.ListRoleItem[]; total: number }>
  >(adminListRoles);
export const listRolesWithPermission = () =>
  request.get<
    ResponseData<{
      roles: AdminService.ListRoleItemWithPermission[];
      total: number;
    }>
  >(adminListRolesWithPermission);
export const getRolePermissions = (role: string) =>
  request.get<ResponseData<AdminService.RoleDetailWithPermission>>(
    adminGetRolePermissions(role),
  );
export const assignRolePermissions = (
  role: string,
  permissions: Partial<AdminService.AssignRolePermissionsInput>,
) =>
  request.post<ResponseData<never>>(adminAssignRolePermissions(role), {
    new_permissions: permissions,
  });
export const revokeRolePermissions = (
  role: string,
  permissions: Partial<AdminService.RevokeRolePermissionInput>,
) =>
  request.delete<ResponseData<never>>(adminRevokeRolePermissions(role), {
    data: { revoke_permissions: permissions },
  });

export const updateUserRole = (username: string, role: string) =>
  request.put<ResponseData<never>>(adminUpdateUserRole(username), {
    role,
  });
export const getUserPermissions = (username: string) =>
  request.get<ResponseData<AdminService.UserDetailWithPermission>>(
    adminGetUserPermissions(username),
  );
export const listResources = () =>
  request.get<ResponseData<AdminService.ResourceType>>(adminListResources);

export const listWhitelist = () =>
  request.get<
    ResponseData<{
      total: number;
      white_list: AdminService.ListWhitelistItem[];
    }>
  >(adminListWhitelist);

export const createWhitelistEntry = (email: string) =>
  request.post<ResponseData<never>>(adminCreateWhitelistEntry, { email });

export const updateWhitelistEntry = (id: number, email: string) =>
  request.put<ResponseData<never>>(adminUpdateWhitelistEntry(id), { email });

export const deleteWhitelistEntry = (email: string) =>
  request.delete<ResponseData<never>>(adminDeleteWhitelistEntry(email));

export const importWhitelistFromExcel = (file: File) => {
  const fd = new FormData();

  fd.append('file', file);

  return request.post<ResponseData<never>>(adminImportWhitelist, fd);
};

export const getSystemVersion = () =>
  request.get<ResponseData<{ version: string }>>(adminGetSystemVersion);

export const listLLMs = () =>
  request.get<ResponseData<AdminService.LLMModel[]>>(adminListLLMs);

export const addLLM = (params: {
  factory: string;
  model_type: string;
  model_name: string;
  api_key?: string;
  base_url?: string;
  max_tokens?: number;
}) => request.post<ResponseData<AdminService.LLMModel>>(adminAddLLM, params);

export const updateLLM = (
  id: string,
  params: {
    factory: string;
    model_type: string;
    model_name: string;
    api_key?: string;
    base_url?: string;
    max_tokens?: number;
  },
) =>
  request.put<ResponseData<AdminService.LLMModel>>(adminUpdateLLM(id), params);

export const deleteLLM = (id: string) =>
  request.delete<ResponseData<{ deleted: boolean }>>(adminDeleteLLM(id));

export const toggleLLMStatus = (id: string) =>
  request.put<ResponseData<AdminService.LLMModel>>(
    adminToggleLLMStatus(id),
  );

export const testLLM = (params: {
  factory: string;
  model_type: string;
  model_name: string;
  api_key?: string;
  base_url?: string;
  max_tokens?: number;
}) => request.post<ResponseData<{ ok: boolean }>>(adminTestLLM, params);

export const distributeLLM = (id: string) =>
  request.post<ResponseData<{ created: number; updated: number; total_users: number }>>(
    adminDistributeLLM(id),
  );

export const getDistributeStatus = (id: string) =>
  request.get<ResponseData<{ total_users: number; distributed: number }>>(
    adminDistributeLLMStatus(id),
  );

// ─────────────────────────────────────────────────────────────────────────────
// Admin KB management
// ─────────────────────────────────────────────────────────────────────────────

export const listAdminKbs = (params: {
  keywords?: string;
  page?: number;
  page_size?: number;
  orderby?: string;
  desc?: boolean;
}) =>
  request.post<ResponseData<{ kbs: AdminService.Knowledgebase[]; total: number }>>(
    api.admin_kb_list,
    {},
    { params },
  );

export const updateKbPermission = (kbId: string, permission: 'me' | 'team' | 'public') =>
  request.post<ResponseData<boolean>>(api.admin_kb_update_permission, {
    kb_id: kbId,
    permission,
  });

export const listAdminKbDocuments = (kbId: string, params?: {
  keywords?: string;
  page?: number;
  page_size?: number;
  orderby?: string;
  desc?: boolean;
}) =>
  request.post<ResponseData<{ docs: AdminService.KnowledgebaseDocument[]; total: number }>>(
    api.admin_document_list,
    {},
    {
      params: {
        kb_id: kbId,
        keywords: params?.keywords ?? '',
        page: params?.page ?? 1,
        page_size: params?.page_size ?? 20,
        orderby: params?.orderby ?? 'create_time',
        desc: params?.desc ?? true,
      },
    },
  );

export const downloadAdminKbAllFiles = async (kbId: string, kbName?: string) => {
  const authorization = getAuthorization();
  if (!authorization) {
    throw new Error('Admin not authenticated');
  }

  const response = await fetch(api.admin_document_download(kbId), {
    method: 'GET',
    headers: {
      'Authorization': authorization,
    },
  });

  if (!response.ok) {
    throw new Error(await readDownloadError(response));
  }

  const blob = await response.blob();
  const filename =
    getDownloadFilename(response.headers.get('Content-Disposition')) ||
    `${sanitizeDownloadName(kbName || kbId)}_files.zip`;
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
};

export const downloadAdminKbSingleFile = async (docId: string, docName?: string) => {
  const authorization = getAuthorization();
  if (!authorization) {
    throw new Error('Admin not authenticated');
  }

  const response = await fetch(api.admin_document_download_file(docId), {
    method: 'GET',
    headers: {
      'Authorization': authorization,
    },
  });

  if (!response.ok) {
    throw new Error(await readDownloadError(response));
  }

  const blob = await response.blob();
  const filename =
    getDownloadFilename(response.headers.get('Content-Disposition')) ||
    sanitizeDownloadName(docName || `${docId}.bin`);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
};

async function readDownloadError(response: Response) {
  try {
    const contentType = response.headers.get('Content-Type') || '';
    if (contentType.includes('application/json')) {
      const data = await response.json();
      return data?.message || 'Download failed';
    }
    const text = await response.text();
    return text || 'Download failed';
  } catch {
    return 'Download failed';
  }
}

function sanitizeDownloadName(name: string) {
  return name.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_');
}

function getDownloadFilename(disposition?: string | null) {
  if (!disposition) return '';
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  if (encoded) {
    try {
      return decodeURIComponent(encoded);
    } catch {
      return encoded;
    }
  }
  const plain = disposition.match(/filename="?([^";]+)"?/i)?.[1];
  return plain || '';
}
