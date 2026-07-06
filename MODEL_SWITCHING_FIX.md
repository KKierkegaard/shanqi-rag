# 模型切换功能修复说明

## 修复内容

### 问题1：聊天时切换模型不生效 ✅ 已修复

**问题原因：**
前端在发送聊天消息时，没有将用户选择的 `llm_id` 和 `llm_setting` 参数传递给后端，导致后端始终使用对话创建时的默认模型。

**修复文件：**
- `/data/ragflow/web/src/pages/next-chats/hooks/use-send-chat-message.ts`

**修复内容：**
```typescript
// 修复前：只发送 conversation_id 和 messages
const res = await send(
  {
    conversation_id: currentConversationId ?? conversationId,
    messages: [...(messages ?? derivedMessages ?? []), message],
  },
  controller,
);

// 修复后：添加 llm_id 和 llm_setting
const res = await send(
  {
    conversation_id: currentConversationId ?? conversationId,
    messages: [...(messages ?? derivedMessages ?? []), message],
    llm_id: dialog?.llm_id,           // 传递当前选择的模型
    ...dialog?.llm_setting,            // 传递模型参数（temperature, top_p 等）
  },
  controller,
);
```

### 问题2：Rerank 模型不显示 ✅ 已确认正常

**说明：**
Rerank 模型的设计位置是正确的，它不应该在聊天界面的模型选择器中显示，而是在**对话设置（Dialog Settings）**中配置。

**原因：**
- **Chat 模型**：用于生成回答，可以在聊天时切换
- **Rerank 模型**：用于检索结果重排序，属于对话级别的配置，不需要每次切换

**正确使用位置：**
- 文件：`/data/ragflow/web/src/pages/next-chats/chat/app-settings/chat-model-settings.tsx`
- 组件：`<RerankFormFields></RerankFormFields>`

## 测试步骤

### 1. 重新编译前端代码

```bash
cd /data/ragflow/web
npm run build
```

### 2. 重启 RAGFlow 服务

```bash
cd /data/ragflow
# 如果使用 Docker
docker-compose restart

# 如果直接运行
# 重启相应的服务进程
```

### 3. 测试模型切换功能

#### 步骤 A：创建或打开一个对话
1. 登录 RAGFlow
2. 进入聊天页面
3. 创建新对话或打开已有对话

#### 步骤 B：配置对话模型
1. 点击右上角的**设置/配置**按钮
2. 在 **Chat Model Settings** 部分：
   - 选择一个 Chat 模型（例如：qwen-plus）
   - 配置模型参数（temperature, top_p 等）
   - 如果需要，选择 Rerank 模型
3. 点击**保存**

#### 步骤 C：验证模型切换
1. 发送一条测试消息
2. 打开浏览器开发者工具（F12）
3. 切换到 **Network** 标签
4. 查找 `/conversation/completion` 请求
5. 查看 **Request Payload**，应该包含：
   ```json
   {
     "conversation_id": "xxx",
     "messages": [...],
     "llm_id": "qwen-plus@Tongyi-Qianwen",  // ✅ 应该有这个字段
     "temperature": 0.7,                      // ✅ 应该有模型参数
     "top_p": 0.9
   }
   ```

#### 步骤 D：测试切换不同模型
1. 再次打开对话设置
2. 切换到另一个模型（例如：gpt-4）
3. 保存设置
4. 发送新消息
5. 验证请求中的 `llm_id` 已更新为新模型

### 4. 测试 Rerank 模型显示

#### 步骤 A：验证 Rerank 模型已分配
```bash
cd /data/ragflow
python3 << 'EOF'
from api.db.db_models import DB, TenantLLM

with DB.connection_context():
    # 查询所有 rerank 模型
    rerank_models = TenantLLM.select().where(TenantLLM.model_type == 'rerank')
    
    print("=== Rerank 模型分配情况 ===")
    for model in rerank_models:
        print(f"用户ID: {model.tenant_id}")
        print(f"模型名称: {model.llm_name}")
        print(f"厂商: {model.llm_factory}")
        print(f"状态: {model.status}")
        print(f"API Key: {'已配置' if model.api_key else '未配置'}")
        print("-" * 50)
    
    if not rerank_models:
        print("❌ 没有找到任何 rerank 模型")
    else:
        print(f"✅ 共找到 {len(list(rerank_models))} 个 rerank 模型")
EOF
```

#### 步骤 B：在对话设置中查看 Rerank 模型
1. 进入聊天页面
2. 点击**设置/配置**按钮
3. 滚动到 **Chat Model Settings** 部分
4. 应该能看到 **Rerank Model** 下拉框
5. 下拉框中应该显示已分配的 rerank 模型

