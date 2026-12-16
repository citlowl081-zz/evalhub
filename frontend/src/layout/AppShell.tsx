import {
  ApartmentOutlined,
  BarChartOutlined,
  ClusterOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  FormOutlined,
  MenuOutlined,
  NodeIndexOutlined,
  SettingOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Checkbox, Drawer, Form, Input, Modal, Select } from "antd";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { errorPresentation, text } from "../lib/display";
import { toast } from "../lib/toast";
import { projectViews, visibleProjectViews } from "../projects/groupProjects";
import { PROJECT_PLATFORMS } from "../projects/platform";
import { useSession } from "../session";

type NavItem = { key: string; icon: ReactNode; label: string };
type NavGroup = { label: string; items: NavItem[] };

const groups: NavGroup[] = [
  {
    label: "工作台",
    items: [
      { key: "/", icon: <DashboardOutlined />, label: "项目总览" },
      { key: "/runs", icon: <ThunderboltOutlined />, label: "测评流水线" },
    ],
  },
  {
    label: "评测配置",
    items: [
      { key: "/datasets", icon: <DatabaseOutlined />, label: "数据集" },
      { key: "/targets", icon: <ApartmentOutlined />, label: "被测系统" },
      { key: "/benchmarks", icon: <ClusterOutlined />, label: "评测方案" },
      { key: "/evaluators", icon: <ExperimentOutlined />, label: "评测指标" },
      { key: "/models", icon: <SettingOutlined />, label: "模型配置" },
      { key: "/standards", icon: <FormOutlined />, label: "提示词管理" },
    ],
  },
  {
    label: "评测分析",
    items: [
      { key: "/trace-records", icon: <NodeIndexOutlined />, label: "Trace 记录" },
      { key: "/experiments", icon: <BarChartOutlined />, label: "实验对比" },
    ],
  },
];

function selectedKey(pathname: string): string {
  if (pathname.startsWith("/reports") || pathname.startsWith("/runs")) {
    return "/runs";
  }
  if (pathname.startsWith("/trace-records")) {
    return "/trace-records";
  }
  const match = groups.flatMap((group) => group.items).find((item) => item.key === pathname);
  return match?.key ?? "/";
}

function pageLabel(pathname: string): string {
  const key = selectedKey(pathname);
  return groups.flatMap((group) => group.items).find((item) => item.key === key)?.label ?? "项目总览";
}

function NavigationGroups({
  current,
  onNavigate,
}: {
  current: string;
  onNavigate: (key: string) => void;
}) {
  return (
    <>
      {groups.map((group) => (
        <div key={group.label}>
          <div className="nav-label">{group.label}</div>
          {group.items.map((item) => (
            <button
              key={item.key}
              type="button"
              className={item.key === current ? "nav-item active" : "nav-item"}
              aria-current={item.key === current ? "page" : undefined}
              onClick={() => onNavigate(item.key)}
            >
              {item.icon}
              {item.label}
            </button>
          ))}
        </div>
      ))}
    </>
  );
}

function Brand({ username }: { username?: string }) {
  return (
    <div className="brand-lockup">
      <div className="brand-mark">E</div>
      <div className="brand-copy">
        <strong>EvalHub</strong>
        <small>{username}</small>
      </div>
    </div>
  );
}

