import { FormFieldType } from '@/components/dynamic-form';
import SvgIcon from '@/components/svg-icon';
import { t } from 'i18next';
import GoogleDriveTokenField from './component/google-drive-token-field';

export enum DataSourceKey {
  CONFLUENCE = 'confluence',
  S3 = 's3',
  NOTION = 'notion',
  DISCORD = 'discord',
  GOOGLE_DRIVE = 'google_drive',
  MOODLE = 'moodle',
  JIRA = 'jira',
  WEBDAV = 'webdav',
  DROPBOX = 'dropbox',
}

export const DataSourceInfo = {
  [DataSourceKey.S3]: {
    name: 'S3',
    description: t(`setting.${DataSourceKey.S3}Description`),
    icon: <SvgIcon name={'data-source/s3'} width={38} />,
  },
  [DataSourceKey.NOTION]: {
    name: 'Notion',
    description: t(`setting.${DataSourceKey.NOTION}Description`),
    icon: <SvgIcon name={'data-source/notion'} width={38} />,
  },
  [DataSourceKey.DISCORD]: {
    name: 'Discord',
    description: t(`setting.${DataSourceKey.DISCORD}Description`),
    icon: <SvgIcon name={'data-source/discord'} width={38} />,
  },
  [DataSourceKey.CONFLUENCE]: {
    name: 'Confluence',
    description: t(`setting.${DataSourceKey.CONFLUENCE}Description`),
    icon: <SvgIcon name={'data-source/confluence'} width={38} />,
  },
  [DataSourceKey.GOOGLE_DRIVE]: {
    name: 'Google Drive',
    description: t(`setting.${DataSourceKey.GOOGLE_DRIVE}Description`),
    icon: <SvgIcon name={'data-source/google-drive'} width={38} />,
  },
  [DataSourceKey.MOODLE]: {
    name: 'Moodle',
    description: t(`setting.${DataSourceKey.MOODLE}Description`),
    icon: <SvgIcon name={'data-source/moodle'} width={38} />,
  },
  [DataSourceKey.JIRA]: {
    name: 'Jira',
    description: t(`setting.${DataSourceKey.JIRA}Description`),
    icon: <SvgIcon name={'data-source/jira'} width={38} />,
  },
  [DataSourceKey.WEBDAV]: {
    name: 'WebDAV',
    description: t(`setting.${DataSourceKey.WEBDAV}Description`),
    icon: <SvgIcon name={'data-source/webdav'} width={38} />,
  },
  [DataSourceKey.DROPBOX]: {
    name: 'Dropbox',
    description: t(`setting.${DataSourceKey.DROPBOX}Description`),
    icon: <SvgIcon name={'data-source/dropbox'} width={38} />,
  },
};

export const DataSourceFormBaseFields = [
  {
    id: 'Id',
    name: 'id',
    type: FormFieldType.Text,
    required: false,
    hidden: true,
  },
  {
    label: t('common.dataSource.name'),
    name: 'name',
    type: FormFieldType.Text,
    required: true,
  },
  {
    label: t('common.dataSource.source'),
    name: 'source',
    type: FormFieldType.Select,
    required: true,
    hidden: true,
    options: Object.keys(DataSourceKey).map((item) => ({
      label: item,
      value: DataSourceKey[item as keyof typeof DataSourceKey],
    })),
  },
];

