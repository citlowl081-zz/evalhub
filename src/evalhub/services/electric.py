import os
import time
from urllib.parse import urlsplit

import httpx

from evalhub.adapters.http import EndpointPolicy, effective_allowed_hosts
from evalhub.domain.models import TargetVersion
from evalhub.evaluators.rag import KB_TOP_K
from evalhub.secrets import EnvSecretResolver
from evalhub.services.kb_review import preview

REF = "env://ELECTRIC_KB_EVAL_TOKEN"


async def connect(service, kb=None, query=None, save=False):
    project = os.getenv("EVALHUB_ELECTRIC_PROJECT_ID")
    if not project or str(service.repository.project_id) != project:
        return {
            "status": "未配置",
            "message": "请切换到电气项目。若尚未开通，请平台管理员绑定独立电气项目。",
        }
    base = os.getenv("EVALHUB_ELECTRIC_BASE", "").rstrip("/")
    url = urlsplit(base)
    if not url.hostname or url.path or url.query or url.fragment:
        return {"status": "未配置", "message": "请平台管理员配置电气检索服务地址。"}
    settings = service.settings
    private = os.getenv("EVALHUB_ELECTRIC_PRIVATE", "false") == "true"
    try:
        policy = EndpointPolicy(
            effective_allowed_hosts([url.hostname], settings.allowed_target_hosts),
            settings.allow_private_targets,
        )
        policy.validate(base + "/catalog", {"allow_private_networks": private})
    except (ValueError, OSError):
        return {"status": "未配置", "message": "请平台管理员检查电气服务地址和网络许可。"}
    try:
        token = EnvSecretResolver().resolve(REF)
    except KeyError:
        return {
            "status": "未配置",
            "message": "请平台管理员为 API 和 Worker 配置普通评测账号授权。",
        }
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
            r = await client.get(base + "/catalog", headers={"Authorization": f"Bearer {token}"})
        if r.status_code in (401, 403):
            return {"status": "授权失效", "message": "请知识库管理员检查普通评测账号和授权有效期。"}
        if r.status_code != 200:
            return {"status": "服务不可用"}
        data = r.json()["data"]
        if not isinstance(data, list) or not all(
            isinstance(i, dict)
            and all(isinstance(i.get(k), str) and i[k].strip() for k in ("id", "name"))
            for i in data
        ):
            raise ValueError
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {"status": "服务不可用", "message": "请联系平台管理员检查检索服务。"}
    if kb is None and not save and query is None:
        return {"status": "已连接", "libraries": [{"id": i["id"], "name": i["name"]} for i in data]}
    selected = next((i for i in data if i["id"] == kb), None)
    if not selected:
        return {"status": "知识库不可用"}
    config = {
        "endpoint": base + "/retrieve",
        "method": "POST",
        "secret_ref": REF,
        "allowed_hosts": [url.hostname],
        "allow_private_networks": private,
        "static_fields": {"kb_id": kb, "top_k": KB_TOP_K},
        "top_k": KB_TOP_K,
        "request_mapping": {"query": "query"},
        "response_mapping": {"retrieval": "data.items", "trace": "data.trace"},
    }
    if save:
        target = service.create_target(name=selected["name"], target_type="RAG")
        version = service.create_target_version(
            target_id=target,
            adapter_name="configurable-http",
            adapter_config=config,
            capabilities={"RETRIEVAL"},
            publish=True,
        )
        return {"status": "已保存", "versionId": version.id}
    if not query or not query.strip():
        return {"status": "请输入问题"}
    start = time.monotonic()
    try:
        result = await preview(
            TargetVersion(version=1, adapter_name="configurable-http", adapter_config=config),
            query,
            settings,
        )
    except (ValueError, httpx.HTTPError):
        return {"status": "检索失败", "message": "请检查知识库文档是否已解析并可检索。"}
    return {
        "status": "检索成功",
        "name": selected["name"],
        "query": query.strip(),
        "elapsedMs": round((time.monotonic() - start) * 1000),
        **result,
    }
