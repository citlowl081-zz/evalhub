import { useQuery } from "@tanstack/react-query";
import { Button, Checkbox, Form, Input, Modal, Select } from "antd";
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { errorPresentation, text } from "../lib/display";
import { toast } from "../lib/toast";
import { projectViews, visibleProjectViews } from "../projects/groupProjects";
import { PROJECT_PLATFORMS, platformLabel } from "../projects/platform";
import { readRecentProject, useSession, type ProjectSelection } from "../session";

export function ProjectCatalogPage() {
  const { session, openProject } = useSession();
  const token = session?.token ?? "";
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const [showAutomated, setShowAutomated] = useState(false);
  const projects = useQuery({
    queryKey: ["workspace-projects", session?.username],
    queryFn: ({ signal }) => api.listWorkspaceProjects(token, signal),
  });
  const cards = useMemo(
    () =>
      (projects.data?.data ?? [])
        .map((item) => ({
          id: text(item.id),
          name: text(item.name),
          category: text(item.category) || "未分类",
          createdAt: text(item.createdAt),
        }))
        .filter((item) => item.id),
    [projects.data],
  );
  const views = useMemo(() => projectViews(cards), [cards]);
  const automatedCount = views.filter((item) => item.automated).length;
  const recentId = session?.projectId ? "" : (readRecentProject()?.projectId ?? "");
  const recent = useMemo(() => views.find((item) => item.id === recentId) ?? null, [recentId, views]);
  const autoOpening =
    projects.isSuccess && Boolean(recent) && !recent?.automated && !session?.projectId;
  const skippedAutomated =
    projects.isSuccess && Boolean(recent?.automated) && !session?.projectId;

  useEffect(() => {
    if (!autoOpening || !recent || session?.projectId) {
      return;
    }
    openProject({
      projectId: recent.id,
      projectName: recent.rawName,
      category: recent.category,
    });
  }, [autoOpening, openProject, recent, session?.projectId]);

  if (projects.isLoading || autoOpening) {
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

  const filtered = visibleProjectViews(views, {
    showAutomated,
    query,
    selectedId: null,
  });
  const choose = (project: ProjectSelection) => openProject(project);
  const created = (project: ProjectSelection) => {
    setCreating(false);
    choose(project);
  };

  if (cards.length === 0) {
    return (
      <main className="gate">
        <section className="gate-card">
          <h1>创建项目</h1>
          <p>还没有项目。创建后会进入这个项目的工作台。</p>
          <CreateProjectForm token={token} onCreated={created} />
        </section>
      </main>
    );
  }

  return (
    <main className="gate">
      <section className="gate-card project-catalog-card">
        <div className="project-catalog-head">
          <div>
            <h1>选择项目</h1>
            <p>搜索并进入项目，或新建一个项目。</p>
          </div>
          <Button type="primary" onClick={() => setCreating(true)}>
            创建项目
          </Button>
        </div>
        {skippedAutomated ? (
          <p className="project-catalog-note">上次打开的是自动化测试记录，已回到项目选择页。</p>
        ) : null}
        <Input.Search
          allowClear
          aria-label="搜索项目"
          placeholder="搜索项目名称或类型"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {filtered.length > 0 ? (
          <div className="project-choice-list">
            {filtered.map((card) => (
              <button
                key={card.id}
                type="button"
                className="project-choice"
                aria-label={`打开项目 ${card.displayName}`}
                onClick={() =>
                  choose({
                    projectId: card.id,
                    projectName: card.rawName,
                    category: card.category,
                  })
                }
              >
                <span>
                  <strong>{card.displayName}</strong>
                  <small>{card.automated ? "自动化测试记录" : platformLabel(card.category)}</small>
                </span>
                <em>进入</em>
              </button>
            ))}
          </div>
        ) : (
          <p className="muted" role="status">
            没有匹配的项目
          </p>
        )}
        {automatedCount > 0 ? (
          <label className="project-catalog-toggle">
            <Checkbox
              checked={showAutomated}
              onChange={(event) => setShowAutomated(event.target.checked)}
            >
              {`显示自动化测试记录（${automatedCount}）`}
            </Checkbox>
          </label>
        ) : null}
      </section>
      <Modal
        title="创建项目"
        open={creating}
        footer={null}
        destroyOnClose
        onCancel={() => setCreating(false)}
      >
        <CreateProjectForm token={token} onCreated={created} />
      </Modal>
    </main>
  );
}

function CreateProjectForm({
  token,
  onCreated,
}: {
  token: string;
  onCreated: (project: ProjectSelection) => void;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Form
      layout="vertical"
      onFinish={async (values: { name: string; category: string }) => {
        if (busy) {
          return;
        }
        setBusy(true);
        try {
          const project = await api.createWorkspaceProject(token, {
            name: values.name.trim(),
            category: values.category,
          });
          onCreated({
            projectId: project.id,
            projectName: project.name,
            category: project.category,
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
  );
}
