// The host page's title/url, sent by widget.js via postMessage; attached to every chat request.
export type PageInfo = { url: string; title: string; text: string };

let page: PageInfo = { url: "", title: "", text: "" };

export const getPage = (): PageInfo => page;
export const setPage = (p: Partial<PageInfo>) => {
  page = { url: String(p.url || "").slice(0, 500), title: String(p.title || "").slice(0, 200), text: String(p.text || "").slice(0, 3000) };
  window.dispatchEvent(new Event("shopchat-page"));  // components showing the page re-read it
};
export const onPage = (fn: () => void) => {
  window.addEventListener("shopchat-page", fn);
  return () => window.removeEventListener("shopchat-page", fn);
};
