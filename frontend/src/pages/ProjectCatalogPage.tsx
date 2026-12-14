import { useQuery } from "@tanstack/react-query";
import { Button, Form, Input } from "antd";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { QueryState } from "../components/States";
import { text } from "../lib/display";
import { groupProjects } from "../projects/groupProjects";
import { useSession } from "../session";

export function ProjectCatalogPage() {
  const navigate = useNavigate();
  const { session, openProject, leave } = useSession();
  const token = session?.token ?? "";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const projects = useQuery({
    queryKey: ["workspace-projects", session?.username],
    queryFn: ({ signal }) => api.listWorkspaceProjects(token, signal),
  });
  const cards = (projects.data?.data ?? []).map((item) => ({
    id: text(item.id),
    name: text(item.name),
    category: text(item.category) || "未分类",
  }));
  const groups = groupProjects(cards.filter((item) => item.id));

  return (
    <main className="catalog">
      <header className="catalog-bar">
        <div className="brand-lockup">
          <div className="brand-mark">E</div>
          <strong>EvalHub</strong>
          <span>{session?.username}</span>
        </div>
        <Button
          type="text"
          onClick={() => {
            leave();
            navigate("/login");
          }}
        >
          退出登录
        </Button>
      </header>
      <div className="catalog-body">
        <div className="page-heading">
          <div>
            <h1>项目</h1>
            <p>按分类选择项目。进入之后先看这个项目的总览。</p>
          </div>
        </div>
        <Form
          className="catalog-create"
          layout="inline"
          onFinish={async (values: { name: string; category: string }) => {
            if (busy) return;
            setBusy(true);
            setError(null);
            try {
              const created = await api.createWorkspaceProject(token, {
                name: values.name.trim(),
                category: values.category.trim() || "未分类",
              });
              openProject({
                projectId: created.id,
                projectName: created.name,
                category: created.category,
              });
              navigate("/");
            } catch (caught) {
              setError(caught instanceof Error ? caught.message : "创建失败");
            } finally {
              setBusy(false);
            }
          }}
        >
          <Form.Item name="name" rules={[{ required: true, message: "请填写项目名称" }]}>
            <Input placeholder="项目名称" />
          </Form.Item>
          <Form.Item name="category" initialValue="海关">
            <Input placeholder="分类" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={busy} disabled={busy}>
            创建项目
          </Button>
        </Form>
        {error ? <p className="trace-status bad">{error}</p> : null}
        <QueryState isLoading={projects.isLoading} error={projects.error} empty={groups.length === 0}>
          <div className="catalog-groups">
            {groups.map((group) => (
              <section key={group.category}>
                <h2>{group.category}</h2>
                <div className="catalog-grid">
                  {group.projects.map((project) => (
                    <button
                      key={project.id}
                      className="project-card"
                      onClick={() => {
                        openProject({
                          projectId: project.id,
                          projectName: project.name,
                          category: project.category,
                        });
                        navigate("/");
                      }}
                    >
                      <strong>{project.name}</strong>
                      <span>{project.category}</span>
                    </button>
                  ))}
                </div>
              </section>
            ))}
          </div>
        </QueryState>
      </div>
    </main>
  );
}
