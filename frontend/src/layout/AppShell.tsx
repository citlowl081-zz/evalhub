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
  PlayCircleOutlined,
  SettingOutlined,
  ShareAltOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Form, Input, Modal, Select } from "antd";
import { useState, type ReactNode } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { errorPresentation, text } from "../lib/display";
import { useSession } from "../session";

const groups: { label: string; items: { key: string; icon: ReactNode; label: string }[] }[] = [
  {
    label: "工作台",
    items: [
      { key: "/", icon: <DashboardOutlined />, label: "项目总览" },
      { key: "/runs/new", icon: <PlayCircleOutlined />, label: "创建评测" },
    ],
  },
  {
    label: "评测资产",
    items: [
      { key: "/datasets", icon: <DatabaseOutlined />, label: "数据集" },
      { key: "/trace-records", icon: <NodeIndexOutlined />, label: "Trace 记录" },
      { key: "/targets", icon: <ApartmentOutlined />, label: "被测系统" },
      { key: "/benchmarks", icon: <ClusterOutlined />, label: "Benchmark" },
      { key: "/evaluators", icon: <ExperimentOutlined />, label: "评测指标" },
      { key: "/models", icon: <SettingOutlined />, label: "模型配置" },
      { key: "/standards", icon: <FormOutlined />, label: "评测标准" },
    ],
  },
  {
    label: "评测执行",
    items: [{ key: "/runs", icon: <ThunderboltOutlined />, label: "评测任务" }],
  },
  {
    label: "评测分析",
    items: [
      { key: "/reports", icon: <FileSearchOutlined />, label: "评测报告" },
      { key: "/traces", icon: <ShareAltOutlined />, label: "Trace 分析" },
      { key: "/experiments", icon: <BarChartOutlined />, label: "实验对比" },
    ],
  },
];

function selectedKey(pathname: string): string {
  if (pathname.startsWith("/runs/new")) {
    return "/runs/new";
  }
  if (pathname.startsWith("/runs")) {
    return "/runs";
  }
  if (pathname.startsWith("/trace-records")) {
    return "/trace-records";
  }
  const match = groups.flatMap((group) => group.items).find((item) => item.key === pathname);
  return match?.key ?? "/";
}

export function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const { session, openProject, leave } = useSession();
  const current = selectedKey(location.pathname);
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const projects = useQuery({
    queryKey: ["workspace-projects", session?.username],
    queryFn: ({ signal }) => api.listWorkspaceProjects(session?.token ?? "", signal),
  });
  const options = (projects.data?.data ?? []).map((item) => ({
    value: text(item.id),
    label: `${text(item.category) || "未分类"} / ${text(item.name)}`,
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
                  {item.icon}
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
        <header className="workspace-bar">
          <Select
            className="project-picker"
            value={options.some((item) => item.value === session?.projectId) ? session?.projectId : undefined}
            loading={projects.isLoading}
            options={options}
            placeholder={session?.projectName ? `${session.category || "未分类"} / ${session.projectName}` : "选择项目"}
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
        <Outlet />
      </div>
      <Modal
        title="创建项目"
        open={creating}
        confirmLoading={busy}
        okText="创建并进入"
        cancelText="取消"
        onCancel={() => {
          setCreating(false);
          setError(null);
        }}
        footer={null}
        destroyOnClose
      >
        <Form
          layout="vertical"
          onFinish={async (values: { name: string; category: string }) => {
            setBusy(true);
            setError(null);
            try {
              const created = await api.createWorkspaceProject(session?.token ?? "", {
                name: values.name.trim(),
                category: values.category.trim() || "未分类",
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
              setError(errorPresentation(caught).detail);
            } finally {
              setBusy(false);
            }
          }}
        >
          <Form.Item name="name" label="项目名称" rules={[{ required: true, message: "请填写项目名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="category" label="分类" initialValue={session?.category || "海关"}>
            <Input />
          </Form.Item>
          {error ? <p className="trace-status bad">{error}</p> : null}
          <Button type="primary" htmlType="submit" loading={busy}>
            创建并进入
          </Button>
        </Form>
      </Modal>
    </div>
  );
}
