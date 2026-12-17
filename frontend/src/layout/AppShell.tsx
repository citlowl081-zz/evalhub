import {
  ApartmentOutlined,
  BarChartOutlined,
  ClusterOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  FileSearchOutlined,
  FormOutlined,
  NodeIndexOutlined,
  SettingOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Form, Input, Modal, Select } from "antd";
import { useState, type ReactNode } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { errorPresentation, text } from "../lib/display";
import { toast } from "../lib/toast";
import { PROJECT_PLATFORMS, platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";
import { selectedNavKey, sidebarFor } from "./nav";

const icons: Record<string, ReactNode> = {
  "/": <DashboardOutlined />,
  "/runs": <ThunderboltOutlined />,
  "/datasets": <DatabaseOutlined />,
  "/targets": <ApartmentOutlined />,
  "/benchmarks": <ClusterOutlined />,
  "/evaluators": <ExperimentOutlined />,
  "/models": <SettingOutlined />,
  "/standards": <FormOutlined />,
  "/reports": <FileSearchOutlined />,
  "/trace-records": <NodeIndexOutlined />,
  "/experiments": <BarChartOutlined />,
};

export function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const { session, openProject, leave } = useSession();
  const platform = projectPlatform(session?.category);
  const groups = sidebarFor(platform);
  const current = selectedNavKey(location.pathname, platform);
  const onOverview = location.pathname === "/";
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const projects = useQuery({
    queryKey: ["workspace-projects", session?.username],
    queryFn: ({ signal }) => api.listWorkspaceProjects(session?.token ?? "", signal),
  });
  const options = (projects.data?.data ?? []).map((item) => ({
    value: text(item.id),
    label: `${platformLabel(text(item.category))} / ${text(item.name)}`,
    projectName: text(item.name),
    category: text(item.category) || "未分类",
  }));

  return (
    <div className="shell">
      <aside className="sidenav">
        <div className="brand-lockup">
          <div className="brand-mark">E</div>
          <div className="brand-copy">
            <strong>EvalHub</strong>
            <small>{session?.username}</small>
          </div>
        </div>
        <div className="nav-groups">
          {groups.map((group) => (
            <div key={group.label}>
              <div className="nav-label">{group.label}</div>
              {group.items.map((item) => (
                <button
                  key={item.key}
                  className={item.key === current ? "nav-item active" : "nav-item"}
                  onClick={() => navigate(item.key)}
                >
                  {icons[item.key]}
                  {item.label}
                </button>
              ))}
            </div>
          ))}
        </div>
        <div className="sidenav-foot">
          <button
            className="nav-quiet"
            onClick={() => {
              leave();
              navigate("/login");
            }}
          >
            退出登录
          </button>
        </div>
      </aside>
      <div className="shell-main">
        {onOverview ? (
          <header className="workspace-bar">
            <Select
              className="project-picker"
              value={options.some((item) => item.value === session?.projectId) ? session?.projectId : undefined}
              loading={projects.isLoading}
              options={options}
              placeholder={session?.projectName ? `${platformLabel(session.category)} / ${session.projectName}` : "选择项目"}
              onChange={(value) => {
                const picked = options.find((item) => item.value === value);
                if (!picked) {
                  return;
                }
                openProject({
                  projectId: picked.value,
                  projectName: picked.projectName,
                  category: picked.category,
                });
                navigate("/");
              }}
            />
            <Button type="primary" onClick={() => setCreating(true)}>
              创建项目
            </Button>
          </header>
        ) : null}
        <Outlet key={session?.projectId ?? "no-project"} />
      </div>
      <Modal
        title="创建项目"
        open={creating}
        confirmLoading={busy}
        okText="创建并进入"
        cancelText="取消"
        onCancel={() => {
          setCreating(false);
        }}
        footer={null}
        destroyOnClose
      >
        <Form
          layout="vertical"
          onFinish={async (values: { name: string; category: string }) => {
            setBusy(true);
            try {
              const created = await api.createWorkspaceProject(session?.token ?? "", {
                name: values.name.trim(),
                category: values.category,
              });
              openProject({
                projectId: created.id,
                projectName: created.name,
                category: created.category,
              });
              await queryClient.invalidateQueries({ queryKey: ["workspace-projects"] });
              setCreating(false);
              navigate("/");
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
      </Modal>
    </div>
  );
}
