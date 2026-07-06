#!/usr/bin/env python3
"""Prepare role-based RAGFlow test accounts and write a CSV for load tests."""

from __future__ import annotations

import argparse
import base64
import csv
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api.db import FileType, UserTenantRole
from api.db.services.file_service import FileService
from api.db.services.tenant_llm_service import TenantLLMService
from api.db.services.user_service import TenantService, UserService, UserTenantService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create/update department_manager and user accounts for load tests.")
    parser.add_argument("--prefix", default="loadtest", help="Email prefix.")
    parser.add_argument("--domain", default="example.test", help="Email domain.")
    parser.add_argument("--password", default="123456", help="Plain password for all prepared accounts.")
    parser.add_argument("--managers", type=int, default=25, help="Number of department_manager accounts.")
    parser.add_argument("--users", type=int, default=25, help="Number of regular user accounts.")
    parser.add_argument("--output", default="/tmp/ragflow-role-test-accounts.csv", help="Output CSV path.")
    return parser.parse_args()


def email_for(prefix: str, role_tag: str, index: int, domain: str) -> str:
    return f"{prefix}-{role_tag}-{index:03d}@{domain}".lower()


def ensure_personal_tenant(user_id: str, nickname: str) -> None:
    ok, _ = TenantService.get_by_id(user_id)
    if not ok:
        defaults = tenant_defaults()
        TenantService.insert(
            id=user_id,
            name=f"{nickname}'s Test Team",
            llm_id=defaults["llm_id"],
            embd_id=defaults["embd_id"],
            asr_id=defaults["asr_id"],
            parser_ids=defaults["parser_ids"],
            img2txt_id=defaults["img2txt_id"],
            rerank_id=defaults["rerank_id"],
        )

    relations = UserTenantService.query(tenant_id=user_id, user_id=user_id)
    if not relations:
        UserTenantService.insert(
            tenant_id=user_id,
            user_id=user_id,
            invited_by=user_id,
            role=UserTenantRole.OWNER.value,
        )

    roots = FileService.query(tenant_id=user_id, created_by=user_id, name="/")
    if not roots:
        file_id = uuid.uuid1().hex
        FileService.insert(
            {
                "id": file_id,
                "parent_id": file_id,
                "tenant_id": user_id,
                "created_by": user_id,
                "name": "/",
                "type": FileType.FOLDER.value,
                "size": 0,
                "location": "",
            }
        )

    if not TenantLLMService.query(tenant_id=user_id):
        TenantLLMService.insert_many(clone_tenant_llms(user_id))

    try:
        from api.db.services.admin_llm_distribute_service import distribute_all_models_to_user

        distribute_all_models_to_user(user_id)
    except Exception:
        pass


def ensure_account(email: str, nickname: str, password: str, role: str) -> str:
    stored_password = base64.b64encode(password.encode("utf-8")).decode("utf-8")
    users = UserService.query(email=email)
    if users:
        user = users[0]
        UserService.update_user_password(user.id, stored_password)
        UserService.update_user(
            user.id,
            {
                "nickname": nickname,
                "role": role,
                "is_superuser": False,
                "is_active": "1",
                "status": "1",
                "login_channel": "password",
            },
        )
        ensure_personal_tenant(user.id, nickname)
        return user.id

    user_id = uuid.uuid1().hex
    UserService.save(
        id=user_id,
        access_token=uuid.uuid1().hex,
        email=email,
        nickname=nickname,
        password=stored_password,
        login_channel="password",
        is_superuser=False,
        role=role,
        is_active="1",
        status="1",
    )
    ensure_personal_tenant(user_id, nickname)
    return user_id


def clone_tenant_llms(target_tenant_id: str) -> list[dict]:
    rows = list(
        TenantLLMService.model.select()
        .where(TenantLLMService.model.status == "1")
        .order_by(TenantLLMService.model.create_time.desc())
        .dicts()
    )
    if not rows:
        raise RuntimeError("No active tenant_llm rows found to clone for test accounts.")

    source_tenant = rows[0]["tenant_id"]
    source_rows = [row for row in rows if row["tenant_id"] == source_tenant]
    cloned = []
    for row in source_rows:
        row = dict(row)
        row.pop("create_time", None)
        row.pop("create_date", None)
        row.pop("update_time", None)
        row.pop("update_date", None)
        row["tenant_id"] = target_tenant_id
        row["used_tokens"] = 0
        cloned.append(row)
    if not cloned:
        raise RuntimeError(f"No tenant_llm rows found for source tenant {source_tenant}.")
    return cloned


def tenant_defaults() -> dict[str, str]:
    tenant = TenantService.model.select().order_by(TenantService.model.create_time.desc()).first()
    if tenant:
        return {
            "llm_id": tenant.llm_id or "",
            "embd_id": tenant.embd_id or "",
            "asr_id": tenant.asr_id or "",
            "parser_ids": tenant.parser_ids or "naive",
            "img2txt_id": tenant.img2txt_id or "",
            "rerank_id": tenant.rerank_id or "",
        }
    return {
        "llm_id": "",
        "embd_id": "",
        "asr_id": "",
        "parser_ids": "naive",
        "img2txt_id": "",
        "rerank_id": "",
    }


def main() -> int:
    args = parse_args()
    rows: list[dict[str, str]] = []

    for index in range(1, args.managers + 1):
        email = email_for(args.prefix, "manager", index, args.domain)
        nickname = f"{args.prefix}-manager-{index:03d}"
        ensure_account(email, nickname, args.password, "department_manager")
        rows.append({"email": email, "password": args.password, "role": "department_manager"})

    for index in range(1, args.users + 1):
        email = email_for(args.prefix, "user", index, args.domain)
        nickname = f"{args.prefix}-user-{index:03d}"
        ensure_account(email, nickname, args.password, "user")
        rows.append({"email": email, "password": args.password, "role": "user"})

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["email", "password", "role"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"prepared {len(rows)} accounts: managers={args.managers}, users={args.users}")
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