export const DataSourceFormFields = {
  [DataSourceKey.S3]: [
    {
      label: t('common.dataSource.awsAccessKeyId'),
      name: 'config.credentials.aws_access_key_id',
      type: FormFieldType.Text,
      required: true,
    },
    {
      label: t('common.dataSource.awsSecretAccessKey'),
      name: 'config.credentials.aws_secret_access_key',
      type: FormFieldType.Password,
      required: true,
    },
    {
      label: t('common.dataSource.bucketName'),
      name: 'config.bucket_name',
      type: FormFieldType.Text,
      required: true,
    },
    {
      label: t('common.dataSource.bucketType'),
      name: 'config.bucket_type',
      type: FormFieldType.Select,
      options: [
        { label: 'S3', value: 's3' },
        { label: 'R2', value: 'r2' },
        { label: 'Google Cloud Storage', value: 'google_cloud_storage' },
        { label: 'OCI Storage', value: 'oci_storage' },
        { label: 'S3 Compatible', value: 's3_compatible' },
      ],
      required: true,
    },
    {
      label: t('common.dataSource.addressingStyle'),
      name: 'config.credentials.addressing_style',
      type: FormFieldType.Select,
      options: [
        { label: t('common.dataSource.virtualHostedStyle'), value: 'virtual' },
        { label: t('common.dataSource.pathStyle'), value: 'path' },
      ],
      required: false,
      placeholder: t('common.dataSource.virtualHostedStyle'),
      tooltip: t('setting.S3CompatibleAddressingStyleTip'),
      shouldRender: (formValues: any) => {
        return formValues?.config?.bucket_type === 's3_compatible';
      },
    },
    {
      label: t('common.dataSource.endpointUrl'),
      name: 'config.credentials.endpoint_url',
      type: FormFieldType.Text,
      required: false,
      placeholder: t('common.dataSource.placeholder.endpointUrl'),
      tooltip: t('setting.S3CompatibleEndpointUrlTip'),
      shouldRender: (formValues: any) => {
        return formValues?.config?.bucket_type === 's3_compatible';
      },
    },
    {
      label: t('common.dataSource.prefix'),
      name: 'config.prefix',
      type: FormFieldType.Text,
      required: false,
      tooltip: t('setting.s3PrefixTip'),
    },
  ],
  [DataSourceKey.NOTION]: [
    {
      label: t('common.dataSource.notionIntegrationToken'),
      name: 'config.credentials.notion_integration_token',
      type: FormFieldType.Password,
      required: true,
    },
    {
      label: t('common.dataSource.rootPageId'),
      name: 'config.root_page_id',
      type: FormFieldType.Text,
      required: false,
    },
  ],
  [DataSourceKey.DISCORD]: [
    {
      label: t('common.dataSource.discordBotToken'),
      name: 'config.credentials.discord_bot_token',
      type: FormFieldType.Password,
      required: true,
    },
    {
      label: t('common.dataSource.serverIds'),
      name: 'config.server_ids',
      type: FormFieldType.Tag,
      required: false,
    },
    {
      label: t('common.dataSource.channels'),
      name: 'config.channels',
      type: FormFieldType.Tag,
      required: false,
    },
  ],

  [DataSourceKey.CONFLUENCE]: [
    {
      label: t('common.dataSource.confluenceUsername'),
      name: 'config.credentials.confluence_username',
      type: FormFieldType.Text,
      required: true,
      tooltip: 'A descriptive name for the connector.',
    },
    {
      label: t('common.dataSource.confluenceAccessToken'),
      name: 'config.credentials.confluence_access_token',
      type: FormFieldType.Password,
      required: true,
    },
    {
      label: t('common.dataSource.wikiBaseUrl'),
      name: 'config.wiki_base',
      type: FormFieldType.Text,
      required: false,
      tooltip: t('setting.confluenceWikiBaseUrlTip'),
    },
    {
      label: t('common.dataSource.isCloud'),
      name: 'config.is_cloud',
      type: FormFieldType.Checkbox,
      required: false,
      tooltip: t('setting.confluenceIsCloudTip'),
    },
  ],
  [DataSourceKey.GOOGLE_DRIVE]: [
    {
      label: t('common.dataSource.primaryAdminEmail'),
      name: 'config.credentials.google_primary_admin',
      type: FormFieldType.Text,
      required: true,
      placeholder: t('common.dataSource.placeholder.primaryAdminEmail'),
      tooltip: t('setting.google_drivePrimaryAdminTip'),
    },
    {
      label: t('common.dataSource.oauthTokenJson'),
      name: 'config.credentials.google_tokens',
      type: FormFieldType.Textarea,
      required: true,
      render: (fieldProps: any) => (
        <GoogleDriveTokenField
          value={fieldProps.value}
          onChange={fieldProps.onChange}
          placeholder={t('common.dataSource.placeholder.oauthJson')}
        />
      ),
      tooltip: t('setting.google_driveTokenTip'),
    },
    {
      label: t('common.dataSource.myDriveEmails'),
      name: 'config.my_drive_emails',
      type: FormFieldType.Text,
      required: true,
      placeholder: t('common.dataSource.placeholder.myDriveEmails'),
      tooltip: t('setting.google_driveMyDriveEmailsTip'),
    },
    {
      label: t('common.dataSource.sharedFolderUrls'),
      name: 'config.shared_folder_urls',
      type: FormFieldType.Textarea,
      required: true,
      placeholder: t('common.dataSource.placeholder.sharedFolderUrls'),
      tooltip: t('setting.google_driveSharedFoldersTip'),
    },
    {
      label: '',
      name: 'config.credentials.authentication_method',
      type: FormFieldType.Text,
      required: false,
      hidden: true,
      defaultValue: 'uploaded',
    },
  ],
  [DataSourceKey.MOODLE]: [
    {
      label: t('common.dataSource.moodleUrl'),
      name: 'config.moodle_url',
      type: FormFieldType.Text,
      required: true,
      placeholder: t('common.dataSource.placeholder.moodleUrl'),
    },
    {
      label: t('common.dataSource.apiToken'),
      name: 'config.credentials.moodle_token',
      type: FormFieldType.Password,
      required: true,
    },
  ],
  [DataSourceKey.JIRA]: [
    {
      label: t('common.dataSource.jiraBaseUrl'),
      name: 'config.base_url',
      type: FormFieldType.Text,
      required: true,
      placeholder: t('common.dataSource.placeholder.jiraBaseUrl'),
      tooltip: t('setting.jiraBaseUrlTip'),
    },
    {
      label: t('common.dataSource.projectKey'),
      name: 'config.project_key',
      type: FormFieldType.Text,
      required: false,
      placeholder: t('common.dataSource.placeholder.projectKey'),
      tooltip: t('setting.jiraProjectKeyTip'),
    },
    {
      label: t('common.dataSource.customJql'),
      name: 'config.jql_query',
      type: FormFieldType.Textarea,
      required: false,
      placeholder: t('common.dataSource.placeholder.customJql'),
      tooltip: t('setting.jiraJqlTip'),
    },
    {
      label: t('common.dataSource.batchSize'),
      name: 'config.batch_size',
      type: FormFieldType.Number,
      required: false,
      tooltip: t('setting.jiraBatchSizeTip'),
    },
    {
      label: t('common.dataSource.includeComments'),
      name: 'config.include_comments',
      type: FormFieldType.Checkbox,
      required: false,
      defaultValue: true,
      tooltip: t('setting.jiraCommentsTip'),
    },
    {
      label: t('common.dataSource.includeAttachments'),
      name: 'config.include_attachments',
      type: FormFieldType.Checkbox,
      required: false,
      defaultValue: false,
      tooltip: t('setting.jiraAttachmentsTip'),
    },
    {
      label: t('common.dataSource.attachmentSizeLimit'),
      name: 'config.attachment_size_limit',
      type: FormFieldType.Number,
      required: false,
      defaultValue: 10 * 1024 * 1024,
      tooltip: t('setting.jiraAttachmentSizeTip'),
    },
    {
      label: t('common.dataSource.labelsToSkip'),
      name: 'config.labels_to_skip',
      type: FormFieldType.Tag,
      required: false,
      tooltip: t('setting.jiraLabelsTip'),
    },
    {
      label: t('common.dataSource.commentEmailBlacklist'),
      name: 'config.comment_email_blacklist',
      type: FormFieldType.Tag,
      required: false,
      tooltip: t('setting.jiraBlacklistTip'),
    },
    {
      label: t('common.dataSource.useScopedToken'),
      name: 'config.scoped_token',
      type: FormFieldType.Checkbox,
      required: false,
      tooltip: t('setting.jiraScopedTokenTip'),
    },
    {
      label: t('common.dataSource.jiraUserEmail'),
      name: 'config.credentials.jira_user_email',
      type: FormFieldType.Text,
      required: true,
      placeholder: t('common.dataSource.placeholder.jiraUserEmail'),
      tooltip: t('setting.jiraEmailTip'),
    },
    {
      label: t('common.dataSource.jiraApiToken'),
      name: 'config.credentials.jira_api_token',
      type: FormFieldType.Password,
      required: false,
      tooltip: t('setting.jiraTokenTip'),
    },
    {
      label: t('common.dataSource.jiraPassword'),
      name: 'config.credentials.jira_password',
      type: FormFieldType.Password,
      required: false,
      tooltip: t('setting.jiraPasswordTip'),
    },
  ],
  [DataSourceKey.WEBDAV]: [
    {
      label: t('common.dataSource.webdavServerUrl'),
      name: 'config.base_url',
      type: FormFieldType.Text,
      required: true,
      placeholder: t('common.dataSource.placeholder.webdavServerUrl'),
    },
    {
      label: t('common.dataSource.username'),
      name: 'config.credentials.username',
      type: FormFieldType.Text,
      required: true,
    },
    {
      label: t('common.dataSource.password'),
      name: 'config.credentials.password',
      type: FormFieldType.Password,
      required: true,
    },
    {
      label: t('common.dataSource.remotePath'),
      name: 'config.remote_path',
      type: FormFieldType.Text,
      required: false,
      placeholder: '/',
      tooltip: t('setting.webdavRemotePathTip'),
    },
  ],
  [DataSourceKey.DROPBOX]: [
    {
      label: t('common.dataSource.accessToken'),
      name: 'config.credentials.dropbox_access_token',
      type: FormFieldType.Password,
      required: true,
      tooltip: t('setting.dropboxAccessTokenTip'),
    },
    {
      label: t('common.dataSource.batchSize'),
      name: 'config.batch_size',
      type: FormFieldType.Number,
      required: false,
      placeholder: t('common.dataSource.defaultBatchSize'),
    },
  ],
};

