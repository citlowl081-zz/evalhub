import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Card, Input, Modal, Select, Space } from "antd";
import { api, type JsonRecord } from "../api/client";
import { text } from "../lib/display";
export function ElectricConnect({
  token,
  projectId,
  onClose,
  onSaved,
}: {
  token: string;
  projectId: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const catalog = useQuery({
    queryKey: ["electric", projectId],
    queryFn: () => api.electricKnowledge(token, projectId, {}),
    retry: false,
    gcTime: 0,
  });
  const [kb, setKb] = useState<string>();
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<JsonRecord>();
  const libs = (catalog.data?.libraries ?? []) as {
    id: string;
    name: string;
  }[];
  const status = catalog.isFetching
    ? "连接中"
    : text(catalog.data?.status) || "服务不可用";
  async function submit(save: boolean) {
    setBusy(true);
    try {
      const r = await api.electricKnowledge(token, projectId, {
        kb,
        query,
        save,
      });
      if (r.status === "已保存") onSaved();
      else setResult(r);
    } catch {
      setResult({ status: save ? "保存失败" : "服务不可用" });
    } finally {
      setBusy(false);
    }
  }
  const items = (result?.items ?? []) as JsonRecord[];
  return (
    <Modal
      open
      title="连接电气知识库"
      onCancel={onClose}
      footer={null}
      width={620}
    >
      <Space direction="vertical" style={{ width: "100%" }} size="middle">
        <Alert
          showIcon
          type={status === "已连接" ? "success" : "info"}
          message={"连接状态：" + status}
          description={
            text(catalog.data?.message) ||
            (status === "已连接" && !libs.length
              ? "当前评测账号没有可用知识库，请联系知识库管理员。"
              : "")
          }
          action={
            <Button
              disabled={busy}
              onClick={() => {
                setResult(undefined);
                setKb(undefined);
                void catalog.refetch();
              }}
            >
              刷新
            </Button>
          }
        />
        {status === "已连接" && libs.length > 0 && (
          <>
            <Select
              showSearch
              optionFilterProp="label"
              aria-label="选择知识库"
              style={{ width: "100%" }}
              placeholder="选择知识库"
              value={kb}
              disabled={busy}
              options={libs.map((i) => ({ value: i.id, label: i.name }))}
              onChange={(v) => {
                setKb(v);
                setResult(undefined);
              }}
            />
            <Input.TextArea
              aria-label="测试问题"
              maxLength={2000}
              placeholder="输入测试问题"
              value={query}
              disabled={busy}
              onChange={(e) => {
                setQuery(e.target.value);
                setResult(undefined);
              }}
            />
            <Space>
              <Button
                type="primary"
                disabled={!kb || !query.trim()}
                loading={busy}
                onClick={() => submit(false)}
              >
                试检索
              </Button>
              <Button
                disabled={busy || result?.status !== "检索成功"}
                onClick={() => submit(true)}
              >
                保存被测系统
              </Button>
            </Space>
          </>
        )}
        {result &&
          (result.status === "检索成功" ? (
            <>
              <strong>
                {text(result.name)} · {text(result.query)} ·{" "}
                {text(result.elapsedMs)} ms
              </strong>
              {!items.length && <Alert message="检索成功，未返回资料" />}
              {items.map((i) => (
                <Card
                  key={text(i.rank)}
                  size="small"
                  title={`第 ${i.rank} 名 · ${i.documentName || i.documentId}`}
                >
                  <div>
                    切片 {text(i.chunkId)}{" "}
                    {i.score != null && ` · 相关性 ${i.score}`}
                  </div>
                  {text(i.content) || "未提供原文摘要"}
                </Card>
              ))}
            </>
          ) : (
            <Alert
              type="warning"
              message={text(result.status)}
              description={text(result.message)}
            />
          ))}
      </Space>
    </Modal>
  );
}
