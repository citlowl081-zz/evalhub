import {
  ApartmentOutlined,
  BarChartOutlined,
  ClusterOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  PlayCircleOutlined,
  RobotOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { Button, Layout, Menu } from "antd";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useSession } from "../session";

const items = [
  { key: "/", icon: <DashboardOutlined />, label: "项目总览" },
  { key: "/datasets", icon: <DatabaseOutlined />, label: "数据集" },
  { key: "/targets", icon: <ApartmentOutlined />, label: "被测系统" },
  { key: "/benchmarks", icon: <ClusterOutlined />, label: "Benchmark" },
  { key: "/evaluators", icon: <ExperimentOutlined />, label: "评测指标" },
  { key: "/models", icon: <RobotOutlined />, label: "模型与 Judge" },
  { key: "/runs/new", icon: <PlayCircleOutlined />, label: "创建评测" },
  { key: "/runs", icon: <ThunderboltOutlined />, label: "评测任务" },
  { key: "/experiments", icon: <BarChartOutlined />, label: "实验对比" },
];

export function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const { session, leave } = useSession();
  const selected = items.some((item) => item.key === location.pathname)
    ? location.pathname
    : location.pathname.startsWith("/runs/")
      ? "/runs"
      : "/";

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Layout.Sider width={216} theme="dark" className="workspace-sider">
        <div className="brand">
          <strong>EvalHub</strong>
          <span>评测工作台</span>
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[selected]}
          items={items}
          onClick={({ key }) => navigate(key)}
        />
      </Layout.Sider>
      <Layout>
        <Layout.Header
          style={{
            background: "#fff",
            borderBottom: "1px solid #d8dee6",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            padding: "0 20px",
          }}
        >
          <span>
            {session?.projectName} · {session?.projectId}
          </span>
          <Button
            onClick={() => {
              leave();
              navigate("/access");
            }}
          >
            退出项目
          </Button>
        </Layout.Header>
        <Layout.Content>
          <Outlet />
        </Layout.Content>
      </Layout>
    </Layout>
  );
}
