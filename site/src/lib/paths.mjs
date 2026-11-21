// Build-time locations and flags. Relative paths resolve from the site/ folder (the build cwd).
import { resolve } from "node:path";

export const contentDir = resolve(process.env.CONTENT_DIR || "../content");
export const issuesDir = resolve(process.env.ISSUES_DIR || "../issues");
export const seriesConfig = resolve(process.env.SERIES_CONFIG || "../config/series.yaml");
export const fullEdition = process.env.SITE_FULL_EDITION === "true";
export const siteUrl = (process.env.SITE_URL || "https://reading-and-coffee.daofa.workers.dev").replace(/\/+$/, "");
