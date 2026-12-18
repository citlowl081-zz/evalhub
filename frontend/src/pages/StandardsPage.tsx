import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Form, Input, Modal, Popconfirm, Select, Table } from "antd";
import { useState } from "react";
import { api } from "../api/client";
import { errorPresentation, text } from "../lib/display";
import { toast } from "../lib/toast";
import { laneOf, scoringLanesForPlatform, type ScoringLane } from "../models/scoringLanes";
import { promptProblems, promptsForLane, scorePromptById, type ScorePromptId } from "../models/scorePrompts";
import { platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";

export function StandardsPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const projectName = session?.projectName || projectId;
  const platform = projectPlatform(session?.category);
  const lanes = scoringLanesForPlatform(platform);
  const promptChoices = promptsForLane(platform);
  const [form] = Form.useForm();
  const [open, setOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [promptId, setPromptId] = useState<ScorePromptId>("rubric");

  const standards = useQuery({
    queryKey: ["standards", projectId],
    queryFn: ({ signal }) => api.listEvaluationStandards(token, projectId, signal),
  });

  function openCreate(caseType: ScoringLane) {
    const preset = scorePromptById("rubric");
    setEditingId(null);
    setPromptId("rubric");
    form.setFieldsValue({
      name: "",
      caseType,
      standard: preset.standard,
      promptTemplate: preset.template,
    });
    setOpen(true);
  }

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["standards", projectId] });
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>提示词管理</h1>
          <p>
            {platform
              ? `当前项目只管理${platformLabel(platform)}评分提示词。模型配置只记录打分模型的接口，不保存提示词。`
              : "每个项目单独管理评分提示词。模型配置只记录打分模型的接口，不保存提示词。运行时自动调用本项目对应的提示词。"}
          </p>
        </div>
      </div>
      {standards.isError ? <Alert type="error" showIcon message={errorPresentation(standards.error).detail} /> : null}
      <div className="model-tables">
        {lanes.map((lane) => {
          const rows = (standards.data ?? []).filter((item) => laneOf(item.caseType) === lane.value);
          return (
            <section key={lane.value} className="manage-block">
              <div className="panel-head">
                <div>
                  <h2>{lane.label.replace("打分模型", "提示词")}</h2>
                  <p className="muted">这一类评测使用的提示词。</p>
                </div>
                <Button type="link" onClick={() => openCreate(lane.value)}>
                  添加
                </Button>
              </div>
              <Table
                size="small"
                pagination={false}
                scroll={{ x: 680 }}
                rowKey={(row) => text(row.id)}
                dataSource={rows}
                locale={{ emptyText: "还没有提示词" }}
                columns={[
                  { title: "项目", width: 160, render: () => projectName },
                  { title: "名称", dataIndex: "name" },
                  { title: "标准", dataIndex: "standard" },
                  {
                    title: "操作",
                    width: 160,
                    render: (_value: unknown, row: Record<string, unknown>) => (
                      <span className="table-actions">
                        <Button
                          size="small"
                          onClick={() => {
                            setEditingId(text(row.id));
                            setPromptId("custom");
                            form.setFieldsValue({
                              name: text(row.name),
                              caseType: text(row.caseType),
                              standard: text(row.standard),
                              promptTemplate: text(row.promptTemplate),
                            });
                            setOpen(true);
                          }}
                        >
                          修改
                        </Button>
                        <Popconfirm
                          title="删除这条提示词？"
                          onConfirm={async () => {
                            try {
                              await api.deleteEvaluationStandard(token, projectId, text(row.id));
                              toast(`已删除 ${text(row.name)}`);
                              await refresh();
                            } catch (caught) {
                              toast(errorPresentation(caught).detail, "bad");
                            }
                          }}
                        >
                          <Button size="small" danger>
                            删除
                          </Button>
                        </Popconfirm>
                      </span>
                    ),
                  },
                ]}
              />
            </section>
          );
        })}
      </div>
      <Modal
        title={editingId ? "修改提示词" : "添加提示词"}
        open={open}
        onCancel={() => setOpen(false)}
        footer={null}
        destroyOnClose
        width={760}
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={async (values: {
            name: string;
            caseType: ScoringLane;
            standard: string;
            promptTemplate: string;
          }) => {
            const promptError = promptProblems(values.promptTemplate);
            if (promptError) {
              toast(promptError, "bad");
              return;
            }
            const body = {
              name: values.name.trim(),
              caseType: platform ?? values.caseType,
              standard: values.standard.trim(),
              promptTemplate: values.promptTemplate.trim(),
            };
            try {
              if (editingId) {
                await api.updateEvaluationStandard(token, projectId, editingId, body);
              } else {
                await api.createEvaluationStandard(token, projectId, body);
              }
              toast(editingId ? "已保存提示词。" : "已添加提示词。");
              setOpen(false);
              await refresh();
            } catch (caught) {
              toast(errorPresentation(caught).detail, "bad");
            }
          }}
        >
          <Form.Item label="项目">
            <Input value={projectName} disabled />
          </Form.Item>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "请填写名称" }]}>
            <Input placeholder="例如 海关可比分析" />
          </Form.Item>
          <Form.Item name="caseType" label="类别" rules={[{ required: true, message: "请选择类别" }]}>
            <Select
              disabled={Boolean(platform)}
              options={lanes.map((item) => ({
                value: item.value,
                label: item.label.replace("打分模型", "提示词"),
              }))}
            />
          </Form.Item>
          <Form.Item label="从模板填入">
            <Select
              value={promptId}
              options={promptChoices.map((item) => ({
                value: item.id,
                label: `${item.name} · ${item.summary}`,
              }))}
              onChange={(value: ScorePromptId) => {
                setPromptId(value);
                const preset = scorePromptById(value);
                if (preset.template) {
                  form.setFieldsValue({
                    promptTemplate: preset.template,
                    standard: preset.standard,
                    name: form.getFieldValue("name") || preset.name,
                  });
                }
              }}
            />
          </Form.Item>
          <Form.Item
            name="standard"
            label="评分标准"
            rules={[{ required: true, message: "请填写评分标准" }]}
            extra="说明什么情况接近 1 分、什么情况接近 0 分。缺材料时不要当成 0 分。"
          >
            <Input.TextArea rows={3} />
          </Form.Item>
          <Form.Item
            name="promptTemplate"
            label="评分提示词"
            extra="只会替换 {input}、{expected}、{output}。模型需要返回 score（0 到 1）和 reason。"
            rules={[{ required: true, message: "请填写评分提示词" }]}
          >
            <Input.TextArea rows={10} />
          </Form.Item>
          <Button type="primary" htmlType="submit">
            保存
          </Button>
        </Form>
      </Modal>
    </div>
  );
}
