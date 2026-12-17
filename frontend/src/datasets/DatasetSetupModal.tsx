import { Button, Checkbox, Form, Input, Modal, Radio, Select, Upload } from "antd";
import { useRef, useState } from "react";
import { api } from "../api/client";
import { errorPresentation, text } from "../lib/display";
import { toast } from "../lib/toast";
import {
  DATASET_LANES,
  PARSEABLE_FORMATS,
  acceptAttribute,
  datasetTaskLane,
  fileDecision,
  folderShape,
  normalizedSourceKind,
  sourceKindOptions,
  type DatasetLane,
  type DatasetListItem,
} from "./catalog";

export function DatasetSetupModal({
  open,
  mode,
  item,
  token,
  projectId,
  lane,
  onClose,
  onDone,
}: {
  open: boolean;
  mode: "create" | "import";
  item: DatasetListItem | null;
  token: string;
  projectId: string;
  lane?: DatasetLane;
  onClose: () => void;
  onDone: (message: string, datasetId: string, versionId: string | null) => void;
}) {
  const [format, setFormat] = useState<(typeof PARSEABLE_FORMATS)[number]>("json");
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const folderInput = useRef<HTMLInputElement>(null);
  const folder = files.some((entry) => entry.webkitRelativePath);
  const shape = folder ? folderShape(files.map((entry) => entry.webkitRelativePath || entry.name)) : null;

  async function submit(values: {
    name: string;
    taskType?: DatasetLane;
    sourceKind?: string;
    description?: string;
    publish?: boolean;
  }) {
    if (mode === "import" && files.length === 0) {
      toast("请选择一个文件，或一个文件夹", "bad");
      return;
    }
    if (shape && !shape.parseable) {
      toast(shape.label, "bad");
      return;
    }
    if (!folder) {
      for (const entry of files) {
        const decision = fileDecision(entry.name, [format]);
        if (!decision.ok) {
          toast(decision.reason, "bad");
          return;
        }
      }
    }
    const total = files.reduce((sum, entry) => sum + entry.size, 0);
    if (total > 10 * 1024 * 1024) {
      toast("文件超过 10MB", "bad");
      return;
    }
    const taskType = lane ?? values.taskType;
    if (!taskType) {
      toast("请选择任务类型", "bad");
      return;
    }
    const sourceKind = normalizedSourceKind(values.sourceKind);
    setBusy(true);
    let datasetId = item?.id ?? "";
    let createdNow = false;
    try {
      if (mode === "create") {
        const created = await api.createDataset(token, projectId, {
          name: values.name.trim(),
          kind: sourceKind,
          description: values.description?.trim() || null,
        });
        datasetId = text(created.id);
        createdNow = true;
      } else if (item) {
        await api.updateDataset(token, projectId, item.id, {
          name: values.name.trim(),
          kind: sourceKind,
          description: values.description?.trim() || "",
        });
      }
      let versionId: string | null = null;
      if (files.length > 0) {
        const form = new FormData();
        if (files.length > 1 || folder) {
          for (const entry of files) {
            form.append("files", entry);
            form.append("paths", entry.webkitRelativePath || entry.name);
          }
        } else if (files[0]) {
          form.set("file", files[0]);
        }
        form.set("caseType", taskType);
        form.set("publish", String(Boolean(values.publish)));
        const imported = await api.importDataset(token, projectId, datasetId, form);
        versionId = text(imported.id);
      }
      const name = values.name.trim();
      onDone(versionId ? `已导入 ${name}` : `已创建 ${name}`, datasetId, versionId);
      setFiles([]);
    } catch (caught) {
      if (createdNow && datasetId) {
        await api.deleteDataset(token, projectId, datasetId).catch(() => undefined);
      }
      toast(errorPresentation(caught).detail, "bad");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      title={mode === "create" ? "新建数据集" : `导入 ${item?.name || "数据集"}`}
      open={open}
      footer={null}
      destroyOnClose
      width={680}
      onCancel={() => {
        if (!busy) {
          setFiles([]);
          onClose();
        }
      }}
    >
      <p className="muted">
        {lane
          ? "任务类型由当前项目决定，来源类型单独记录。单个文件必须符合所选格式。"
          : "任务类型看导入样本的 caseType，来源类型单独记录。单个文件必须符合所选格式。"}
      </p>
      <Form
        layout="vertical"
        initialValues={{
          name: item?.name ?? "",
          taskType: lane ?? datasetTaskLane(item ?? { kind: "" }) ?? "LLM",
          sourceKind: normalizedSourceKind(item?.kind),
          description: item?.description ?? "",
          publish: false,
        }}
        onFinish={(values) => void submit(values)}
      >
        <Form.Item name="name" label="名称" rules={[{ required: true, message: "请填写名称" }]}>
          <Input placeholder="例如 报关问答" />
        </Form.Item>
        {lane ? null : (
          <Form.Item name="taskType" label="任务类型" rules={[{ required: true, message: "请选择任务类型" }]}>
            <Radio.Group>
              {DATASET_LANES.map((item) => (
                <Radio key={item.kind} value={item.kind}>
                  {item.label}
                </Radio>
              ))}
            </Radio.Group>
          </Form.Item>
        )}
        <Form.Item
          name="sourceKind"
          label="来源类型"
          rules={[{ required: true, message: "请选择来源类型" }]}
          extra="黄金集、候选集、自定义和演示集只表示数据来源，不决定任务类型。"
        >
          <Select options={sourceKindOptions(item?.kind)} />
        </Form.Item>
        <Form.Item name="description" label="说明">
          <Input.TextArea rows={2} placeholder="这批数据用来做什么" />
        </Form.Item>
        <Form.Item label="文件格式">
          <Radio.Group value={format} onChange={(event) => setFormat(event.target.value)}>
            {PARSEABLE_FORMATS.map((item) => (
              <Radio key={item} value={item}>
                {item.toUpperCase()}
              </Radio>
            ))}
          </Radio.Group>
        </Form.Item>
        <Form.Item name="publish" valuePropName="checked">
          <Checkbox>导入后发布并冻结</Checkbox>
        </Form.Item>
        <div className="format-row">
          <Upload
            multiple
            beforeUpload={() => false}
            accept={acceptAttribute([format])}
            fileList={folder ? [] : files.map((entry) => ({ uid: entry.name, name: entry.name }))}
            onChange={(event) => {
              setFiles(event.fileList.flatMap((entry) => (entry.originFileObj ? [entry.originFileObj] : [])));
            }}
          >
            <Button>{`选择 ${format.toUpperCase()}`}</Button>
          </Upload>
          <Button onClick={() => folderInput.current?.click()}>选择文件夹</Button>
          <input
            ref={(node) => {
              folderInput.current = node;
              node?.setAttribute("webkitdirectory", "");
              node?.setAttribute("directory", "");
            }}
            className="folder-input"
            style={{ display: "none" }}
            type="file"
            multiple
            onChange={(event) => setFiles(Array.from(event.target.files ?? []))}
          />
        </div>
        {shape ? (
          <p className="muted">{`已选文件夹，共 ${files.length} 个文件。数据类型：${shape.label}`}</p>
        ) : files.length > 0 ? (
          <p className="muted">{`已选 ${files.map((entry) => entry.name).join("、")}，数据类型 ${format.toUpperCase()}`}</p>
        ) : (
          <p className="muted">
            {mode === "create"
              ? "不选文件时只创建空数据集，数据类型记为未导入。"
              : format === "zip"
                ? "ZIP 会在导入后识别内部是 JSON、CSV 还是海关用例。"
                : "导入需要选择文件或文件夹。"}
          </p>
        )}
        <Button type="primary" htmlType="submit" loading={busy}>
          {mode === "import" ? "导入" : files.length > 0 ? "创建并导入" : "创建"}
        </Button>
      </Form>
    </Modal>
  );
}