export const DataSourceFormDefaultValues = {
  [DataSourceKey.S3]: {
    name: '',
    source: DataSourceKey.S3,
    config: {
      bucket_name: '',
      bucket_type: 's3',
      prefix: '',
      credentials: {
        aws_access_key_id: '',
        aws_secret_access_key: '',
        endpoint_url: '',
        addressing_style: 'virtual',
      },
    },
  },
  [DataSourceKey.NOTION]: {
    name: '',
    source: DataSourceKey.NOTION,
    config: {
      root_page_id: '',
      credentials: {
        notion_integration_token: '',
      },
    },
  },
  [DataSourceKey.DISCORD]: {
    name: '',
    source: DataSourceKey.DISCORD,
    config: {
      server_ids: [],
      channels: [],
      credentials: {
        discord_bot_token: '',
      },
    },
  },
  [DataSourceKey.CONFLUENCE]: {
    name: '',
    source: DataSourceKey.CONFLUENCE,
    config: {
      wiki_base: '',
      is_cloud: true,
      credentials: {
        confluence_username: '',
        confluence_access_token: '',
      },
    },
  },
  [DataSourceKey.GOOGLE_DRIVE]: {
    name: '',
    source: DataSourceKey.GOOGLE_DRIVE,
    config: {
      include_shared_drives: false,
      include_my_drives: true,
      include_files_shared_with_me: false,
      allow_images: false,
      shared_drive_urls: '',
      shared_folder_urls: '',
      my_drive_emails: '',
      specific_user_emails: '',
      credentials: {
        google_primary_admin: '',
        google_tokens: '',
        authentication_method: 'uploaded',
      },
    },
  },
  [DataSourceKey.MOODLE]: {
    name: '',
    source: DataSourceKey.MOODLE,
    config: {
      moodle_url: '',
      credentials: {
        moodle_token: '',
      },
    },
  },
  [DataSourceKey.JIRA]: {
    name: '',
    source: DataSourceKey.JIRA,
    config: {
      base_url: '',
      project_key: '',
      jql_query: '',
      batch_size: 2,
      include_comments: true,
      include_attachments: false,
      attachment_size_limit: 10 * 1024 * 1024,
      labels_to_skip: [],
      comment_email_blacklist: [],
      scoped_token: false,
      credentials: {
        jira_user_email: '',
        jira_api_token: '',
        jira_password: '',
      },
    },
  },
  [DataSourceKey.WEBDAV]: {
    name: '',
    source: DataSourceKey.WEBDAV,
    config: {
      base_url: '',
      remote_path: '/',
      credentials: {
        username: '',
        password: '',
      },
    },
  },
  [DataSourceKey.DROPBOX]: {
    name: '',
    source: DataSourceKey.DROPBOX,
    config: {
      batch_size: 2,
      credentials: {
        dropbox_access_token: '',
      },
    },
  },
};
