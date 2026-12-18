import { useEffect, useState } from "react";

/** How many table rows fit on one screen, so the list pages instead of growing the page. */
export function useFitPageSize(chrome: number, rowHeight = 54) {
  const [pageSize, setPageSize] = useState(() => fitPageSize(chrome, rowHeight));
  useEffect(() => {
    const update = () => setPageSize(fitPageSize(chrome, rowHeight));
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, [chrome, rowHeight]);
  return pageSize;
}

function fitPageSize(chrome: number, rowHeight: number) {
  const rows = Math.floor((window.innerHeight - chrome) / rowHeight);
  return Math.min(24, Math.max(6, rows));
}