#### 步骤 C：配置并测试 Rerank 模型
1. 在 Rerank Model 下拉框中选择一个模型
2. 如果出现 Top K 参数，设置合适的值（默认 1024）
3. 保存设置
4. 发送一条需要检索知识库的问题
5. 验证检索结果是否使用了 rerank 重排序

## 验证检查清单

- [ ] 前端代码已重新编译
- [ ] RAGFlow 服务已重启
- [ ] 能在对话设置中看到并选择 Chat 模型
- [ ] 发送消息时，Network 请求包含 `llm_id` 字段
- [ ] 切换模型后，新消息使用新模型生成回答
- [ ] 能在对话设置中看到 Rerank Model 选项
- [ ] Rerank 模型下拉框显示已分配的模型
- [ ] 选择 Rerank 模型后能正常保存

## 常见问题排查

### Q1: 修改后前端没有生效
**解决方案：**
```bash
# 清除缓存并重新编译
cd /data/ragflow/web
rm -rf node_modules/.cache
npm run build

# 清除浏览器缓存
# 在浏览器中按 Ctrl+Shift+Delete，清除缓存
```

### Q2: Network 请求中仍然没有 llm_id
**排查步骤：**
1. 确认前端代码已正确修改
2. 确认已重新编译前端
3. 确认浏览器已刷新（硬刷新：Ctrl+Shift+R）
4. 检查浏览器控制台是否有 JavaScript 错误

### Q3: Rerank 模型下拉框为空
**可能原因：**
1. Rerank 模型未正确分配给用户
2. 模型的 `status` 字段不是 "1"
3. 模型的 `available` 字段为 false

**解决方案：**
```bash
# 检查并修复模型状态
cd /data/ragflow
python3 << 'EOF'
from api.db.db_models import DB, TenantLLM

with DB.connection_context():
    # 更新所有 rerank 模型的状态
    updated = TenantLLM.update(status='1').where(
        TenantLLM.model_type == 'rerank'
    ).execute()
    print(f"✅ 已更新 {updated} 个 rerank 模型的状态")
EOF
```

### Q4: 切换模型后回答仍然使用旧模型
**可能原因：**
1. 对话设置没有正确保存
2. 浏览器缓存了旧的对话配置

**解决方案：**
1. 重新打开对话设置，确认模型已更改
2. 创建一个新对话进行测试
3. 清除浏览器缓存后重试

## 技术细节

### 后端处理逻辑
文件：`/data/ragflow/api/apps/conversation_app.py`

```python
# 第 179-216 行
chat_model_id = req.get("llm_id", "")  # 从请求中获取 llm_id

if chat_model_id:
    # 验证用户是否有权限使用该模型
    if not TenantLLMService.get_api_key(tenant_id=dia.tenant_id, model_name=chat_model_id):
        return get_data_error_result(message=f"Cannot use specified model {chat_model_id}.")
    
    # 使用用户选择的模型覆盖对话默认模型
    dia.llm_id = chat_model_id
    dia.llm_setting = chat_model_config
```

### 模型获取逻辑
文件：`/data/ragflow/api/db/services/dialog_service.py`

```python
# 第 221-255 行
def get_models(dialog):
    # 使用 dialog.llm_id（已被用户选择的模型覆盖）
    llm_id = dialog.llm_id
    
    # 创建模型实例
    if TenantLLMService.llm_id2llm_type(llm_id) == "image2text":
        chat_mdl = LLMBundle(dialog.tenant_id, LLMType.IMAGE2TEXT, llm_id)
    else:
        chat_mdl = LLMBundle(dialog.tenant_id, LLMType.CHAT, llm_id)
    
    # 如果配置了 rerank 模型，也创建 rerank 实例
    if dialog.rerank_id:
        rerank_mdl = LLMBundle(dialog.tenant_id, LLMType.RERANK, dialog.rerank_id)
    
    return kbs, embd_mdl, rerank_mdl, chat_mdl
```

## 总结

本次修复解决了两个问题：

1. ✅ **模型切换不生效**：通过在前端发送消息时传递 `llm_id` 和 `llm_setting` 参数，确保后端使用用户选择的模型
2. ✅ **Rerank 模型显示**：确认 Rerank 模型在对话设置中正确显示和配置，这是符合设计的

修复后，用户可以：
- 在对话设置中选择不同的 Chat 模型
- 配置模型参数（temperature, top_p 等）
- 选择 Rerank 模型用于检索结果重排序
- 切换模型后立即生效，无需重新创建对话
