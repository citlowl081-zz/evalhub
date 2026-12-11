import { useQuery } from "@tanstack/react-query";
import { Table, Tag } from "antd";
import { api, type JsonRecord } from "../api/client";
import { QueryState, SafeText } from "../components/States";
import { asRecord, text } from "../lib/display";
import { useSession } from "../session";

function groupOf(item: JsonRecord): string {
  const config = asRecord(item.config);
  const implementation = text(config?.implementation);
  if (implementation === "ragas") {
    return "Ragas";
  }
  if (implementation === "deepeval") {
    return "DeepEval";
  }
  if (implementation === "judge" || config?.requiresLLM === true) {
    return "Judge";
  }
  const applies = Array.isArray(item.appliesTo) ? item.appliesTo.map(text) : [];
  if (applies.includes("AGENT") && !applies.includes("RAG")) {
    return "Agent 确定性";
  }
  return "确定性";
}

export function EvaluatorsPage() {
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const evaluators = useQuery({
    queryKey: ["evaluators", projectId],
    queryFn: ({ signal }) => api.listEvaluators(token, projectId, signal),
  });

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>评测指标</h1>
          <p>列表来自项目已注册的 EvaluatorVersion。插件是否真正可执行，以兼容性检查和运行时错误状态为准。</p>
        </div>
      </div>
      <QueryState isLoading={evaluators.isLoading} error={evaluators.error} empty={(evaluators.data?.length ?? 0) === 0}>
        <Table
          rowKey={(row) => text(row.id)}
          dataSource={evaluators.data ?? []}
          pagination={false}
          columns={[
            { title: "名称", dataIndex: "name" },
            { title: "类别", render: (_value, row) => groupOf(row) },
            { title: "版本", dataIndex: "version" },
            { title: "适用", dataIndex: "appliesTo", render: (value) => Array.isArray(value) ? value.join(", ") : "—" },
            { title: "模式", dataIndex: "supportedModes", render: (value) => Array.isArray(value) && value.length ? value.join(", ") : "未限制" },
            {
              title: "依赖",
              render: (_value, row) => {
                const config = asRecord(row.config);
                return (
                  <span>
                    {config?.requiresLLM ? <Tag>Judge</Tag> : null}
                    {config?.requiresEmbedding ? <Tag>Embedding</Tag> : null}
                    {text(config?.thirdPartyVersion) ? <Tag>插件 {text(config?.thirdPartyVersion)}</Tag> : null}
                  </span>
                );
              },
            },
            {
              title: "输入",
              dataIndex: "requiredFields",
              render: (value) => <SafeText value={Array.isArray(value) ? value.join(", ") : ""} />,
            },
          ]}
        />
      </QueryState>
    </div>
  );
}
