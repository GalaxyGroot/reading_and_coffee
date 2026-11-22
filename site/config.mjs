import { siteUrl } from "./lib/paths.mjs";

export const SITE = {
  name: "Reading and Coffee",
  url: siteUrl,
  description: "An English reading room for weekly magazine issues: weekly headlines with AI analysis, and the full text edition.",
  accent: "#a12b1f",
  ogImage: "/assets/og-cover.png",
};

export function escapeHtml(value = "") {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

export function absoluteUrl(pathname = "/") {
  return `${SITE.url}${pathname.startsWith("/") ? pathname : `/${pathname}`}`;
}

export function formatDate(dateString) {
  return new Intl.DateTimeFormat("en-GB", { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" })
    .format(new Date(`${dateString}T00:00:00Z`));
}

export function slashDate(dateString) {
  return dateString.replaceAll("-", "/");
}

export function compactDate(dateString) {
  return dateString.replaceAll("-", ".");
}

export function plural(n, one, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}
