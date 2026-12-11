import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SafeJson, SafeLink, SafeText } from "./States";

describe("safe rendering", () => {
  it("renders markup as text", () => {
    const payload = '<img src=x onerror="alert(1)">';
    render(<SafeText value={payload} />);
    expect(screen.getByText(payload).tagName).toBe("SPAN");
    expect(document.querySelector("img")).toBeNull();
  });

  it("does not follow javascript links", () => {
    render(<SafeLink href="javascript:alert(1)" />);
    expect(document.querySelector("a")).toBeNull();
    expect(screen.getByText("javascript:alert(1)")).toBeTruthy();
  });

  it("pretty-prints objects without interpreting them as html", () => {
    render(<SafeJson value={{ note: "<b>bold</b>" }} />);
    expect(document.querySelector("b")).toBeNull();
    expect(screen.getByText(/<b>bold<\/b>/)).toBeTruthy();
  });
});
