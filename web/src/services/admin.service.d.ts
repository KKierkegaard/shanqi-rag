declare module AdminService {
  export type LoginData = {
    access_token: string;
    avatar: unknown;
    color_schema: 'Bright' | 'Dark';
    create_date: string;
    create_time: number;
    email: string;
    id: string;
    is_active: '0' | '1';
    is_anonymous: '0' | '1';
    is_authenticated: '0' | '1';
    is_superuser: boolean;
    language: string;
    last_login_time: string;
    login_channel: unknown;
    nickname: string;
    password: string;
    status: '0' | '1';
    timezone: string;
    update_date: [string];
    update_time: [number];
  };

  export type ListUsersItem = {
    create_date: string;
    email: string;
    is_active: '0' | '1';
    is_superuser: boolean;
    role: string;
    nickname: string;
  };

  export type UserDetail = {
    avatar?: string;
    create_date: string;
    email: string;
    is_active: '0' | '1';
    is_anonymous: '0' | '1';
    is_superuser: boolean;
    language: string;
    last_login_time: string;
    login_channel: unknown;
    status: '0' | '1';
    update_date: string;
    role: string;
  };

  export type ListUserDatasetItem = {
    avatar?: string;
    chunk_num: number;
    create_date: string;
    doc_num: number;
    language: string;
    name: string;
    permission: string;
    status: '0' | '1';
    token_num: number;
    update_date: string;
  };

  export type ListUserAgentItem = {
    avatar?: string;
    canvas_category: 'agent';
    permission: 'string';
    title: string;
  };

  export type ListUserLoginHistoryItem = {
    login_time: string;
    login_channel: string | null;
    ip_address: string | null;
    user_agent: string | null;
  };

  export type ListUserModelUsageItem = {
    model_name: string;
    model_type: string;
    used_tokens: number;
    call_time: string;
    dialog_id: string | null;
    kb_id: string | null;
    call_count?: number;
    total_tokens?: number;
  };

  export type ListUserConversationItem = {
    conversation_id: string;
    dialog_id: string;
    dialog_name: string | null;
    conversation_name: string | null;
    rounds: number;
    last_role: string | null;
    last_content: string | null;
    create_date: string | null;
    update_date: string | null;
  };

  export type UserConversationDetail = {
    id: string;
    dialog_id: string;
    name: string | null;
    user_id: string | null;
    message: any;
    reference: any;
    create_date: string | null;
    update_date: string | null;
  };

  export type ConversationFeedbackItem = {
    id: string;
    user_id: string | null;
    user_email: string | null;
    user_nickname: string | null;
    dialog_id: string | null;
    dialog_name: string | null;
    conversation_id: string;
    conversation_name: string | null;
    message_id: string;
    question: string | null;
    answer: string | null;
    thumbup: boolean;
    feedback: string | null;
    create_date: string | null;
    update_date: string | null;
    create_time: number | null;
    update_time: number | null;
  };

  export type ActivityTeamItem = {
    tenant_id: string;
    team_name: string | null;
    manager_id: string | null;
    manager_email: string | null;
    manager_nickname: string | null;
    member_count: number;
    model_call_count: number;
    qa_count: number;
    doc_gen_count: number;
    total_tokens: number;
  };

  export type ActivityUserItem = {
    user_id: string;
    email: string | null;
    nickname: string | null;
    user_role: string | null;
    team_role: string | null;
    model_call_count: number;
    qa_count: number;
    doc_gen_count: number;
    total_tokens: number;
  };

  export type ActivityTeamUsers = {
    tenant_id: string;
    team_name: string | null;
    users: ActivityUserItem[];
    total: number;
  };

  export type ActivityQaRecord = {
    id: string;
    tenant_id: string | null;
    dialog_id: string | null;
    conversation_id: string | null;
    message_id: string | null;
    question: string | null;
    activity_time: string | null;
  };

  export type ActivityDocGenTask = {
    task_id: string;
    doc_type: string;
    doc_type_name: string;
    topic: string;
    status: string;
    progress: number;
    current_step: string;
    llm_id: string;
    reference_names: string[];
    output_filename: string;
    file_size: number;
    error: string;
    created_at: string | null;
  };

  export type ActivityUserDetail = {
    user: ActivityUserItem;
    model_usage: ListUserModelUsageItem[];
    qa_records: ActivityQaRecord[];
    conversations: ListUserConversationItem[];
    doc_gen_tasks: ActivityDocGenTask[];
  };

  export type TaskExectorHeartbeatItem = {
    name: string;
    boot_at: string;
    now: string;
    ip_address: string;
    current: Record<string, object>;
    done: number;
    failed: number;
    lag: number;
    pending: number;
    pid: number;
  };

  export type TaskExecutorInfo = Record<string, TaskExectorHeartbeatItem[]>;

  export type ListServicesItem = {
    extra: Record<string, unknown>;
    host: string;
    id: number;
    name: string;
    port: number;
    service_type: string;
    status: 'alive' | 'timeout' | 'fail';
  };

  export type ServiceDetail =
    | {
        service_name: string;
        status: 'alive' | 'timeout';
        message: string | Record<string, any> | Record<string, any>[];
      }
    | {
        service_name: 'task_executor';
        status: 'alive' | 'timeout';
        message: AdminService.TaskExecutorInfo;
      };

  export type PermissionData = {
    enable: boolean;
    read: boolean;
    write: boolean;
    share: boolean;
  };

  export type ListRoleItem = {
    id: string;
    role_name: string;
    description: string;
    create_date: string;
    update_date: string;
  };

  export type ListRoleItemWithPermission = ListRoleItem & {
    permissions: Record<string, PermissionData>;
  };

  export type RoleDetailWithPermission = {
    role: {
      id: string;
      name: string;
      description: string;
    };
    permissions: Record<string, PermissionData>;
  };

  export type RoleDetail = {
    id: string;
    name: string;
    descrtiption: string;
    create_date: string;
    update_date: string;
  };

  export type AssignRolePermissionsInput = Record<
    string,
    Partial<PermissionData>
  >;
  export type RevokeRolePermissionInput = AssignRolePermissionsInput;

  export type UserDetailWithPermission = {
    user: {
      id: string;
      username: string;
      role: string;
    };
    role_permissions: Record<string, PermissionData>;
  };

  export type ResourceType = {
    resource_types: string[];
  };

  export type ListWhitelistItem = {
    id: number;
    email: string;
    create_date: string;
    createt_time: number;
    update_date: string;
    update_time: number;
  };

  export type LLMModel = {
    id: string;
    factory: string;
    model_type: string;
    model_name: string;
    api_key: string | null;
    base_url: string | null;
    max_tokens: number;
    status: string;
    create_date: string;
    distributed?: number;
    total_users?: number;
  };

  export type LLMFactories = 'tongyiqianwen' | 'ollama' | 'vllm' | 'gpushack';
  export type LLMModelTypes = 'llm' | 'embedding' | 'rerank';

  export interface Knowledgebase {
    id: string;
    avatar?: unknown;
    name: string;
    language: string;
    description: string;
    tenant_id: string;
    permission: 'me' | 'team' | 'public';
    doc_num: number;
    chunk_num: number;
    token_num: number;
    parser_id: string;
    embd_id: string;
    nickname: string;
    tenant_avatar?: unknown;
    update_time: number;
    create_time: number;
  }

  export interface KnowledgebaseDocument {
    id: string;
    name: string;
    type: string;
    size: number;
    token_num: number;
    chunk_num: number;
    run: string;
    status: string;
    thumbnail?: string;
    source_type: string;
    progress: number;
    progress_msg: string;
    create_time: number;
    update_time: number;
    create_date: string;
    update_date: string;
    kb_id: string;
    location: string;
    suffix: string;
    created_by: string;
    nickname: string;
    parser_id: string;
    pipeline_id?: string;
    pipeline_name?: string;
    encrypted_upload?: boolean;
    meta_fields?: Record<string, unknown>;
    process_begin_at?: string;
    process_duration: number;
  }
}
