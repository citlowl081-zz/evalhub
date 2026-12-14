import { Button, Segmented, Select, Upload } from "antd";
import { useRef, useState } from "react";
import { api } from "../api/client";
import { errorPresentation, text } from "../lib/display";
import {
  PARSEABLE_FORMATS,
  TASK_TYPES,
  acceptAttribute,
  fileDecision,
  parseFormatList,
  type DatasetListItem,
} from "./catalog";

const DEFAULT_FORMATS = [...PARSEABLE_FORMATS];

export function DatasetCard({
  item,
  token,
  projectId,
  onImported,
  onNotice,
  onError,
}: {
  item: DatasetListItem;
  token: string;
  projectId: string;
  onImported: (versionId: string) => void;
  onNotice: (message: string) => void;
  onError: (message: string) => void;
}) {
  const [caseType, setCaseType] = useState<string>("RAG");
  const [formats, setFormats] = useState<string[]>(DEFAULT_FORMATS);
  const [formatDraft, setFormatDraft] = useState("");
  const [publish, setPublish] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const folderInput = useRef<HTMLInputElement>(null);

  function addFormats(raw: string) {
    const next = parseFormatList(raw);
    if (next.length === 0) {
      return;
    }
    setFormats((current) => [...new Set([...current, ...next])]);
    setFormatDraft("");
  }

  async function importFile() {
    if (files.length === 0) {
      onError("请先选择文件或文件夹");
      return;
    }
    const folder = files.some((item) => item.webkitRelativePath);
    const total = files.reduce((sum, item) => sum + item.size, 0);
    if (!folder) {
      const decision = fileDecision(files[0]?.name ?? "", formats);
      if (!decision.ok) {
        onError(decision.reason);
        return;
      }
    }
    if (total > 10 * 1024 * 1024) {
      onError("文件超过 10MB");
      return;
    }
    const form = new FormData();
    if (folder) {
      for (const item of files) {
        form.append("files", item);
        form.append("paths", item.webkitRelativePath || item.name);
      }
    } else if (files[0]) {
      form.set("file", files[0]);
    }
    form.set("caseType", caseType);
    form.set("publish", String(publish));
    setBusy(true);
    onError("");
    try {
      const imported = await api.importDataset(token, projectId, item.id, form);
      onNotice(`已导入 ${item.name}，版本 ${text(imported.id)}`);
      onImported(text(imported.id));
      setFiles([]);
    } catch (caught) {
      onError(errorPresentation(caught).detail);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="dataset-import">
      <p>导入配置。固定规则解析，不交给模型改写原文。</p>
          <Segmented
            block
            value={caseType}
            options={TASK_TYPES.map((itemType) => ({ value: itemType.value, label: itemType.label }))}
            onChange={(value) => setCaseType(String(value))}
          />
          <div className="format-row">
            {formats.map((format) => (
              <button
                key={format}
                type="button"
                className={PARSEABLE_FORMATS.includes(format as (typeof PARSEABLE_FORMATS)[number]) ? "format-chip" : "format-chip pending"}
                onClick={() => setFormats((current) => current.filter((itemFormat) => itemFormat !== format))}
              >
                .{format}
              </button>
            ))}
          </div>
          <input
            className="format-input"
            value={formatDraft}
            placeholder="再加一种格式，回车确认"
            onChange={(event) => setFormatDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                addFormats(formatDraft);
              }
            }}
            onBlur={() => addFormats(formatDraft)}
          />
          <Select
            size="small"
            value={publish}
            onChange={setPublish}
            options={[
              { value: false, label: "保存为草稿" },
              { value: true, label: "发布并冻结" },
            ]}
          />
          <div className="format-row">
            <Upload
              beforeUpload={() => false}
              maxCount={1}
              accept={acceptAttribute(formats)}
              fileList={files.length === 1 && !files[0]?.webkitRelativePath ? [{ uid: files[0].name, name: files[0].name }] : []}
              onChange={(event) => {
                const next = event.fileList[0]?.originFileObj;
                setFiles(next ? [next] : []);
              }}
            >
              <Button size="small">选择文件</Button>
            </Upload>
            <Button size="small" onClick={() => folderInput.current?.click()}>
              选择文件夹
            </Button>
            <input
              ref={(node) => {
                folderInput.current = node;
                node?.setAttribute("webkitdirectory", "");
                node?.setAttribute("directory", "");
              }}
              className="folder-input"
              type="file"
              multiple
              onChange={(event) => setFiles(Array.from(event.target.files ?? []))}
            />
          </div>
          {files.length > 1 || files[0]?.webkitRelativePath ? (
            <span className="muted">已选 {files.length} 个文件</span>
          ) : null}
          <Button size="small" type="primary" loading={busy} onClick={() => void importFile()}>
            导入这个版本
          </Button>
    </div>
  );
}