export function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const { session, openProject, leave } = useSession();
  const current = selectedKey(location.pathname);
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [showAutomated, setShowAutomated] = useState(false);
  const [projectSearch, setProjectSearch] = useState("");
  const contentRef = useRef<HTMLDivElement>(null);
  const projects = useQuery({
    queryKey: ["workspace-projects", session?.username],
    queryFn: ({ signal }) => api.listWorkspaceProjects(session?.token ?? "", signal),
  });
  const views = useMemo(
    () =>
      projectViews(
        (projects.data?.data ?? []).map((item) => ({
          id: text(item.id),
          name: text(item.name),
          category: text(item.category) || "未分类",
          createdAt: text(item.createdAt),
        })),
      ),
    [projects.data],
  );
  const automatedCount = views.filter((item) => item.automated).length;
  const options = visibleProjectViews(views, {
    showAutomated,
    query: projectSearch,
    selectedId: session?.projectId ?? null,
  }).map((item) => ({
    value: item.id,
    label: item.optionLabel,
    title: item.rawName,
    searchText: item.searchText,
    projectName: item.rawName,
    category: item.category,
  }));
  const currentView = views.find((item) => item.id === session?.projectId);
  useEffect(() => {
    if (contentRef.current) {
      contentRef.current.scrollTop = 0;
    }
    setNavOpen(false);
  }, [location.pathname]);
  const logout = () => {
    leave();
    navigate("/login");
  };
  const openItem = (key: string) => {
    navigate(key);
    setNavOpen(false);
  };

  return (
    <div className="shell">
      <aside className="sidenav">
        <Brand username={session?.username} />
        <div className="nav-groups">
          <NavigationGroups current={current} onNavigate={openItem} />
        </div>
        <div className="sidenav-foot">
          <button type="button" className="nav-quiet" onClick={logout}>
            退出登录
          </button>
        </div>
      </aside>
      <Drawer
        className="mobile-nav-drawer"
        placement="left"
        width={280}
        open={navOpen}
        onClose={() => setNavOpen(false)}
        title={<Brand username={session?.username} />}
      >
        <div className="drawer-nav">
          <div className="nav-groups">
            <NavigationGroups current={current} onNavigate={openItem} />
          </div>
          <div className="sidenav-foot">
            <button type="button" className="nav-quiet" onClick={logout}>
              退出登录
            </button>
          </div>
        </div>
      </Drawer>
      <div className="shell-main">
        <header className="workspace-bar">
          <div className="workspace-context">
            <Button
              className="mobile-nav-toggle"
              type="text"
              icon={<MenuOutlined />}
              aria-label="打开导航"
              onClick={() => setNavOpen(true)}
            />
            <span className="workspace-label">当前项目</span>
            <Select
              className="project-picker"
              value={options.some((item) => item.value === session?.projectId) ? session?.projectId : undefined}
              loading={projects.isLoading}
              options={options}
              showSearch
              optionFilterProp="searchText"
              notFoundContent="没有匹配的项目"
              onSearch={setProjectSearch}
              onDropdownVisibleChange={(open) => {
                if (!open) {
                  setProjectSearch("");
                }
              }}
              dropdownRender={(menu) => (
                <div className="project-picker-dropdown">
                  {menu}
                  {automatedCount > 0 ? (
                    <div
                      className="project-picker-toggle"
                      onMouseDown={(event) => event.stopPropagation()}
                    >
                      <Checkbox
                        checked={showAutomated}
                        onChange={(event) => setShowAutomated(event.target.checked)}
                      >
                        {`显示自动化测试记录（${automatedCount}）`}
                      </Checkbox>
                    </div>
                  ) : null}
                </div>
              )}
              aria-label="切换项目"
              placeholder={currentView?.optionLabel ?? session?.projectName ?? "选择项目"}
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
                navigate(projectChangePath(location.pathname));
              }}
            />
          </div>
          <div className="workspace-actions">
            <span className="workspace-page-label">{pageLabel(location.pathname)}</span>
            <Button onClick={() => setCreating(true)}>
              创建项目
            </Button>
          </div>
        </header>
        <div className="shell-content" ref={contentRef}>
          <Outlet key={session?.projectId ?? "no-project"} />
        </div>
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

function projectChangePath(pathname: string): string {
  if (/^\/(?:runs|reports)\/[^/]+$/.test(pathname)) {
    return "/runs";
  }
  if (pathname.startsWith("/trace-records/")) {
    return "/trace-records";
  }
  return pathname || "/";
}
