import { useQuery } from "@tanstack/react-query";
import { Button, Form, Input, Select } from "antd";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { errorPresentation, text } from "../lib/display";
import { toast } from "../lib/toast";
import { defaultProject } from "../projects/groupProjects";
import { PROJECT_PLATFORMS } from "../projects/platform";
import { useSession } from "../session";

export function ProjectCatalogPage() {
  const { session, openProject } = useSession();
  const token = session?.token ?? "";
  const [busy, setBusy] = useState(false);
  const projects = useQuery({
    queryKey: ["workspace-projects", session?.username],
    queryFn: ({ signal }) => api.listWorkspaceProjects(token, signal),
  });
  const cards = (projects.data?.data ?? [])
    .map((item) => ({
      id: text(item.id),
      name: text(item.name),
      category: text(item.category) || "未分类",
    }))
    .filter((item) => item.id);
  const picked = defaultProject(cards);

  useEffect(() => {
    if (!picked || session?.projectId) {
      return;
    }
    openProject({
      projectId: picked.id,
      projectName: picked.name,
      category: picked.category,
    });
  }, [openProject, picked, session?.projectId]);

  if (projects.isLoading || picked) {
    return (
      <main className="gate">
        <p>正在进入项目</p>
      </main>
    );
  }
  if (projects.error) {
    return (
      <main className="gate">
        <p className="trace-status bad">{errorPresentation(projects.error).detail}</p>
      </main>
    );
  }

  return (
    <main className="gate">
      <section className="gate-card">
        <h1>创建项目</h1>
        <p>还没有项目。创建后从右上角切换。</p>
        <Form
          layout="vertical"
          onFinish={async (values: { name: string; category: string }) => {
            if (busy) return;
            setBusy(true);
            try {
              const created = await api.createWorkspaceProject(token, {
                name: values.name.trim(),
                category: values.category,
              });
              openProject({
                projectId: created.id,
                projectName: created.name,
                category: created.category,
              });
            } catch (caught) {
              toast(errorPresentation(caught).detail, "bad");
            } finally {
              setBusy(false);
            }
          }}
        >
          <Form.Item name="name" label="项目名称" rules={[{ required: true, message: "请填写项目名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="category" label="评测类型" rules={[{ required: true, message: "请选择评测类型" }]}>
            <Select
              placeholder="这个项目只做一种评测"
              options={PROJECT_PLATFORMS.map((item) => ({ value: item.value, label: item.label }))}
            />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={busy}>
            创建并进入
          </Button>
        </Form>
      </section>
    </main>
  );
}
