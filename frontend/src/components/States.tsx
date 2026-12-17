import { Alert, Empty, Spin } from "antd";
import type { ReactNode } from "react";
import { errorPresentation } from "../lib/display";

export function SafeText({ value }: { value: unknown }) {
  const text = value === null || value === undefined || value === "" ? "—" : String(value);
  return <span>{text}</span>;
}

export function SafeJson({ value }: { value: unknown }) {
  return <pre className="safe-json">{JSON.stringify(value ?? null, null, 2)}</pre>;
}

export function SafeLink({ href }: { href: string }) {
  let url: URL;
  try {
    url = new URL(href);
  } catch {
    return <SafeText value={href} />;
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") {
    return <SafeText value={href} />;
  }
  return (
    <a href={url.toString()} rel="noopener noreferrer" target="_blank">
      {url.toString()}
    </a>
  );
}

export function QueryState({
  isLoading,
  error,
  empty,
  emptyText = "没有数据",
  children,
}: {
  isLoading: boolean;
  error: unknown;
  empty?: boolean;
  emptyText?: ReactNode;
  children: ReactNode;
}) {
  if (isLoading) {
    return <Spin />;
  }
  if (error) {
    const presentation = errorPresentation(error);
    return <Alert type="error" showIcon message={presentation.title} description={presentation.detail} />;
  }
  if (empty) {
    return <Empty description={emptyText} />;
  }
  return children;
}
