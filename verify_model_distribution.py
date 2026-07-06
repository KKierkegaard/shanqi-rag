#!/usr/bin/env python3
"""
验证管理员模型分配情况的脚本
"""

import sys
sys.path.insert(0, '/data/ragflow')

from api.db.db_models import DB, TenantLLM, AdminLLM, User

def print_section(title):
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)

def verify_admin_models():
    """验证管理员配置的模型"""
    print_section("管理员配置的模型")

    with DB.connection_context():
        admin_models = AdminLLM.select()

        if not admin_models:
            print("❌ 没有找到任何管理员配置的模型")
            return False

        for model in admin_models:
            status_icon = "✅" if model.status == "1" else "❌"
            print(f"\n{status_icon} 模型ID: {model.id}")
            print(f"   厂商: {model.factory}")
            print(f"   类型: {model.model_type}")
            print(f"   名称: {model.model_name}")
            print(f"   状态: {'激活' if model.status == '1' else '未激活'}")
            print(f"   API Key: {'已配置' if model.api_key else '未配置'}")
            print(f"   Base URL: {model.base_url or '默认'}")

        return True

def verify_user_models():
    """验证用户获得的模型"""
    print_section("用户获得的模型")

    with DB.connection_context():
        # 获取所有非管理员用户
        users = User.select().where(User.is_superuser == False)

        if not users:
            print("❌ 没有找到任何非管理员用户")
            return False

        for user in users:
            print(f"\n👤 用户: {user.email} (ID: {user.id})")

            # 获取该用户的所有模型
            user_models = TenantLLM.select().where(TenantLLM.tenant_id == user.id)

            if not user_models:
                print("   ⚠️  该用户没有任何模型")
                continue

            # 按类型分组
            models_by_type = {}
            for model in user_models:
                model_type = model.model_type
                if model_type not in models_by_type:
                    models_by_type[model_type] = []
                models_by_type[model_type].append(model)

            # 显示每种类型的模型
            for model_type, models in models_by_type.items():
                print(f"\n   📦 {model_type.upper()} 模型 ({len(models)} 个):")
                for model in models:
                    status_icon = "✅" if model.status == "1" else "❌"
                    print(f"      {status_icon} {model.llm_name}@{model.llm_factory}")

        return True

def verify_rerank_models():
    """专门验证 Rerank 模型"""
    print_section("Rerank 模型分配情况")

    with DB.connection_context():
        rerank_models = TenantLLM.select().where(TenantLLM.model_type == 'rerank')

        if not rerank_models:
            print("❌ 没有找到任何 rerank 模型")
            print("\n💡 提示：请确保管理员已配置并分配 rerank 模型")
            return False

        # 按用户分组
        users_with_rerank = {}
        for model in rerank_models:
            user_id = model.tenant_id
            if user_id not in users_with_rerank:
                users_with_rerank[user_id] = []
            users_with_rerank[user_id].append(model)

        print(f"\n✅ 共有 {len(users_with_rerank)} 个用户获得了 rerank 模型")

        for user_id, models in users_with_rerank.items():
            # 获取用户信息
            user = User.get_by_id(user_id)
            print(f"\n👤 用户: {user.email}")
            for model in models:
                status_icon = "✅" if model.status == "1" else "❌"
                print(f"   {status_icon} {model.llm_name}@{model.llm_factory}")
                print(f"      状态: {'激活' if model.status == '1' else '未激活'}")
                print(f"      API Key: {'已配置' if model.api_key else '未配置'}")

        return True

def verify_model_availability():
    """验证模型的可用性状态"""
    print_section("模型可用性检查")

    with DB.connection_context():
        # 检查状态不是 "1" 的模型
        inactive_models = TenantLLM.select().where(TenantLLM.status != "1")

        if inactive_models:
            print(f"\n⚠️  发现 {len(list(inactive_models))} 个未激活的模型:")
            for model in inactive_models:
                print(f"   - {model.llm_name}@{model.llm_factory} (用户: {model.tenant_id})")
            print("\n💡 提示：未激活的模型不会在前端显示")
        else:
            print("\n✅ 所有模型都已激活")

        # 检查没有 API Key 的模型
        no_api_key_models = TenantLLM.select().where(
            (TenantLLM.api_key.is_null()) | (TenantLLM.api_key == "")
        )

        if no_api_key_models:
            print(f"\n⚠️  发现 {len(list(no_api_key_models))} 个没有 API Key 的模型:")
            for model in no_api_key_models:
                print(f"   - {model.llm_name}@{model.llm_factory} (类型: {model.model_type})")
            print("\n💡 提示：某些模型可能不需要 API Key（如本地模型）")
        else:
            print("\n✅ 所有模型都已配置 API Key")

def main():
    print("\n" + "🔍 RAGFlow 模型分配验证工具" + "\n")

    try:
        # 验证管理员模型
        admin_ok = verify_admin_models()

        # 验证用户模型
        user_ok = verify_user_models()

        # 验证 Rerank 模型
        rerank_ok = verify_rerank_models()

        # 验证模型可用性
        verify_model_availability()

        # 总结
        print_section("验证总结")
        print(f"\n管理员模型配置: {'✅ 正常' if admin_ok else '❌ 异常'}")
        print(f"用户模型分配: {'✅ 正常' if user_ok else '❌ 异常'}")
        print(f"Rerank 模型: {'✅ 正常' if rerank_ok else '❌ 异常'}")

        if admin_ok and user_ok:
            print("\n🎉 所有检查通过！模型分配正常。")
            print("\n📝 下一步:")
            print("   1. 重新编译前端: cd /data/ragflow/web && npm run build")
            print("   2. 重启服务")
            print("   3. 在浏览器中测试模型切换功能")
        else:
            print("\n⚠️  发现一些问题，请检查上述输出。")

    except Exception as e:
        print(f"\n❌ 验证过程中出错: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0

if __name__ == "__main__":
    sys.exit(main())
