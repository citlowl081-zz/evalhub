import {
  ApartmentOutlined,
  BarChartOutlined,
  ClusterOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  FileSearchOutlined,
  LogoutOutlined,
  PlayCircleOutlined,
  SettingOutlined,
  ShareAltOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { Button, Dropdown } from "antd";
import type { ReactNode } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useSession } from "../session";

const groups: { label: string; items: { key: string; icon: ReactNode; label: string }[] }[] = [
  {
    label: "工作台",
    items: [{ key: "/", icon: <DashboardOutlined />, label: "项目总览" }],
  },
  {
    label: "评测资产",
    items: [
      { key: "/datasets", icon: <DatabaseOutlined />, label: "数据集" },
      { key: "/targets", icon: <ApartmentOutlined />, label: "被测系统" },
      { key: "/benchmarks", icon: <ClusterOutlined />, label: "Benchmark" },
      { key: "/evaluators", icon: <ExperimentOutlined />, label: "评测指标" },
      { key: "/models", icon: <SettingOutlined />, label: "模型配置" },
    ],
  },
  {
    label: "评测执行",
    items: [
      { key: "/runs/new", icon: <PlayCircleOutlined />, label: "创建评测" },
      { key: "/runs", icon: <ThunderboltOutlined />, label: "评测任务" },
    ],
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
  const match = groups.flatMap((group) => group.items).find((item) => item.key === pathname);
  return match?.key ?? "/";
}

export function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const { session, leave } = useSession();
  const current = selectedKey(location.pathname);

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand-lockup">
          <div className="brand-mark">E</div>
          <strong>EvalHub</strong>
          <span>企业级 AI 评测平台</span>
        </div>
        <div className="topbar-actions">
          <span>{session?.projectName}</span>
          <Dropdown
            menu={{
              items: [
                {
                  key: "leave",
                  icon: <LogoutOutlined />,
                  label: "退出项目",
                  onClick: () => {
                    leave();
                    navigate("/access");
                  },
                },
              ],
            }}
          >
            <Button type="text" icon={<SettingOutlined />} aria-label="项目设置" />
          </Dropdown>
        </div>
      </header>
      <div className="shell-body">
        <aside className="sidenav">
          {groups.map((group) => (
            <div key={group.label}>
              <div className="nav-label">{group.label}</div>
              {group.items.map((item) => (
                <button
                  key={item.key}
                  className={item.key === current ? "active" : undefined}
                  onClick={() => navigate(item.key)}
                >
                  {item.icon}
                  {item.label}
                </button>
              ))}
            </div>
          ))}
        </aside>
        <main>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
